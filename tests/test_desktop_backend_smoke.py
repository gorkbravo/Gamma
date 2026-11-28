from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_desktop_backend_entry_defers_application_import_until_main():
    repo_root = Path(__file__).resolve().parents[1]
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; import src.api.desktop_entry; "
                "raise SystemExit(int('src.api.main' in sys.modules))"
            ),
        ],
        cwd=str(repo_root),
        check=False,
    )
    assert completed.returncode == 0


def test_desktop_backend_entry_serves_health(tmp_path):
    repo_root = Path(__file__).resolve().parents[1]
    port = _free_port()
    log_dir = tmp_path / "logs"
    env = os.environ.copy()
    env.update(
        {
            "MOCK_DATA": "true",
            "GAMMA_API_PORT": str(port),
            "CACHE_DIR": str(tmp_path / "cache"),
            "PORTFOLIO_HISTORY_DIR": str(tmp_path / "data"),
            "SAMPLE_DATA_DIR": str((repo_root / "sample_data").resolve()),
            "GAMMA_LOG_DIR": str(log_dir),
            "GAMMA_BACKEND_FAILURE_REPORT": str(log_dir / "backend-failure.txt"),
        }
    )
    process = subprocess.Popen(
        [sys.executable, "-m", "src.api.desktop_entry"],
        cwd=str(repo_root),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.time() + 20
        last_error = None
        while time.time() < deadline:
            if process.poll() is not None:
                failure_report = log_dir / "backend-failure.txt"
                failure_detail = failure_report.read_text(encoding="utf-8") if failure_report.exists() else ""
                raise AssertionError(
                    f"desktop backend exited early with code {process.returncode}\n{failure_detail}".strip()
                )
            try:
                response = httpx.get(f"http://127.0.0.1:{port}/health", timeout=1.0)
                assert response.status_code == 200
                assert response.json()["status"] == "ok"
                return
            except Exception as exc:  # pragma: no cover - retry loop
                last_error = exc
                time.sleep(0.25)
        raise AssertionError(f"desktop backend health check timed out: {last_error}")
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


class _FakeServer:
    should_exit = False


def test_parent_shutdown_watch_stops_the_server_when_stdin_closes():
    from src.api.desktop_entry import ParentShutdownWatch

    read_fd, write_fd = os.pipe()
    watch = ParentShutdownWatch()
    server = _FakeServer()
    watch.attach(server)
    thread = watch.watch_fd(read_fd)
    try:
        # Los datos que escriba el shell no cuentan como petición de apagado.
        os.write(write_fd, b"ping\n")
        time.sleep(0.2)
        assert server.should_exit is False
        os.close(write_fd)
        thread.join(timeout=5)
        assert not thread.is_alive()
        assert watch.requested is True
        assert server.should_exit is True
    finally:
        os.close(read_fd)


def test_parent_shutdown_watch_applies_an_early_request_on_attach():
    from src.api.desktop_entry import ParentShutdownWatch

    watch = ParentShutdownWatch()
    watch.request_shutdown()
    server = _FakeServer()
    watch.attach(server)
    assert server.should_exit is True


def test_parent_shutdown_watch_is_off_without_the_shell_flag(monkeypatch):
    from src.api import desktop_entry

    monkeypatch.delenv(desktop_entry.SHUTDOWN_ON_STDIN_CLOSE_ENV, raising=False)
    assert desktop_entry._start_parent_shutdown_watch() is None


def test_desktop_backend_shuts_down_cleanly_when_the_shell_closes_stdin(tmp_path):
    # In-app restart (Workstream 11): el shell Tauri cierra stdin y espera a que el backend salga
    # por la ruta de uvicorn, que ejecuta el lifespan de cierre (runtime.shutdown()).
    repo_root = Path(__file__).resolve().parents[1]
    port = _free_port()
    log_dir = tmp_path / "logs"
    stderr_path = tmp_path / "backend-stderr.log"
    env = os.environ.copy()
    env.update(
        {
            "MOCK_DATA": "true",
            "GAMMA_API_PORT": str(port),
            "CACHE_DIR": str(tmp_path / "cache"),
            "PORTFOLIO_HISTORY_DIR": str(tmp_path / "data"),
            "SAMPLE_DATA_DIR": str((repo_root / "sample_data").resolve()),
            "GAMMA_LOG_DIR": str(log_dir),
            "GAMMA_BACKEND_FAILURE_REPORT": str(log_dir / "backend-failure.txt"),
            "GAMMA_SHUTDOWN_ON_STDIN_CLOSE": "1",
        }
    )
    with stderr_path.open("wb") as stderr_file:
        process = subprocess.Popen(
            [sys.executable, "-m", "src.api.desktop_entry"],
            cwd=str(repo_root),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=stderr_file,
        )
        try:
            deadline = time.time() + 30
            healthy = False
            while time.time() < deadline and not healthy:
                if process.poll() is not None:
                    raise AssertionError(f"desktop backend exited early with code {process.returncode}")
                try:
                    healthy = httpx.get(f"http://127.0.0.1:{port}/health", timeout=1.0).status_code == 200
                except Exception:  # pragma: no cover - retry loop
                    time.sleep(0.25)
            assert healthy, "desktop backend never became healthy"

            started = time.time()
            assert process.stdin is not None
            process.stdin.close()
            exit_code = process.wait(timeout=30)
            elapsed = time.time() - started
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)

    output = stderr_path.read_text(encoding="utf-8", errors="replace")
    assert exit_code == 0, output[-2000:]
    assert "closed the backend stdin" in output
    assert "Application shutdown complete" in output
    assert "Gamma desktop backend stopped" in output
    # Un apagado ordenado sin peticiones abiertas no debe acercarse al límite de 5 s de uvicorn.
    assert elapsed < 15, f"shutdown took {elapsed:.1f}s"
