"""Put the film together: the hook card, the recorded take with its close-ups, captions and corner notice, the end
card; the narration and effects; one H.264 + AAC MP4.

    py tools/video/compose.py [OUT.mp4] [--sheet]     (default OUT: ~/Videos/atlas-pitch.mp4)

--sheet writes only a contact sheet (a frame every 2 s) beside OUT, to check the layout before a full render.
Timing: a card holds its line plus a pause; the take plays in real time with its loading waits cut; cards and the
take cross-fade. Each app beat's caption shows from just after its line starts until just before the next beat.
"""
import bisect
import json
import math
import os
import subprocess
import sys
from multiprocessing import Pool

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402
import script  # noqa: E402
import sfx  # noqa: E402

FPS = config.FPS
FW, FH = config.FILM_W, config.FILM_H
SRC_W, SRC_H = int(config.CSS_W * config.DSF), int(config.CSS_H * config.DSF)
TAKE = os.path.join(config.TAKES, "main")
LAYOUT = os.path.join(config.OUT, "layout")
XF_S = 0.7            # card <-> take cross-fade
LEAD_S = 0.3          # a card's line starts this long after the card
END_PAD_S = 0.6       # the end card holds this long after its line
ZOOM_S = 0.8          # a camera move
CAP_FADE_S = 0.3
MIN_CROP_CSS_W = 900  # the closest close-up (1.8x)


def ease(t):
    t = min(1.0, max(0.0, t))
    if t < 0.5:
        return 4 * t * t * t
    return 1 - (-2 * t + 2) ** 3 / 2


def crop_for(rect):
    """A CSS rect -> a 16:9 crop (source px) holding it, no closer than MIN_CROP_CSS_W, inside the frame."""
    if rect is None:
        return (0.0, 0.0, float(SRC_W), float(SRC_H))
    x, y, w, h = rect
    cx, cy = x + w / 2, y + h / 2
    w = min(max(w, h * 16 / 9, MIN_CROP_CSS_W), config.CSS_W)
    h = w * 9 / 16
    x0 = min(max(cx - w / 2, 0), config.CSS_W - w)
    y0 = min(max(cy - h / 2, 0), config.CSS_H - h)
    return (x0 * config.DSF, y0 * config.DSF, w * config.DSF, h * config.DSF)


class Take:
    """The recording, on the film's clock: one tick per output frame, loading waits skipped."""

    def __init__(self):
        with open(os.path.join(TAKE, "timeline.json"), encoding="utf-8") as f:
            t = json.load(f)
        self.frames = [(w, os.path.join(TAKE, p)) for w, p in t["frames"]]
        self.times = [w for w, _ in self.frames]
        cuts = sorted(t["cuts"])
        self.ticks = []
        w = t["start"]
        while w < t["end"]:
            jump = None
            for a, b in cuts:
                if a <= w < b:
                    jump = b
            if jump is not None:
                w = jump
                continue
            self.ticks.append(w)
            w += 1.0 / FPS
        self.seconds = len(self.ticks) / FPS
        self.events = [(self.film_time(w), kind, data) for w, kind, data in t["events"]]

    def film_time(self, w):
        return bisect.bisect_left(self.ticks, w) / FPS

    def frame_at(self, i):
        k = max(0, bisect.bisect_right(self.times, self.ticks[i]) - 1)
        return self.frames[k][1]

    def crop_at(self, ft):
        crop = crop_for(None)
        for at, kind, data in self.events:
            if kind != "zoom" or at > ft:
                continue
            target = crop_for(data)
            mix = ease((ft - at) / ZOOM_S)
            crop = tuple(crop[j] + (target[j] - crop[j]) * mix for j in range(4))
        return crop

    def caption_at(self, ft):
        """(beat key, alpha) of the caption showing at film time ft, or (None, 0)."""
        beats = [(at, data) for at, kind, data in self.events if kind == "beat"]
        for k, (at, key) in enumerate(beats):
            ends = self.seconds - 0.6
            if k + 1 < len(beats):
                ends = beats[k + 1][0] - 0.35
            shows = at + 0.25
            if shows <= ft < ends:
                alpha = min(ease((ft - shows) / CAP_FADE_S), ease((ends - ft) / CAP_FADE_S))
                return key, alpha
        return None, 0.0


# ---------------------------------------------------------------- the plan: every output frame's spec and every sound
def plan():
    secs, real = script.voice_seconds()
    if not real:
        raise SystemExit("run voice.py first: the voice files don't match script.py")
    take = Take()
    first = script.BEATS[0]
    hook = first["key"]
    close = script.BEATS[-1]["key"]
    hook_s = script.card_seconds(first, secs)
    if script.spoken(first):
        hook_s = LEAD_S + secs[hook] + script.CARD_PAD_S
    close_s = XF_S + secs[close] + END_PAD_S
    t_take = hook_s - XF_S
    t_close = t_take + take.seconds - XF_S
    total = t_close + close_s
    n = int(total * FPS)
    specs = []
    for f in range(n):
        t = f / FPS
        parts = []
        if t < hook_s:
            parts.append((("card", hook, t, hook_s), 1.0))
        if t_take <= t < t_take + take.seconds:
            i = min(int((t - t_take) * FPS), len(take.ticks) - 1)
            ft = i / FPS
            key, alpha = take.caption_at(ft)
            crop = take.crop_at(ft)
            # the caption steps aside during a close-up (it would cover what the camera moved in on)
            zoomed = (SRC_W - crop[2]) / (SRC_W - MIN_CROP_CSS_W * config.DSF)
            alpha = alpha * max(0.0, 1 - zoomed * 4)
            parts.append((("app", take.frame_at(i), take.crop_at(ft), key, alpha), 1.0))
        if t >= t_close:
            parts.append((("card", close, t - t_close, close_s), 1.0))
        spec = parts[0][0]
        if len(parts) > 1:
            # the cross-fade: the later segment comes in over XF_S
            start = t_take
            if t >= t_close:
                start = t_close
            spec = ("blend", parts[0][0], parts[1][0], ease((t - start) / XF_S))
        specs.append(spec)
    events = [(t_take - 0.15, "whoosh"), (t_close - 0.15, "whoosh"), (t_close + XF_S, "voice:" + close)]
    if script.spoken(first):
        events.append((LEAD_S, "voice:" + hook))
    for at, kind, data in take.events:
        if kind == "beat":
            events.append((t_take + at, "voice:" + data))
        elif kind in ("click", "key", "chime", "zoom"):
            if kind == "zoom" and data is None:
                continue
            events.append((t_take + at, kind))
    events.sort()
    return specs, events, total, {"hook": round(hook_s, 2), "take": round(take.seconds, 2),
                                  "close": round(close_s, 2), "total": round(total, 2)}


