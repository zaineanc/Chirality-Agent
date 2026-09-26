import os
import sys
import subprocess
from .config import PROJECT_ROOT


def startup_frontend_and_backend():
    frontend_path = os.path.join(PROJECT_ROOT, "frontend")
    if not os.path.isdir(os.path.join(frontend_path, "node_modules")):
        print("Frontend dependencies missing — run `npm install` in metafor-agent-v3/frontend first.")
        return

    processes = []
    try:
        backend_cmd = [
            sys.executable, "-m", "uvicorn",
            "backend.server:app",
            "--host", "127.0.0.1",
            "--port", "8000",
            "--reload",
            "--reload-dir", "backend",
        ]
        processes.append(subprocess.Popen(backend_cmd, cwd=PROJECT_ROOT))

        # Output isn't piped: an unread pipe fills up and freezes the dev server
        processes.append(subprocess.Popen("npm start", cwd=frontend_path, shell=True))

        print("Backend:  http://localhost:8000")
        print("Frontend: http://localhost:3000")
        print("Press Ctrl+C to stop.")

        for p in processes:
            p.wait()

    except KeyboardInterrupt:
        print("\nShutting down...")
        for p in processes:
            p.terminate()
        for p in processes:
            p.wait()
        print("All processes stopped.")
