import os
import sys
import time
import socket
import subprocess
import requests
from ..config import PROJECT_ROOT

BACKEND_HOST, BACKEND_PORT = "127.0.0.1", 8000
# A cheap endpoint (no database or network): answers as soon as the server has started
READY_URL = f"http://{BACKEND_HOST}:{BACKEND_PORT}/jobs/current"
READY_TIMEOUT = 60  # seconds


def _port_in_use(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex((host, port)) == 0


def wait_for_backend(process, url=READY_URL, timeout=READY_TIMEOUT, interval=0.5):
    """True once the backend answers at `url`; False if its process exits first or `timeout` seconds pass."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return False
        try:
            if requests.get(url, timeout=2).ok:
                return True
        except requests.RequestException:
            pass  # not listening yet
        time.sleep(interval)
    return False


def _stop(processes):
    for p in processes:
        if p.poll() is None:
            p.terminate()
    for p in processes:
        p.wait()


def startup_frontend_and_backend():
    """Start the backend, wait until it answers, then start the frontend, so the page never loads without it."""
    frontend_path = os.path.join(PROJECT_ROOT, "frontend")
    if not os.path.isdir(os.path.join(frontend_path, "node_modules")):
        print("Frontend dependencies missing — run `npm install` in metafor-agent-v3/frontend first.")
        return
    # Otherwise an already-running backend would answer the readiness check instead of the new one
    if _port_in_use(BACKEND_HOST, BACKEND_PORT):
        print(f"Port {BACKEND_PORT} is already in use: is the control panel already running? "
              "Stop it (Ctrl+C in its window) and try again.")
        return

    processes = []
    try:
        backend_cmd = [
            sys.executable, "-m", "uvicorn",
            "backend.web.server:app",
            "--host", BACKEND_HOST,
            "--port", str(BACKEND_PORT),
            "--reload",
            "--reload-dir", "backend",
        ]
        processes.append(subprocess.Popen(backend_cmd, cwd=PROJECT_ROOT))

        print("Starting the backend...")
        started = time.monotonic()
        if not wait_for_backend(processes[0]):
            print(f"The backend didn't start (see the error above) or didn't answer within {READY_TIMEOUT} s; "
                  "the frontend was not started.")
            _stop(processes)
            return
        print(f"Backend ready in {time.monotonic() - started:.0f} s: http://localhost:{BACKEND_PORT}")

        # Output isn't piped: an unread pipe fills up and freezes the dev server
        print("Starting the frontend...")
        processes.append(subprocess.Popen("npm start", cwd=frontend_path, shell=True))
        print("Frontend: http://localhost:3000 (opens in the browser when it has compiled)")
        print("Press Ctrl+C to stop.")

        for p in processes:
            p.wait()

    except KeyboardInterrupt:
        print("\nShutting down...")
        _stop(processes)
        print("All processes stopped.")