# ---------------------------------------------------------------- drawing (in worker processes)
G = {}


def _init():
    G["cards"] = {}
    G["caps"] = {}
    notice = Image.open(os.path.join(LAYOUT, "notice.png")).convert("RGBA")
    box = notice.getbbox()
    G["notice"] = (notice.crop(box), box[:2])


def _caption(key):
    if key not in G["caps"]:
        img = Image.open(os.path.join(LAYOUT, f"caption_{key}.png")).convert("RGBA")
        box = img.getbbox()
        G["caps"][key] = (img.crop(box), box[:2])
    return G["caps"][key]


def _faded(img, alpha):
    if alpha >= 1:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
    return out


def draw_card(spec):
    _, key, t, length = spec
    if key not in G["cards"]:
        G["cards"][key] = Image.open(os.path.join(LAYOUT, f"card_{key}.png")).convert("RGB")
    card = G["cards"][key]
    # a slow push in, and a fade from black at the film's start / to black at its end
    scale = 1.0 + 0.035 * min(1.0, t / max(length, 0.1))
    w, h = FW / scale, FH / scale
    x0, y0 = (FW - w) / 2, (FH - h) / 2
    img = card.resize((FW, FH), Image.BICUBIC, box=(x0, y0, x0 + w, y0 + h))
    black = 1.0
    if key == script.BEATS[0]["key"]:
        black = ease(t / 0.6)
    if key == script.BEATS[-1]["key"]:
        black = min(black, ease((length - t) / 0.8))
    if black < 1:
        img = Image.blend(Image.new("RGB", (FW, FH)), img, black)
    return img


def draw_app(spec):
    _, path, crop, key, alpha = spec
    x, y, w, h = crop
    src = Image.open(path).convert("RGB")
    if src.size != (SRC_W, SRC_H):
        src = src.resize((SRC_W, SRC_H))
    img = src.resize((FW, FH), Image.LANCZOS, box=(x, y, x + w, y + h), reducing_gap=2.0).convert("RGBA")
    note, at = G["notice"]
    img.alpha_composite(note, at)
    if key and alpha > 0:
        cap, (cx, cy) = _caption(key)
        img.alpha_composite(_faded(cap, alpha), (cx, cy + int(round(10 * (1 - alpha)))))
    return img.convert("RGB")


def draw(spec):
    if spec[0] == "blend":
        return Image.blend(draw(spec[1]), draw(spec[2]), spec[3])
    if spec[0] == "card":
        return draw_card(spec)
    return draw_app(spec)


def work(spec):
    return draw(spec).tobytes()


# ---------------------------------------------------------------- output
def sheet(specs, path):
    _init()
    thumbs = [draw(specs[f]).resize((480, 270)) for f in range(0, len(specs), FPS * 2)]
    cols = 5
    out = Image.new("RGB", (480 * cols, 270 * math.ceil(len(thumbs) / cols)))
    for i, th in enumerate(thumbs):
        out.paste(th, ((i % cols) * 480, (i // cols) * 270))
    out.save(path, quality=85)
    print("sheet:", path)


def main():
    out_path = os.path.join(os.path.expanduser("~"), "Videos", "atlas-pitch.mp4")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        out_path = os.path.abspath(args[0])
    specs, events, total, lengths = plan()
    print("lengths (s):", lengths)
    if total > script.LIMIT_S:
        print(f"WARNING: {total:.1f} s is over the {script.LIMIT_S:.0f} s limit")
    if "--sheet" in sys.argv:
        sheet(specs, out_path.replace(".mp4", "_sheet.jpg"))
        return
    os.makedirs(config.OUT, exist_ok=True)
    wav = os.path.join(config.OUT, "mix.wav")
    print("audio:", sfx.mix(events, total, config.VOICE_DIR, wav))
    video = os.path.join(config.OUT, "video.mp4")
    ffmpeg = config.ffmpeg()
    enc = subprocess.Popen([ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                            f"{FW}x{FH}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                            "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
                            "-color_trc", "bt709", video], stdin=subprocess.PIPE)
    with Pool(6, initializer=_init) as pool:
        for k, raw in enumerate(pool.imap(work, specs, chunksize=4)):
            enc.stdin.write(raw)
            if k % (FPS * 10) == 0:
                print(f"frame {k}/{len(specs)}", flush=True)
    enc.stdin.close()
    enc.wait()
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", video, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_path], check=True)
    with open(os.path.join(config.OUT, "film.json"), "w", encoding="utf-8") as f:
        json.dump({"lengths": lengths, "events": events}, f, indent=1)
    print("wrote", out_path)


if __name__ == "__main__":
    main()
