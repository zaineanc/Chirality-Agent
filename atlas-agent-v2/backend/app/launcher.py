import os
import sys
import time
import socket
import subprocess
import webbrowser
import requests
from ..core.config import PROJECT_ROOT

FRONTEND = os.path.join(PROJECT_ROOT, "frontend")
# What a build is made from: when any of it is newer than the build's index.html, the build is out of date
BUILD_INPUTS = ("src", "public", "package.json", "package-lock.json")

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


def build_is_stale(frontend_path=None):
    """True when the frontend has no build yet, or its code changed after the last build."""
    frontend_path = frontend_path or FRONTEND
    index = os.path.join(frontend_path, "build", "index.html")
    if not os.path.isfile(index):
        return True
    built = os.path.getmtime(index)
    for name in BUILD_INPUTS:
        path = os.path.join(frontend_path, name)
        if os.path.isfile(path) and os.path.getmtime(path) > built:
            return True
        for folder, _, files in os.walk(path):
            if any(os.path.getmtime(os.path.join(folder, f)) > built for f in files):
                return True
    return False


def _has_node_modules(frontend):
    """Whether the frontend's packages are installed (npm install / npm ci made node_modules)."""
    return os.path.isdir(os.path.join(frontend, "node_modules"))


def start_app():
    """Menu 1: Atlas as one fast server. Builds the frontend when its code changed since the last build (about a
    minute), then starts the backend (no auto-reload), which serves the built pages and its own endpoints at one
    address, and opens it in the browser. Developer mode (live reload) is start_dev()."""
    if not _has_node_modules(FRONTEND):
        print("Frontend dependencies missing — run `npm install` in atlas-agent-v2/frontend first.")
        return
    if _port_in_use(BACKEND_HOST, BACKEND_PORT):
        print(f"Port {BACKEND_PORT} is already in use: is Atlas already running? "
              "Stop it (Ctrl+C in its window) and try again.")
        return
    if build_is_stale(FRONTEND):
        print("Building the app (about a minute; only after the code changed)...")
        if subprocess.run("npm run build", cwd=FRONTEND, shell=True).returncode != 0:
            print("The build failed (see the error above): Atlas was not started.")
            return
    processes = []
    try:
        processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.server:app",
                                           "--host", BACKEND_HOST, "--port", str(BACKEND_PORT)], cwd=PROJECT_ROOT))
        print("Starting Atlas...")
        started = time.monotonic()
        if not wait_for_backend(processes[0]):
            print(f"Atlas didn't start (see the error above) or didn't answer within {READY_TIMEOUT} s.")
            _stop(processes)
            return
        url = f"http://localhost:{BACKEND_PORT}"
        print(f"Atlas ready in {time.monotonic() - started:.0f} s: {url}")
        print("Press Ctrl+C to stop.")
        webbrowser.open(url)
        processes[0].wait()
    except KeyboardInterrupt:
        print("\nShutting down...")
        _stop(processes)
        print("Atlas stopped.")


def _stop(processes):
    for p in processes:
        if p.poll() is None:
            p.terminate()
    for p in processes:
        p.wait()


def startup_frontend_and_backend():
    """Developer mode (menu 2): the backend with auto-reload, then React's development server on port 3000 (live
    reload while editing the code; slower pages). Starts the backend first and waits until it answers, so the page
    never loads without it."""
    frontend_path = os.path.join(PROJECT_ROOT, "frontend")
    if not _has_node_modules(frontend_path):
        print("Frontend dependencies missing — run `npm install` in atlas-agent-v2/frontend first.")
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
            "backend.app.server:app",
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
