"""Where the video toolkit keeps things. Everything large lives outside the repo, in the video home folder
(ATLAS_VIDEO_HOME, default ~/atlas-video):

    data/       a copy of atlas-agent-v1/data (metafor.db, lake, cache, shared ...): the recording server's data,
                never the real database
    build/      the frontend built for recording
    ffmpeg.exe  (or ffmpeg on PATH, or FFMPEG=<path>)
    anon_map.json   the made-up company names, kept so every take uses the same ones

Work files (voice, sound effects, takes, renders) go in tools/video/out/ (git-ignored)."""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
APP_ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
HOME = os.environ.get("ATLAS_VIDEO_HOME") or os.path.join(os.path.expanduser("~"), "atlas-video")
DATA = os.path.join(HOME, "data")
BUILD = os.path.join(HOME, "build")
ANON_MAP = os.path.join(HOME, "anon_map.json")
OUT = os.path.join(HERE, "out")
VOICE_DIR = os.path.join(OUT, "voice")
TAKES = os.path.join(OUT, "takes")

PORT = 8002
BASE = f"http://127.0.0.1:{PORT}/"

# the browser window: 1600 x 900 CSS px at 1.5x device pixels (2400 x 1350 frames, sharp in close-ups);
# the film is 1920 x 1080 at 30 fps
CSS_W, CSS_H = 1600, 900
DSF = 1.5
FILM_W, FILM_H = 1920, 1080
FPS = 30

# the member account the film signs in as (the sign-in list's button text, as anonymised) and the real company name
ACCOUNT = "Northcote Energy"
KOKORO_PYTHON = "C:/Users/ZaineAncheta/kvenv/Scripts/python.exe"
KOKORO_MODELS = "C:/Users/ZaineAncheta/kvenv/models"
VOICE = "am_michael"


def ffmpeg():
    """The ffmpeg executable: FFMPEG, then the video home's copy, then PATH."""
    found = os.environ.get("FFMPEG")
    if found:
        return found
    for name in ("ffmpeg.exe", "ffmpeg"):
        path = os.path.join(HOME, name)
        if os.path.isfile(path):
            return path
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise SystemExit("ffmpeg not found: put it in the video home folder or set FFMPEG")
