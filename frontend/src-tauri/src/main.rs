#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::env;
use std::fs::{self, File};
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use reqwest::blocking::Client;
use serde::Serialize;
use tauri::{AppHandle, Manager, RunEvent, WebviewWindow, WebviewWindowBuilder};

const API_HOST: &str = "127.0.0.1";
const DEFAULT_API_PORT: u16 = 8000;
const HEALTH_TIMEOUT: Duration = Duration::from_secs(60);
const FRONTEND_LOAD_TIMEOUT: Duration = Duration::from_secs(20);
const BUNDLED_BACKEND_NAME: &str = "gamma-backend";
// Pide a una build de desarrollo que arranque el backend empaquetado (por ejemplo, para probar
// el paquete de PyInstaller con `tauri dev`). Sin ella, el desarrollo usa el backend del repositorio.
const USE_BUNDLED_BACKEND_ENV: &str = "GAMMA_USE_BUNDLED_BACKEND";
const LOG_TAIL_BYTES: usize = 2048;
// Variable que pide al backend (src/api/desktop_entry.py) salir de forma ordenada cuando el shell
// cierra su stdin. Solo el proceso padre puede hacerlo: no hay ningún endpoint de apagado.
const SHUTDOWN_ON_STDIN_CLOSE_ENV: &str = "GAMMA_SHUTDOWN_ON_STDIN_CLOSE";
// uvicorn espera hasta 5 s a las peticiones abiertas y después ejecuta runtime.shutdown();
// pasado este margen el shell termina el proceso a la fuerza.
const RESTART_STOP_TIMEOUT: Duration = Duration::from_secs(20);
const PORT_RELEASE_TIMEOUT: Duration = Duration::from_secs(10);
const RESTART_FAILURE_FILE: &str = "shell-restart-failure.txt";
// Al cerrar Gamma el backend recibe la misma petición de apagado ordenado que en un reinicio.
// Antes se terminaba a la fuerza, a mitad de cualquier escritura en curso (sesiones de Copilot,
// ideas, historial). En una salida normal tarda menos de un segundo; este es el máximo antes
// de forzarla, para que cerrar la app no quede colgado.
const EXIT_STOP_TIMEOUT: Duration = Duration::from_secs(8);
// Cómo terminó el backend en el último cierre de la app, para diagnóstico.
const EXIT_OUTCOME_FILE: &str = "shell-last-exit.txt";

#[derive(Clone, Copy, Eq, PartialEq)]
enum BackendMode {
    Development,
    Bundled,
}

impl BackendMode {
    fn label(self) -> &'static str {
        match self {
            Self::Development => "development",
            Self::Bundled => "packaged",
        }
    }
}

/// Qué backend arrancar, según el tipo de build y lo que haya instalado.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum BackendChoice {
    /// El ejecutable empaquetado con PyInstaller.
    Bundled,
    /// `python -m src.api.desktop_entry` desde el `.venv` del repositorio.
    Repository,
    /// Hacía falta el backend empaquetado y no está.
    MissingBundle,
}

/// Decide qué backend arrancar.
///
/// - Release: el backend empaquetado. Si falta, solo se recurre al repositorio cuando se pide
///   expresamente con GAMMA_REPO_ROOT; así una app instalada nunca usa en silencio el backend de
///   desarrollo del equipo que la compiló.
/// - Desarrollo: siempre el repositorio, salvo que GAMMA_USE_BUNDLED_BACKEND pida el paquete.
///   `tauri dev` busca los recursos en target/debug/resources, donde puede quedar un paquete de
///   hace meses. Usarlo en silencio dejaba el frontend actual hablando con un backend antiguo:
///   el 2026-12-10, Connect respondía 404 porque un paquete de marzo no tenía
///   `POST /system/connection`, y Gamma no podía conectar con TWS.
fn choose_backend(
    debug_build: bool,
    bundled_requested: bool,
    repo_root_override: bool,
    bundle_available: bool,
) -> BackendChoice {
    if debug_build && !bundled_requested {
        return BackendChoice::Repository;
    }
    if bundle_available {
        return BackendChoice::Bundled;
    }
    if !debug_build && repo_root_override {
        return BackendChoice::Repository;
    }
    BackendChoice::MissingBundle
}

/// Interpreta una variable de entorno booleana: "1", "true", "yes" u "on" (sin distinguir
/// mayúsculas). Cualquier otro valor, o su ausencia, cuenta como desactivada.
fn is_truthy(value: &str) -> bool {
    matches!(
        value.trim().to_ascii_lowercase().as_str(),
        "1" | "true" | "yes" | "on"
    )
}

fn env_flag(name: &str) -> bool {
    env::var(name).is_ok_and(|value| is_truthy(&value))
}

#[derive(Clone)]
struct BackendLaunch {
    mode: BackendMode,
    executable: PathBuf,
    args: Vec<String>,
    working_dir: PathBuf,
    sample_data_dir: PathBuf,
    cache_dir: PathBuf,
    history_dir: PathBuf,
    log_dir: PathBuf,
    failure_report: PathBuf,
    stdout_log: PathBuf,
    stderr_log: PathBuf,
}

/// Todo lo necesario para volver a lanzar el backend igual que al arrancar. El reinicio
/// conserva el puerto y el token: la ventana principal los recibió en su script de
/// inicialización, que se vuelve a ejecutar en cada recarga, así que siguen siendo válidos.
#[derive(Clone)]
struct BackendSession {
    launch: BackendLaunch,
    api_port: u16,
    api_base: String,
    api_session_token: String,
}

struct DesktopState {
    child: Mutex<Option<Child>>,
    frontend_loaded: AtomicBool,
    api_base: Mutex<Option<String>>,
    api_session_token: Mutex<Option<String>>,
    session: Mutex<Option<BackendSession>>,
    restarting: AtomicBool,
}

impl Default for DesktopState {
    fn default() -> Self {
        Self {
            child: Mutex::new(None),
            frontend_loaded: AtomicBool::new(false),
            api_base: Mutex::new(None),
            api_session_token: Mutex::new(None),
            session: Mutex::new(None),
            restarting: AtomicBool::new(false),
        }
    }
}

/// Cómo terminó el backend anterior durante un reinicio.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum StopOutcome {
    /// Salió solo tras cerrar stdin (apagado ordenado con runtime.shutdown()).
    Graceful,
    /// No salió a tiempo y se terminó a la fuerza.
    Forced,
    /// Ya no estaba en marcha.
    NotRunning,
}

