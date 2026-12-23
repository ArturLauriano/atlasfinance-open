from __future__ import annotations

import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path


def wait_port(host: str, port: int, timeout_s: float = 25.0) -> bool:
    start = time.time()
    while time.time() - start < timeout_s:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.8)
            try:
                sock.connect((host, port))
                return True
            except OSError:
                time.sleep(0.25)
    return False


def main() -> int:
    root = Path(__file__).resolve().parent
    api_dir = root / "apps" / "market-api"
    if not api_dir.exists():
        print(f"Diretório não encontrado: {api_dir}")
        return 1

    cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010"]
    proc = subprocess.Popen(cmd, cwd=api_dir)

    try:
        if wait_port("127.0.0.1", 8010, timeout_s=30):
            webbrowser.open("http://127.0.0.1:8010")
            print("API e shell disponíveis em http://127.0.0.1:8010")
        else:
            print("API não ficou pronta no tempo esperado.")
            return 1

        def _graceful_exit(*_args):
            proc.terminate()

        signal.signal(signal.SIGINT, _graceful_exit)
        signal.signal(signal.SIGTERM, _graceful_exit)
        proc.wait()
        return proc.returncode or 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())

