from __future__ import annotations

import logging
import os
import sys
import threading
import traceback
from pathlib import Path
from typing import Any

from src.utils.logging_config import setup_logging

API_HOST = "127.0.0.1"
DEFAULT_API_PORT = 8000
LOGGER = logging.getLogger("gamma.desktop_backend")
# El shell Tauri pone esta variable cuando mantiene abierta la tubería stdin del backend.
SHUTDOWN_ON_STDIN_CLOSE_ENV = "GAMMA_SHUTDOWN_ON_STDIN_CLOSE"
# Segundos que uvicorn espera a las peticiones en curso (streams NDJSON, WebSocket) antes de
# cancelarlas y ejecutar el lifespan de cierre. Sin límite, un stream abierto bloquearía el reinicio.
GRACEFUL_SHUTDOWN_SECONDS = 5


class ParentShutdownWatch:
    """Apagado ordenado cuando el proceso padre (el shell de escritorio) cierra stdin.

    El shell mantiene abierta la tubería stdin del backend mientras lo necesita. Al cerrarla
    (reinicio desde la app) o al terminar el propio shell, la lectura recibe EOF y el servidor sale
    por la ruta normal de uvicorn: deja de aceptar conexiones, espera a las peticiones en curso y
    ejecuta el lifespan de cierre, que llama a runtime.shutdown(). No abre ningún puerto: solo el
    proceso que lanzó el backend puede pedir el apagado.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requested = threading.Event()
        self._server: Any = None

    @property
    def requested(self) -> bool:
        return self._requested.is_set()

    def attach(self, server: Any) -> None:
        """Asocia el servidor uvicorn; si el EOF llegó antes, el servidor sale nada más arrancar."""
        with self._lock:
            self._server = server
            if self._requested.is_set():
                server.should_exit = True

    def request_shutdown(self) -> None:
        with self._lock:
            self._requested.set()
            if self._server is not None:
                # Mismo mecanismo que el manejador de señales de uvicorn: el bucle principal lo
                # comprueba en cada tick y empieza el apagado ordenado.
                self._server.should_exit = True

    def watch_fd(self, fd: int) -> threading.Thread:
        thread = threading.Thread(
            target=self._read_until_eof,
            args=(fd,),
            name="gamma-parent-shutdown-watch",
            daemon=True,
        )
        thread.start()
        return thread

    def _read_until_eof(self, fd: int) -> None:
        try:
            # Se descarta cualquier dato: lo único que cuenta es el fin de la tubería.
            while os.read(fd, 1024):
                pass
        except OSError:
            pass
        LOGGER.info("Desktop shell closed the backend stdin; shutting down cleanly")
        self.request_shutdown()


def _detach_stdin() -> int | None:
    """Devuelve un descriptor propio para la tubería stdin y deja fd 0 apuntando a NUL.

    En Windows, mientras un hilo tiene pendiente una lectura síncrona sobre la tubería, cualquier
    otra operación sobre ese mismo objeto (GetFileType, isatty) espera a que termine. Algunas DLL
    consultan stdin al cargarse (la inicialización de numpy se quedaba colgada), así que el hilo
    vigilante lee de un duplicado y el resto del proceso ve NUL como entrada estándar.
    """
    try:
        stdin_fd = sys.stdin.fileno() if sys.stdin is not None else 0
        watch_fd = os.dup(stdin_fd)
    except (AttributeError, OSError, ValueError):
        return None
    null_fd = os.open(os.devnull, os.O_RDONLY)
    try:
        os.dup2(null_fd, stdin_fd)
    finally:
        os.close(null_fd)
    if os.name == "nt":
        _point_windows_stdin_at(stdin_fd)
    return watch_fd


def _point_windows_stdin_at(fd: int) -> None:
    # El CRT ya actualiza el handle estándar en dup2; se repite por si una DLL lo lee directamente.
    try:
        import ctypes
        import msvcrt

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.SetStdHandle.argtypes = (ctypes.c_uint32, ctypes.c_void_p)
        kernel32.SetStdHandle.restype = ctypes.c_int
        std_input_handle = 0xFFFFFFF6  # STD_INPUT_HANDLE, (DWORD)-10
        kernel32.SetStdHandle(std_input_handle, msvcrt.get_osfhandle(fd))
    except (AttributeError, ImportError, OSError):
        pass


def _start_parent_shutdown_watch() -> ParentShutdownWatch | None:
    if (os.getenv(SHUTDOWN_ON_STDIN_CLOSE_ENV) or "").strip().lower() not in {"1", "true"}:
        return None
    watch_fd = _detach_stdin()
    if watch_fd is None:
        LOGGER.warning("Backend stdin is unavailable; the desktop shell can only stop this process by force")
        return None
    watch = ParentShutdownWatch()
    watch.watch_fd(watch_fd)
    return watch


def _resolve_failure_report_path() -> Path | None:
    value = (os.getenv("GAMMA_BACKEND_FAILURE_REPORT") or "").strip()
    return Path(value).expanduser() if value else None


def _write_failure_report(message: str) -> None:
    path = _resolve_failure_report_path()
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(message, encoding="utf-8")


def _clear_failure_report() -> None:
    path = _resolve_failure_report_path()
    if path is None or not path.exists():
        return
    path.unlink()


def _default_sample_data_dir() -> Path:
    if getattr(sys, "frozen", False):
        # PyInstaller 6 deja los datos de --add-data en la carpeta de contenidos ("_internal"),
        # que expone como sys._MEIPASS; las versiones anteriores los dejaban junto al ejecutable.
        bundle_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        return bundle_dir / "sample_data"
    return Path.cwd() / "sample_data"


def _configure_runtime_paths() -> None:
    if not os.getenv("SAMPLE_DATA_DIR"):
        os.environ["SAMPLE_DATA_DIR"] = str(_default_sample_data_dir())


def _api_port() -> int:
    value = (os.getenv("GAMMA_API_PORT") or "").strip()
    if not value:
        return DEFAULT_API_PORT
    port = int(value)
    if port <= 0:
        raise ValueError("GAMMA_API_PORT must be greater than 0.")
    return port


def main() -> int:
    _configure_runtime_paths()
    setup_logging()
    _clear_failure_report()
    # Antes de la carga pesada de la app: un cierre del shell durante el arranque también cuenta.
    parent_watch = _start_parent_shutdown_watch()

    try:
        port = _api_port()
        LOGGER.info("Initializing Gamma desktop backend runtime")
        import uvicorn

        from src.api.main import create_app

        app = create_app()
        LOGGER.info("Starting Gamma desktop backend on http://%s:%s", API_HOST, port)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host=API_HOST,
                port=port,
                log_level=(os.getenv("UVICORN_LOG_LEVEL") or os.getenv("LOG_LEVEL", "info")).lower(),
                access_log=(os.getenv("GAMMA_ACCESS_LOG", "false").lower() == "true"),
                timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
            )
        )
        if parent_watch is not None:
            parent_watch.attach(server)
        server.run()
        if not server.started:
            raise RuntimeError("Desktop backend exited before becoming ready.")
        # Queda en gamma.log (que no se trunca entre reinicios): el lifespan de cierre ya terminó.
        LOGGER.info("Gamma desktop backend stopped")
        return 0
    except Exception:
        failure = traceback.format_exc()
        LOGGER.exception("Desktop backend startup failed")
        _write_failure_report(failure)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