impl StopOutcome {
    fn label(self) -> &'static str {
        match self {
            Self::Graceful => "graceful",
            Self::Forced => "forced",
            Self::NotRunning => "not-running",
        }
    }
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
struct RestartOutcome {
    api_base: String,
    log_dir: String,
    previous_backend: &'static str,
}

/// Error que recibe el frontend: el detalle y la carpeta de logs para buscar más.
#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
struct RestartFailure {
    message: String,
    log_dir: Option<String>,
}

impl RestartFailure {
    fn new(message: impl Into<String>, log_dir: Option<&Path>) -> Self {
        Self {
            message: message.into(),
            log_dir: log_dir.map(|path| path.display().to_string()),
        }
    }
}

/// Impide dos reinicios simultáneos; se libera al salir de ámbito, también si hay error.
struct RestartGuard<'a> {
    flag: &'a AtomicBool,
}

impl<'a> RestartGuard<'a> {
    fn acquire(flag: &'a AtomicBool) -> Option<Self> {
        flag.compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
            .ok()
            .map(|_| Self { flag })
    }
}

impl Drop for RestartGuard<'_> {
    fn drop(&mut self) {
        self.flag.store(false, Ordering::SeqCst);
    }
}

fn main() {
    let app = tauri::Builder::default()
        .manage(DesktopState::default())
        .invoke_handler(tauri::generate_handler![open_external_url, restart_backend])
        .on_page_load(|window, _payload| {
            if window.label() != "main" {
                return;
            }
            let app = window.app_handle();
            let state = app.state::<DesktopState>();
            state.frontend_loaded.store(true, Ordering::SeqCst);
            let _ = reveal_main_window(&app);
            let _ = write_smoke_marker(&app, window.label());
            if env::var("GAMMA_DESKTOP_SMOKE_FILE").is_ok() {
                app.exit(0);
            }
        })
        .setup(|app| {
            let app_handle = app.handle().clone();
            thread::spawn(move || {
                if let Err(error) = bootstrap_backend(&app_handle) {
                    let detail = format!("{error}\n\nExpected host: {API_HOST}");
                    update_splash(&app_handle, "Backend startup failed", &detail);
                    // El splash desaparece al cerrar la app: se deja constancia en los logs
                    // para poder diagnosticar el fallo después (y desde los smoke tests).
                    record_startup_failure(&app_handle, &detail);
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build Gamma shell");

    app.run(|app_handle, event| match event {
        // Ambos eventos piden la parada; el segundo ya no encuentra proceso y no hace nada.
        RunEvent::Exit => stop_backend_on_exit(app_handle),
        RunEvent::ExitRequested { .. } => stop_backend_on_exit(app_handle),
        _ => {}
    });
}

#[tauri::command]
fn open_external_url(url: String) -> Result<(), String> {
    let trimmed = url.trim();
    let lowered = trimmed.to_ascii_lowercase();
    if !(lowered.starts_with("https://") || lowered.starts_with("http://")) {
        return Err("Only http and https URLs can be opened externally.".to_string());
    }

    let mut command = external_url_command(trimmed);
    command
        .spawn()
        .map(|_| ())
        .map_err(|error| format!("Failed to open external URL: {error}"))
}

/// Reinicia el backend desde la app (Setup tras guardar claves o cambiar demo/live).
///
/// Para el backend actual cerrando su stdin, espera a que salga (o lo termina pasado
/// RESTART_STOP_TIMEOUT), lo vuelve a lanzar con la misma configuración, puerto y token y
/// devuelve el control cuando /health responde. El frontend recarga la página después.
#[tauri::command]
async fn restart_backend(
    app: AppHandle,
    webview_window: WebviewWindow,
) -> Result<RestartOutcome, RestartFailure> {
    if webview_window.label() != "main" {
        return Err(RestartFailure::new(
            "Only the main Gamma window can restart the backend.",
            None,
        ));
    }
    // La espera es bloqueante (procesos y sondeo HTTP): fuera del hilo principal para no
    // congelar la interfaz mientras dura.
    tauri::async_runtime::spawn_blocking(move || restart_backend_blocking(&app))
        .await
        .map_err(|error| RestartFailure::new(format!("The restart task failed: {error}"), None))?
}

fn restart_backend_blocking(app: &AppHandle) -> Result<RestartOutcome, RestartFailure> {
    let state = app.state::<DesktopState>();
    let Some(_guard) = RestartGuard::acquire(&state.restarting) else {
        return Err(RestartFailure::new(
            "A backend restart is already in progress.",
            None,
        ));
    };
    let session = state
        .session
        .lock()
        .map_err(|_| RestartFailure::new("Desktop state lock poisoned", None))?
        .clone()
        .ok_or_else(|| {
            RestartFailure::new(
                "The backend has not finished its first start yet. Close and reopen Gamma if it does not start.",
                None,
            )
        })?;
    let log_dir = session.launch.log_dir.clone();
    match restart_child(&state.child, &session) {
        Ok(stop) => Ok(RestartOutcome {
            api_base: session.api_base.clone(),
            log_dir: log_dir.display().to_string(),
            previous_backend: stop.label(),
        }),
        Err(message) => {
            // Como en el arranque: queda constancia en logs aunque el usuario cierre la app.
            let _ = fs::write(log_dir.join(RESTART_FAILURE_FILE), &message);
            Err(RestartFailure::new(message, Some(&log_dir)))
        }
    }
}

/// Núcleo del reinicio, sin estado de Tauri para poder probarlo con un proceso de prueba.
fn restart_child(
    slot: &Mutex<Option<Child>>,
    session: &BackendSession,
) -> Result<StopOutcome, String> {
    let previous = slot
        .lock()
        .map_err(|_| "Backend state lock poisoned".to_string())?
        .take();
    let stop = match previous {
        Some(mut child) => stop_backend_gracefully(&mut child, RESTART_STOP_TIMEOUT),
        None => StopOutcome::NotRunning,
    };
    wait_for_port_release(session.api_port, PORT_RELEASE_TIMEOUT)?;
    let restart_failure = session.launch.log_dir.join(RESTART_FAILURE_FILE);
    clear_startup_artifacts([
        session.launch.failure_report.as_path(),
        restart_failure.as_path(),
    ])?;
    let mut child = spawn_backend(
        &session.launch,
        session.api_port,
        &session.api_session_token,
    )
    .map_err(|error| format!("{error}\n\n{}", startup_diagnostics(&session.launch)))?;
    let health_url = format!("{}/health", session.api_base);
    wait_for_health(&mut child, &health_url, &session.launch)?;
    *slot
        .lock()
        .map_err(|_| "Backend state lock poisoned".to_string())? = Some(child);
    Ok(stop)
}

/// Pide un apagado ordenado cerrando stdin y espera a que el proceso salga; si no sale antes
/// de `timeout`, lo termina. Nunca deja el proceso vivo.
fn stop_backend_gracefully(child: &mut Child, timeout: Duration) -> StopOutcome {
    if matches!(child.try_wait(), Ok(Some(_))) {
        return StopOutcome::NotRunning;
    }
    drop(child.stdin.take());
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if matches!(child.try_wait(), Ok(Some(_))) {
            return StopOutcome::Graceful;
        }
        thread::sleep(Duration::from_millis(100));
    }
    let _ = child.kill();
    let _ = child.wait();
    StopOutcome::Forced
}

/// Espera a que el puerto del backend anterior quede libre antes de lanzar el nuevo. En
/// desarrollo el ejecutable es el lanzador del venv, cuyo proceso hijo puede tardar un instante
/// más en cerrar el socket.
fn wait_for_port_release(port: u16, timeout: Duration) -> Result<(), String> {
    let deadline = Instant::now() + timeout;
    loop {
        match TcpListener::bind((API_HOST, port)) {
            Ok(listener) => {
                drop(listener);
                return Ok(());
            }
            Err(error) if Instant::now() >= deadline => {
                return Err(format!(
                    "Port {port} on {API_HOST} was still in use {} seconds after the previous backend stopped: {error}. Another program may be using it; close Gamma and open it again.",
                    timeout.as_secs()
                ));
            }
            Err(_) => thread::sleep(Duration::from_millis(200)),
        }
    }
}

#[cfg(target_os = "windows")]
fn external_url_command(url: &str) -> Command {
    let mut command = Command::new("rundll32");
    command.arg("url.dll,FileProtocolHandler").arg(url);
    command
}

#[cfg(target_os = "macos")]
fn external_url_command(url: &str) -> Command {
    let mut command = Command::new("open");
    command.arg(url);
    command
}

#[cfg(all(unix, not(target_os = "macos")))]
fn external_url_command(url: &str) -> Command {
    let mut command = Command::new("xdg-open");
    command.arg(url);
    command
}

fn bootstrap_backend(app: &AppHandle) -> Result<(), String> {
    let api_port = select_api_port()?;
    let api_base = format!("http://{API_HOST}:{api_port}");
    let api_session_token = generate_session_token()?;
    let health_url = format!("{api_base}/health");
    let launch = resolve_backend_launch(app)?;
    {
        let state = app.state::<DesktopState>();
        state.frontend_loaded.store(false, Ordering::SeqCst);
        *state
            .api_base
            .lock()
            .map_err(|_| "Desktop state lock poisoned".to_string())? = Some(api_base.clone());
        *state
            .api_session_token
            .lock()
            .map_err(|_| "Desktop state lock poisoned".to_string())? =
            Some(api_session_token.clone());
        *state
            .session
            .lock()
            .map_err(|_| "Desktop state lock poisoned".to_string())? = Some(BackendSession {
            launch: launch.clone(),
            api_port,
            api_base: api_base.clone(),
            api_session_token: api_session_token.clone(),
        });
    }

    update_splash(
        app,
        &format!("Starting {} backend", launch.mode.label()),
        &format!(
            "Launching {} from {}",
            launch.mode.label(),
            launch.executable.display()
        ),
    );

    let mut child = spawn_backend(&launch, api_port, &api_session_token)?;

    update_splash(
        app,
        "Waiting for health",
        &format!("Polling {health_url} before the main window is created."),
    );
    wait_for_health(&mut child, &health_url, &launch)?;

    {
        let state = app.state::<DesktopState>();
        *state
            .child
            .lock()
            .map_err(|_| "Backend state lock poisoned".to_string())? = Some(child);
    }

    update_splash(
        app,
        "Loading frontend",
        "Backend is ready. Waiting for the desktop UI to finish loading.",
    );
    create_main_window(app, &api_base, &api_session_token)?;
    wait_for_frontend_load(app)?;
    reveal_main_window(app)?;
    Ok(())
}

fn resolve_backend_launch(app: &AppHandle) -> Result<BackendLaunch, String> {
    let runtime_root = app_data_root(app)?;
    let cache_dir = runtime_root.join("cache");
    let history_dir = runtime_root.join("data");
    let log_dir = runtime_root.join("logs");
    fs::create_dir_all(&cache_dir).map_err(|error| {
        format!(
            "Failed to create cache directory {}: {error}",
            cache_dir.display()
        )
    })?;
    fs::create_dir_all(&history_dir).map_err(|error| {
        format!(
            "Failed to create history directory {}: {error}",
            history_dir.display()
        )
    })?;
    fs::create_dir_all(&log_dir).map_err(|error| {
        format!(
            "Failed to create log directory {}: {error}",
            log_dir.display()
        )
    })?;

    let failure_report = log_dir.join("backend-failure.txt");
    let stdout_log = log_dir.join("backend-stdout.log");
    let stderr_log = log_dir.join("backend-stderr.log");
    let shell_failure = log_dir.join("shell-startup-failure.txt");
    clear_startup_artifacts([
        failure_report.as_path(),
        stdout_log.as_path(),
        stderr_log.as_path(),
        shell_failure.as_path(),
    ])?;

    let bundled_executable = bundled_backend_executable(app)?;
    let choice = choose_backend(
        cfg!(debug_assertions),
        env_flag(USE_BUNDLED_BACKEND_ENV),
        env::var("GAMMA_REPO_ROOT").is_ok(),
        bundled_executable.is_some(),
    );
    if let (BackendChoice::Bundled, Some(executable)) = (choice, bundled_executable) {
        let working_dir = executable
            .parent()
            .ok_or_else(|| {
                format!(
                    "Bundled backend path has no parent: {}",
                    executable.display()
                )
            })?
            .to_path_buf();
        // PyInstaller 6 deja los datos añadidos con --add-data dentro de "_internal"; las
        // versiones anteriores los dejaban junto al ejecutable. Se aceptan ambas ubicaciones.
        let sample_data_candidates = [
            working_dir.join("_internal").join("sample_data"),
            working_dir.join("sample_data"),
        ];
        let sample_data_dir = match sample_data_candidates.iter().find(|path| path.exists()) {
            Some(path) => path.clone(),
            None => {
                return Err(format!(
                    "Bundled backend sample data directory is missing under {}",
                    working_dir.display()
                ))
            }
        };
        return Ok(BackendLaunch {
            mode: BackendMode::Bundled,
            executable,
            args: Vec::new(),
            working_dir,
            sample_data_dir,
            cache_dir,
            history_dir,
            log_dir,
            failure_report,
            stdout_log,
            stderr_log,
        });
    }

    if choice == BackendChoice::MissingBundle {
        let resource_dir = app
            .path()
            .resource_dir()
            .map(|path| path.display().to_string())
            .unwrap_or_else(|_| "<unknown>".to_string());
        return Err(if cfg!(debug_assertions) {
            format!(
                "{USE_BUNDLED_BACKEND_ENV} is set but no packaged backend was found under {resource_dir}. Package it with 'npm run backend:package' or unset {USE_BUNDLED_BACKEND_ENV} to use the repository backend."
            )
        } else {
            format!(
                "The packaged Gamma backend is missing from this installation (looked under {resource_dir}). Reinstall Gamma."
            )
        });
    }

    let repo_root = find_repo_root().ok_or_else(|| {
        "Unable to locate the Gamma repository root. Set GAMMA_REPO_ROOT if you are running from a non-standard location.".to_string()
    })?;
    let executable = python_path(&repo_root)?;
    let sample_data_dir = repo_root.join("sample_data");
    if !sample_data_dir.exists() {
        return Err(format!(
            "Repository sample data directory is missing at {}",
            sample_data_dir.display()
        ));
    }
    Ok(BackendLaunch {
        mode: BackendMode::Development,
        executable,
        args: vec!["-m".into(), "src.api.desktop_entry".into()],
        working_dir: repo_root.clone(),
        sample_data_dir,
        cache_dir,
        history_dir,
        log_dir,
        failure_report,
        stdout_log,
        stderr_log,
    })
}

fn app_data_root(app: &AppHandle) -> Result<PathBuf, String> {
    let root = match env::var("GAMMA_APP_DATA_DIR") {
        Ok(value) if !value.trim().is_empty() => PathBuf::from(value.trim()),
        _ => app
            .path()
            .app_data_dir()
            .map_err(|error| format!("Failed to resolve the Gamma app-data directory: {error}"))?
            .join("runtime"),
    };
    fs::create_dir_all(&root).map_err(|error| {
        format!(
            "Failed to create app-data directory {}: {error}",
            root.display()
        )
    })?;
    Ok(root)
}

fn record_startup_failure(app: &AppHandle, detail: &str) {
    let Ok(root) = app_data_root(app) else {
        return;
    };
    let log_dir = root.join("logs");
    if fs::create_dir_all(&log_dir).is_err() {
        return;
    }
    let _ = fs::write(log_dir.join("shell-startup-failure.txt"), detail);
}

fn bundled_backend_executable(app: &AppHandle) -> Result<Option<PathBuf>, String> {
    let resource_dir = match app.path().resource_dir() {
        Ok(path) => path,
        Err(_) => return Ok(None),
    };
    // tauri.conf.json declara los recursos con el patrón "resources/**/*", que conserva la
    // carpeta "resources" dentro del directorio de recursos instalado. Se aceptan ambas
    // ubicaciones para no depender de cómo el empaquetador aplane las rutas.
    let candidates = [
        resource_dir.join("backend"),
        resource_dir.join("resources").join("backend"),
    ];
    Ok(candidates
        .iter()
        .map(|base| {
            base.join(BUNDLED_BACKEND_NAME)
                .join(executable_name(BUNDLED_BACKEND_NAME))
        })
        .find(|executable| executable.exists()))
}

fn clear_startup_artifacts<'a>(paths: impl IntoIterator<Item = &'a Path>) -> Result<(), String> {
    for path in paths {
        match fs::remove_file(path) {
            Ok(()) => {}
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => {}
            Err(error) => {
                return Err(format!(
                    "Failed to clear stale startup artifact {}: {error}",
                    path.display()
                ))
            }
        }
    }
    Ok(())
}

fn executable_name(base_name: &str) -> String {
    if cfg!(target_os = "windows") {
        format!("{base_name}.exe")
    } else {
        base_name.to_string()
    }
}

fn spawn_backend(
    launch: &BackendLaunch,
    api_port: u16,
    api_session_token: &str,
) -> Result<Child, String> {
    let mut command = Command::new(&launch.executable);
    command
        .current_dir(&launch.working_dir)
        .env("GAMMA_API_PORT", api_port.to_string())
        .env("GAMMA_SESSION_TOKEN", api_session_token)
        .env("CACHE_DIR", &launch.cache_dir)
        .env("PORTFOLIO_HISTORY_DIR", &launch.history_dir)
        .env("SAMPLE_DATA_DIR", &launch.sample_data_dir)
        .env("GAMMA_LOG_DIR", &launch.log_dir)
        .env("GAMMA_BACKEND_FAILURE_REPORT", &launch.failure_report)
        .env(
            "GAMMA_APP_DATA_DIR",
            launch.cache_dir.parent().unwrap_or(&launch.cache_dir),
        )
        // stdin queda como canal de apagado: cerrarlo (reinicio) o que el shell termine pide al
        // backend una salida ordenada.
        .env(SHUTDOWN_ON_STDIN_CLOSE_ENV, "1")
        .stdin(Stdio::piped());

    for key in [
        "MOCK_DATA",
        "LOG_LEVEL",
        "IB_MARKET_DATA_MODE",
        "IB_HOST",
        "IB_PORT",
        "IB_CLIENT_ID",
        "IB_ACCOUNT",
        "OPENAI_API_KEY",
    ] {
        if let Ok(value) = env::var(key) {
            command.env(key, value);
        }
    }

    for (key, value) in env::vars() {
        if key.starts_with("GAMMA_COPILOT_") {
            command.env(key, value);
        }
    }

    for arg in &launch.args {
        command.arg(arg);
    }

    let stdout = File::create(&launch.stdout_log).map_err(|error| {
        format!(
            "Failed to create backend stdout log {}: {error}",
            launch.stdout_log.display()
        )
    })?;
    let stderr = File::create(&launch.stderr_log).map_err(|error| {
        format!(
            "Failed to create backend stderr log {}: {error}",
            launch.stderr_log.display()
        )
    })?;
    command
        .stdout(Stdio::from(stdout))
        .stderr(Stdio::from(stderr));

    command.spawn().map_err(|error| {
        format!(
            "Failed to start {} backend with {}: {error}",
            launch.mode.label(),
            launch.executable.display()
        )
    })
}

fn wait_for_health(
    child: &mut Child,
    health_url: &str,
    launch: &BackendLaunch,
) -> Result<(), String> {
    let client = Client::builder()
        .no_proxy()
        .timeout(Duration::from_secs(2))
        .build()
        .map_err(|error| format!("Failed to build health-check client: {error}"))?;
    let deadline = Instant::now() + HEALTH_TIMEOUT;
    let mut last_error = String::from("health endpoint not reachable yet");
    while Instant::now() < deadline {
        if let Some(status) = child
            .try_wait()
            .map_err(|error| format!("Failed to inspect backend process: {error}"))?
        {
            return Err(format!(
                "Backend exited early with status {status}.\n\n{}",
                startup_diagnostics(launch)
            ));
        }
        match client.get(health_url).send() {
            Ok(response) if response.status().is_success() => return Ok(()),
            Ok(response) => {
                last_error = format!("health returned {}", response.status());
            }
            Err(error) => {
                last_error = error.to_string();
            }
        }
        thread::sleep(Duration::from_millis(250));
    }
    let _ = child.kill();
    let _ = child.wait();
    Err(format!(
        "Timed out after {} seconds waiting for backend health. Last error: {last_error}\n\n{}",
        HEALTH_TIMEOUT.as_secs(),
        startup_diagnostics(launch)
    ))
}

fn startup_diagnostics(launch: &BackendLaunch) -> String {
    let mut parts = vec![
        format!("Failure report: {}", launch.failure_report.display()),
        format!("stderr log: {}", launch.stderr_log.display()),
        format!("stdout log: {}", launch.stdout_log.display()),
    ];
    if let Some(report) = read_tail(&launch.failure_report) {
        parts.push(format!("Failure report tail:\n{report}"));
    } else if let Some(stderr) = read_tail(&launch.stderr_log) {
        parts.push(format!("stderr tail:\n{stderr}"));
    }
    parts.join("\n")
}

fn read_tail(path: &Path) -> Option<String> {
    let bytes = fs::read(path).ok()?;
    if bytes.is_empty() {
        return None;
    }
    let start = bytes.len().saturating_sub(LOG_TAIL_BYTES);
    let content = String::from_utf8_lossy(&bytes[start..]).trim().to_string();
    if content.is_empty() {
        None
    } else {
        Some(content)
    }
}

fn create_main_window(
    app: &AppHandle,
    api_base: &str,
    api_session_token: &str,
) -> Result<(), String> {
    if app.get_webview_window("main").is_some() {
        return Ok(());
    }
    let api_base_json =
        serde_json::to_string(api_base).unwrap_or_else(|_| "\"http://127.0.0.1:8000\"".to_string());
    let api_session_json =
        serde_json::to_string(api_session_token).unwrap_or_else(|_| "\"\"".to_string());
    let init_script = format!(
        "window.__GAMMA_API_BASE__ = {api_base_json}; window.__GAMMA_SESSION_TOKEN__ = {api_session_json};"
    );
    let window_config = app
        .config()
        .app
        .windows
        .iter()
        .find(|window| window.label == "main")
        .cloned()
        .ok_or_else(|| "Main window config is missing".to_string())?;
    let window = WebviewWindowBuilder::from_config(app, &window_config)
        .map_err(|error| format!("Failed to create main window builder: {error}"))?
        .visible(false)
        .initialization_script(&init_script)
        .build()
        .map_err(|error| format!("Failed to create main window: {error}"))?;
    let _ = window.hide();
    Ok(())
}

fn wait_for_frontend_load(app: &AppHandle) -> Result<(), String> {
    let state = app.state::<DesktopState>();
    let deadline = Instant::now() + FRONTEND_LOAD_TIMEOUT;
    while Instant::now() < deadline {
        if state.frontend_loaded.load(Ordering::SeqCst) {
            return Ok(());
        }
        thread::sleep(Duration::from_millis(100));
    }
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.close();
    }
    Err("Timed out waiting for the desktop frontend to finish loading.".to_string())
}

fn reveal_main_window(app: &AppHandle) -> Result<(), String> {
    let window = app
        .get_webview_window("main")
        .ok_or_else(|| "Main window was not available to show.".to_string())?;
    window
        .show()
        .map_err(|error| format!("Failed to show main window: {error}"))?;
    let _ = window.unminimize();
    let _ = window.set_focus();
    if let Some(splash) = app.get_webview_window("splashscreen") {
        let _ = splash.close();
    }
    Ok(())
}

fn write_smoke_marker(app: &AppHandle, window_label: &str) -> Result<(), String> {
    let marker = match env::var("GAMMA_DESKTOP_SMOKE_FILE") {
        Ok(value) if !value.trim().is_empty() => PathBuf::from(value),
        _ => return Ok(()),
    };
    if let Some(parent) = marker.parent() {
        fs::create_dir_all(parent).map_err(|error| {
            format!(
                "Failed to create desktop smoke marker directory {}: {error}",
                parent.display()
            )
        })?;
    }
    let api_base = app
        .state::<DesktopState>()
        .api_base
        .lock()
        .map_err(|_| "Desktop state lock poisoned".to_string())?
        .clone()
        .unwrap_or_else(|| format!("http://{API_HOST}:{DEFAULT_API_PORT}"));
    let payload = serde_json::json!({
        "status": "ok",
        "client": "tauri",
        "window": window_label,
        "apiBase": api_base,
    });
    let body = serde_json::to_vec(&payload)
        .map_err(|error| format!("Failed to encode desktop smoke marker: {error}"))?;
    fs::write(&marker, body).map_err(|error| {
        format!(
            "Failed to write desktop smoke marker {}: {error}",
            marker.display()
        )
    })
}

fn generate_session_token() -> Result<String, String> {
    let mut bytes = [0_u8; 32];
    getrandom::getrandom(&mut bytes)
        .map_err(|error| format!("Failed to generate API session token: {error}"))?;
    Ok(hex_encode(&bytes))
}

fn hex_encode(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut output = String::with_capacity(bytes.len() * 2);
    for byte in bytes {
        output.push(HEX[(byte >> 4) as usize] as char);
        output.push(HEX[(byte & 0x0f) as usize] as char);
    }
    output
}

fn update_splash(app: &AppHandle, headline: &str, detail: &str) {
    if let Some(window) = app.get_webview_window("splashscreen") {
        let headline_json =
            serde_json::to_string(headline).unwrap_or_else(|_| "\"Status\"".to_string());
        let detail_json = serde_json::to_string(detail).unwrap_or_else(|_| "\"\"".to_string());
        let script = format!(
            "window.__GAMMA_SET_STATUS__ && window.__GAMMA_SET_STATUS__({headline_json}, {detail_json});"
        );
        let _ = window.eval(&script);
    }
}

fn find_repo_root() -> Option<PathBuf> {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(root) = env::var("GAMMA_REPO_ROOT") {
        candidates.push(PathBuf::from(root));
    }
    if let Ok(current_dir) = env::current_dir() {
        candidates.push(current_dir);
    }
    if let Ok(exe) = env::current_exe() {
        for ancestor in exe.ancestors() {
            candidates.push(ancestor.to_path_buf());
        }
    }
    // La ruta del repositorio en la máquina que compila solo se incluye en builds de desarrollo:
    // en release no debe quedar compilada en el binario que se distribuye.
    #[cfg(debug_assertions)]
    {
        let manifest_root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("..")
            .join("..");
        candidates.push(manifest_root);
    }

    candidates
        .into_iter()
        .find(|candidate| is_repo_root(candidate))
}

fn is_repo_root(candidate: &Path) -> bool {
    candidate.join(".venv").exists()
        && candidate.join("pyproject.toml").exists()
        && candidate.join("src").join("api").join("main.py").exists()
}

fn select_api_port() -> Result<u16, String> {
    if let Ok(value) = env::var("GAMMA_API_PORT") {
        let trimmed = value.trim();
        let port = trimmed
            .parse::<u16>()
            .map_err(|error| format!("Invalid GAMMA_API_PORT value '{trimmed}': {error}"))?;
        if port == 0 {
            return Err("GAMMA_API_PORT must be greater than 0.".to_string());
        }
        return Ok(port);
    }
    if TcpListener::bind((API_HOST, DEFAULT_API_PORT)).is_ok() {
        return Ok(DEFAULT_API_PORT);
    }
    let listener = TcpListener::bind((API_HOST, 0))
        .map_err(|error| format!("Unable to reserve a local API port: {error}"))?;
    listener
        .local_addr()
        .map(|address| address.port())
        .map_err(|error| format!("Unable to inspect the reserved API port: {error}"))
}

fn python_path(repo_root: &Path) -> Result<PathBuf, String> {
    let windows_python = repo_root.join(".venv").join("Scripts").join("python.exe");
    if windows_python.exists() {
        return Ok(windows_python);
    }
    let unix_python = repo_root.join(".venv").join("bin").join("python");
    if unix_python.exists() {
        return Ok(unix_python);
    }
    Err(format!(
        "No virtualenv Python found under {}",
        repo_root.join(".venv").display()
    ))
}

/// Para el backend al cerrar la app: cierra su stdin (uvicorn termina las peticiones abiertas y
/// ejecuta runtime.shutdown()) y solo lo termina a la fuerza si no sale en EXIT_STOP_TIMEOUT.
/// En desarrollo, matar el lanzador python.exe del venv podía dejar huérfano el intérprete real
/// con el puerto ocupado; con stdin cerrado salen los dos.
fn stop_backend_on_exit(app: &AppHandle) {
    let state = app.state::<DesktopState>();
    let log_dir = state
        .session
        .lock()
        .ok()
        .and_then(|session| session.as_ref().map(|session| session.launch.log_dir.clone()));
    let Some((outcome, elapsed)) = stop_child_slot(&state.child, EXIT_STOP_TIMEOUT) else {
        return;
    };
    if let Some(log_dir) = log_dir {
        let _ = record_exit_outcome(&log_dir, outcome, elapsed);
    }
}

/// Núcleo de la parada al salir, sin estado de Tauri para poder probarlo con procesos reales.
/// Devuelve None si no había backend que parar.
fn stop_child_slot(slot: &Mutex<Option<Child>>, timeout: Duration) -> Option<(StopOutcome, Duration)> {
    let mut child = slot.lock().ok()?.take()?;
    let started = Instant::now();
    let outcome = stop_backend_gracefully(&mut child, timeout);
    Some((outcome, started.elapsed()))
}

fn record_exit_outcome(log_dir: &Path, outcome: StopOutcome, elapsed: Duration) -> std::io::Result<()> {
    fs::write(
        log_dir.join(EXIT_OUTCOME_FILE),
        format!("{} after {} ms\n", outcome.label(), elapsed.as_millis()),
    )
}

impl Drop for DesktopState {
    fn drop(&mut self) {
        if let Ok(mut child) = self.child.lock() {
            if let Some(process) = child.as_mut() {
                let _ = process.kill();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};

    // Los tests vuelven a lanzar este mismo ejecutable con un filtro exacto para tener un proceso
    // hijo real: un backend falso (cuando spawn_backend pone SHUTDOWN_ON_STDIN_CLOSE_ENV) o un
    // proceso que espera el EOF de stdin o lo ignora (CHILD_MODE_ENV).
    const CHILD_MODE_ENV: &str = "GAMMA_SHELL_TEST_CHILD";
    const CHILD_TEST_ARGS: [&str; 4] = [
        "tests::test_child_process",
        "--exact",
        "--nocapture",
        "--test-threads=1",
    ];

    #[test]
    fn test_child_process() {
        if env::var(SHUTDOWN_ON_STDIN_CLOSE_ENV).as_deref() == Ok("1") {
            run_fake_backend();
            return;
        }
        match env::var(CHILD_MODE_ENV).as_deref() {
            Ok("wait-for-eof") => {
                let _ = std::io::stdin().read_to_end(&mut Vec::new());
            }
            Ok("ignore-stdin") => thread::sleep(Duration::from_secs(60)),
            // Sin variables es un test vacío en el proceso de tests normal.
            _ => {}
        }
    }

    /// Responde 200 a cualquier petición en GAMMA_API_PORT y sale cuando stdin se cierra,
    /// anotando cada arranque (con el token recibido) y cada parada en CACHE_DIR/journal.txt.
    fn run_fake_backend() {
        let port: u16 = env::var("GAMMA_API_PORT").unwrap().parse().unwrap();
        let journal = PathBuf::from(env::var("CACHE_DIR").unwrap()).join("journal.txt");
        let token = env::var("GAMMA_SESSION_TOKEN").unwrap_or_default();
        append_line(&journal, &format!("start {} {token}", std::process::id()));
        let listener = TcpListener::bind((API_HOST, port)).expect("fake backend could not bind");
        thread::spawn(move || {
            for mut stream in listener.incoming().flatten() {
                let mut buffer = [0_u8; 1024];
                let _ = stream.read(&mut buffer);
                let _ = stream.write_all(
                    b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok",
                );
            }
        });
        let _ = std::io::stdin().read_to_end(&mut Vec::new());
        append_line(&journal, &format!("stop {}", std::process::id()));
    }

    fn append_line(path: &Path, line: &str) {
        let mut file = fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(path)
            .unwrap();
        writeln!(file, "{line}").unwrap();
    }

    fn temp_root(name: &str) -> PathBuf {
        let root = env::temp_dir().join(format!("gamma-shell-test-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        fs::create_dir_all(&root).unwrap();
        root
    }

    fn free_port() -> u16 {
        TcpListener::bind((API_HOST, 0))
            .unwrap()
            .local_addr()
            .unwrap()
            .port()
    }

    fn fake_session(root: &Path) -> BackendSession {
        let log_dir = root.join("logs");
        let cache_dir = root.join("cache");
        fs::create_dir_all(&log_dir).unwrap();
        fs::create_dir_all(&cache_dir).unwrap();
        let port = free_port();
        BackendSession {
            launch: BackendLaunch {
                mode: BackendMode::Development,
                executable: env::current_exe().unwrap(),
                args: CHILD_TEST_ARGS.iter().map(|arg| arg.to_string()).collect(),
                working_dir: root.to_path_buf(),
                sample_data_dir: root.to_path_buf(),
                cache_dir,
                history_dir: root.join("data"),
                log_dir: log_dir.clone(),
                failure_report: log_dir.join("backend-failure.txt"),
                stdout_log: log_dir.join("backend-stdout.log"),
                stderr_log: log_dir.join("backend-stderr.log"),
            },
            api_port: port,
            api_base: format!("http://{API_HOST}:{port}"),
            api_session_token: "test-session-token".to_string(),
        }
    }

    fn spawn_helper(mode: &str) -> Child {
        Command::new(env::current_exe().unwrap())
            .args(CHILD_TEST_ARGS)
            .env(CHILD_MODE_ENV, mode)
            .stdin(Stdio::piped())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .unwrap()
    }

    #[test]
    fn restart_stops_the_backend_cleanly_and_reuses_port_and_token() {
        let root = temp_root("restart");
        let session = fake_session(&root);
        let mut first = spawn_backend(
            &session.launch,
            session.api_port,
            &session.api_session_token,
        )
        .unwrap();
        let health_url = format!("{}/health", session.api_base);
        // La comprobación de salud deja una conexión cerrada por el servidor (TIME_WAIT) en ese
        // puerto: el reinicio tiene que poder volver a escuchar en él igualmente.
        wait_for_health(&mut first, &health_url, &session.launch).unwrap();
        let slot = Mutex::new(Some(first));
        fs::write(session.launch.failure_report.as_path(), "stale").unwrap();

        let outcome = restart_child(&slot, &session).unwrap();

        assert_eq!(outcome, StopOutcome::Graceful);
        assert!(
            !session.launch.failure_report.exists(),
            "a stale failure report must not survive a restart"
        );
        let journal = fs::read_to_string(session.launch.cache_dir.join("journal.txt")).unwrap();
        let lines: Vec<&str> = journal.lines().collect();
        assert_eq!(lines.len(), 3, "unexpected journal: {journal}");
        let first_pid = lines[0].split(' ').nth(1).unwrap();
        assert_eq!(lines[0], format!("start {first_pid} test-session-token"));
        assert_eq!(lines[1], format!("stop {first_pid}"));
        assert!(lines[2].starts_with("start ") && lines[2].ends_with(" test-session-token"));
        assert_ne!(lines[2].split(' ').nth(1).unwrap(), first_pid);
        Client::builder()
            .no_proxy()
            .build()
            .unwrap()
            .get(&health_url)
            .send()
            .unwrap()
            .error_for_status()
            .unwrap();

        let mut second = slot
            .lock()
            .unwrap()
            .take()
            .expect("restart must keep the new backend");
        assert_eq!(
            stop_backend_gracefully(&mut second, Duration::from_secs(10)),
            StopOutcome::Graceful
        );
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn restart_reports_where_the_logs_are_when_the_backend_cannot_start() {
        let root = temp_root("restart-failure");
        let mut session = fake_session(&root);
        session.launch.executable = root.join("missing-backend.exe");
        let slot = Mutex::new(None);

        let error = restart_child(&slot, &session).unwrap_err();

        assert!(
            error.contains("Failed to start development backend"),
            "{error}"
        );
        assert!(error.contains("backend-stderr.log"), "{error}");
        assert!(slot.lock().unwrap().is_none());
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn stop_closes_stdin_and_waits_for_a_clean_exit() {
        let mut child = spawn_helper("wait-for-eof");
        assert_eq!(
            stop_backend_gracefully(&mut child, Duration::from_secs(10)),
            StopOutcome::Graceful
        );
        assert!(child.try_wait().unwrap().is_some());
    }

    #[test]
    fn stop_forces_a_backend_that_does_not_exit_in_time() {
        let mut child = spawn_helper("ignore-stdin");
        assert_eq!(
            stop_backend_gracefully(&mut child, Duration::from_millis(500)),
            StopOutcome::Forced
        );
        assert!(child.try_wait().unwrap().is_some());
    }

    #[test]
    fn stop_reports_a_backend_that_already_exited() {
        let mut child = spawn_helper("wait-for-eof");
        drop(child.stdin.take());
        child.wait().unwrap();
        assert_eq!(
            stop_backend_gracefully(&mut child, Duration::from_secs(1)),
            StopOutcome::NotRunning
        );
    }

    #[test]
    fn port_release_waits_until_the_old_listener_closes() {
        let listener = TcpListener::bind((API_HOST, 0)).unwrap();
        let port = listener.local_addr().unwrap().port();
        let started = Instant::now();
        let holder = thread::spawn(move || {
            thread::sleep(Duration::from_millis(400));
            drop(listener);
        });
        wait_for_port_release(port, Duration::from_secs(5)).unwrap();
        assert!(started.elapsed() >= Duration::from_millis(300));
        holder.join().unwrap();
    }

    #[test]
    fn port_release_gives_up_while_another_program_holds_the_port() {
        let listener = TcpListener::bind((API_HOST, 0)).unwrap();
        let port = listener.local_addr().unwrap().port();
        let error = wait_for_port_release(port, Duration::from_millis(400)).unwrap_err();
        assert!(error.contains(&format!("Port {port}")), "{error}");
        drop(listener);
    }

    #[test]
    fn exit_stops_the_backend_through_stdin_and_records_it() {
        let root = temp_root("exit");
        let session = fake_session(&root);
        let mut child = spawn_backend(
            &session.launch,
            session.api_port,
            &session.api_session_token,
        )
        .unwrap();
        let health_url = format!("{}/health", session.api_base);
        wait_for_health(&mut child, &health_url, &session.launch).unwrap();
        let pid = child.id();
        let slot = Mutex::new(Some(child));

        let (outcome, elapsed) = stop_child_slot(&slot, Duration::from_secs(10)).unwrap();
        record_exit_outcome(&session.launch.log_dir, outcome, elapsed).unwrap();

        assert_eq!(outcome, StopOutcome::Graceful);
        assert!(slot.lock().unwrap().is_none(), "the backend must leave the slot");
        // El backend falso anota "stop" solo cuando sale por el EOF de stdin, no si lo matan.
        let journal = fs::read_to_string(session.launch.cache_dir.join("journal.txt")).unwrap();
        assert_eq!(journal.lines().last(), Some(format!("stop {pid}").as_str()), "{journal}");
        let recorded = fs::read_to_string(session.launch.log_dir.join(EXIT_OUTCOME_FILE)).unwrap();
        assert!(recorded.starts_with("graceful after "), "{recorded}");
        // El puerto queda libre para el próximo arranque.
        wait_for_port_release(session.api_port, Duration::from_secs(5)).unwrap();
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn exit_forces_a_backend_that_ignores_stdin() {
        let slot = Mutex::new(Some(spawn_helper("ignore-stdin")));
        let (outcome, elapsed) = stop_child_slot(&slot, Duration::from_millis(500)).unwrap();
        assert_eq!(outcome, StopOutcome::Forced);
        assert!(elapsed >= Duration::from_millis(500));
        assert!(slot.lock().unwrap().is_none());
    }

    #[test]
    fn exit_without_a_backend_does_nothing() {
        let slot: Mutex<Option<Child>> = Mutex::new(None);
        assert!(stop_child_slot(&slot, Duration::from_secs(1)).is_none());
    }

    #[test]
    fn backend_choice_depends_on_the_build_and_on_explicit_requests() {
        use BackendChoice::{Bundled, MissingBundle, Repository};
        // (build de desarrollo, GAMMA_USE_BUNDLED_BACKEND, GAMMA_REPO_ROOT, paquete presente)
        let cases = [
            // Desarrollo: un paquete antiguo en target/debug/resources no sustituye al código actual.
            ((true, false, false, true), Repository),
            ((true, false, true, true), Repository),
            ((true, false, false, false), Repository),
            // Desarrollo: el paquete solo si se pide; si falta, se informa sin recurrir al repositorio.
            ((true, true, false, true), Bundled),
            ((true, true, true, false), MissingBundle),
            // Release: siempre el paquete; el repositorio solo con GAMMA_REPO_ROOT si el paquete falta.
            ((false, false, false, true), Bundled),
            ((false, false, true, true), Bundled),
            ((false, false, true, false), Repository),
            ((false, false, false, false), MissingBundle),
            // La variable de desarrollo no cambia nada en release.
            ((false, true, false, true), Bundled),
        ];
        for ((debug, requested, repo_root, bundle), expected) in cases {
            assert_eq!(
                choose_backend(debug, requested, repo_root, bundle),
                expected,
                "debug={debug} requested={requested} repo_root={repo_root} bundle={bundle}"
            );
        }
    }

    #[test]
    fn boolean_env_values_are_parsed_strictly() {
        for value in ["1", "true", "TRUE", " yes ", "On"] {
            assert!(is_truthy(value), "{value:?} should be truthy");
        }
        for value in ["", "0", "false", "no", "off", "bundled"] {
            assert!(!is_truthy(value), "{value:?} should be falsy");
        }
    }

    #[test]
    fn only_one_restart_runs_at_a_time() {
        let flag = AtomicBool::new(false);
        let guard = RestartGuard::acquire(&flag).expect("first restart starts");
        assert!(RestartGuard::acquire(&flag).is_none());
        drop(guard);
        assert!(RestartGuard::acquire(&flag).is_some());
    }

    #[test]
    fn restart_results_serialize_in_the_shape_the_frontend_reads() {
        let failure = RestartFailure::new("Backend exited early", Some(Path::new("C:/Gamma/logs")));
        assert_eq!(
            serde_json::to_value(&failure).unwrap(),
            serde_json::json!({ "message": "Backend exited early", "logDir": "C:/Gamma/logs" })
        );
        let outcome = RestartOutcome {
            api_base: "http://127.0.0.1:8000".to_string(),
            log_dir: "C:/Gamma/logs".to_string(),
            previous_backend: StopOutcome::Forced.label(),
        };
        assert_eq!(
            serde_json::to_value(&outcome).unwrap(),
            serde_json::json!({
                "apiBase": "http://127.0.0.1:8000",
                "logDir": "C:/Gamma/logs",
                "previousBackend": "forced"
            })
        );
    }
}
