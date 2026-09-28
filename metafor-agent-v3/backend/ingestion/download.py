from datetime import timezone
from email.utils import format_datetime
import requests

# Shared HTTP download for table sources. AER rejects the default python-requests User-Agent (HTTP 403),
# so every request identifies the tool.
USER_AGENT = "MetaforAgent/1.0 (Chirality Research; oil and gas research tool)"
ATTEMPTS = 2


def fetch(url, since=None, timeout=600):
    """The file's bytes, or None if the server says it hasn't changed since `since` (a datetime of the last
    download; servers without Last-Modified support just send the file). Raises after ATTEMPTS failures."""
    headers = {"User-Agent": USER_AGENT}
    if since is not None:
        headers["If-Modified-Since"] = format_datetime(since.astimezone(timezone.utc), usegmt=True)
    last_error = None
    for _ in range(ATTEMPTS):
        try:
            response = requests.get(url, headers=headers, timeout=timeout)
        except requests.RequestException as e:
            last_error = e
            continue
        if response.status_code == 304:
            return None
        if response.ok:
            return response.content
        last_error = f"HTTP {response.status_code}"
    raise RuntimeError(f"download failed: {last_error}")
