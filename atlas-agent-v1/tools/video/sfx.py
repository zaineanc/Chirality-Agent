"""The sound: effects synthesized here (no samples, nothing to license) and the mix with the narration.

Effects, all short and quiet, so the voice stays in front:
    click   a soft mouse click: a short band-passed tick with a little body
    key     a lighter, higher tick for each typed key
    whoosh  an airy noise swell for a cut between a card and the app
    zoom    a softer, lower breath for a camera close-up
    chime   two bell tones for a finished upload

mix(events, seconds, path) places the voice lines and effects at their times and writes a 48 kHz stereo WAV.
"""
import os
import wave

import numpy as np
from scipy.signal import butter, resample_poly, sosfilt

RATE = 48000
rng = np.random.default_rng(5)
VOICE_RMS_DB = -18.0
SFX_LEVELS_DB = {"click": -27.0, "key": -36.0, "whoosh": -30.0, "zoom": -34.0, "chime": -24.0}


def db(x):
    return 10 ** (x / 20)


def _band(sig, lo, hi):
    return sosfilt(butter(2, [lo, hi], btype="band", fs=RATE, output="sos"), sig)


def _env(n, attack_s, decay):
    t = np.arange(n) / RATE
    env = np.exp(-t * decay)
    a = max(1, int(attack_s * RATE))
    env[:a] *= np.linspace(0, 1, a)
    return env


def _peak(sig):
    return sig / max(np.max(np.abs(sig)), 1e-9)


def click():
    n = int(0.05 * RATE)
    tick = _band(rng.standard_normal(n), 1800, 6500) * _env(n, 0.0005, 160)
    t = np.arange(n) / RATE
    body = np.sin(2 * np.pi * 180 * t) * _env(n, 0.001, 90) * 0.5
    return _peak(tick + body)


def key():
    n = int(0.03 * RATE)
    return _peak(_band(rng.standard_normal(n), 3000, 9000) * _env(n, 0.0004, 260))


def whoosh(seconds=0.9, lo=300, hi=2600):
    n = int(seconds * RATE)
    noise = rng.standard_normal(n)
    out = np.zeros(n)
    # a band that sweeps up, in short overlapping windows
    win = int(0.04 * RATE)
    for start in range(0, n - win, win // 2):
        frac = start / n
        f0 = lo + (hi - lo) * frac
        seg = _band(noise[start:start + win], f0, f0 * 2.2) * np.hanning(win)
        out[start:start + win] += seg
    shape = np.sin(np.pi * np.linspace(0, 1, n)) ** 2
    return _peak(out * shape)


def zoom():
    return whoosh(0.7, 150, 900)


def chime():
    n = int(1.4 * RATE)
    t = np.arange(n) / RATE
    out = np.zeros(n)
    for start, freq in ((0.0, 880.0), (0.11, 1318.5)):
        s = int(start * RATE)
        tt = t[: n - s]
        tone = (np.sin(2 * np.pi * freq * tt) + 0.3 * np.sin(2 * np.pi * freq * 2.01 * tt)) * _env(n - s, 0.004, 4.2)
        out[s:] += tone
    return _peak(out)


SOUNDS = {"click": click, "key": key, "whoosh": whoosh, "zoom": zoom, "chime": chime}


def read_voice(path):
    """A 16-bit WAV (Kokoro writes 24 kHz mono) as float samples at RATE."""
    with wave.open(path) as w:
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
        channels = w.getnchannels()
    sig = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768
    if channels > 1:
        sig = sig.reshape(-1, channels).mean(axis=1)
    if rate != RATE:
        sig = resample_poly(sig, RATE, rate)
    return sig


def mix(events, seconds, voice_dir, path):
    """events: [(seconds, kind)] where kind is an effect name or "voice:<beat key>". Returns the levels."""
    out = np.zeros((int(seconds * RATE) + RATE, 2))
    cache = {}
    for at, kind in events:
        if kind.startswith("voice:"):
            sig = read_voice(os.path.join(voice_dir, kind[6:] + ".wav"))
            loud = sig[np.abs(sig) > 0.01]
            sig = sig * db(VOICE_RMS_DB) / np.sqrt(np.mean(loud ** 2))
            pan = 0.5
        elif kind in SOUNDS:
            if kind not in cache:
                cache[kind] = SOUNDS[kind]()
            sig = cache[kind] * db(SFX_LEVELS_DB[kind]) * rng.uniform(0.85, 1.0)
            pan = 0.5 + rng.uniform(-0.08, 0.08)
        else:
            continue
        s = int(at * RATE)
        e = min(s + len(sig), len(out))
        if e <= s:
            continue
        out[s:e, 0] += sig[: e - s] * (1 - pan) * 2 ** 0.5
        out[s:e, 1] += sig[: e - s] * pan * 2 ** 0.5
    out = out[: int(seconds * RATE)]
    # fades at the ends, and a ceiling of -1 dBFS
    fade = int(0.25 * RATE)
    out[:fade] *= np.linspace(0, 1, fade)[:, None]
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    peak = np.max(np.abs(out))
    if peak > db(-1):
        out *= db(-1) / peak
    pcm = (np.clip(out, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    return {"peak_dbfs": round(float(20 * np.log10(max(np.max(np.abs(out)), 1e-9))), 1)}
