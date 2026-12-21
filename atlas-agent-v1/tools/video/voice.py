"""The narration: one WAV per spoken beat with Kokoro, plus out/voice/index.json with each line's length.
Run with the Kokoro environment's Python (it has kokoro_onnx and soundfile):

    C:/Users/ZaineAncheta/kvenv/Scripts/python.exe tools/video/voice.py [--voice am_michael] [--speed 1.1]
    C:/Users/ZaineAncheta/kvenv/Scripts/python.exe tools/video/voice.py --samples
        one line in each English voice, to out/voice_samples/<voice>.wav, to choose by ear

The voice defaults to config.VOICE; after changing it, record again (the lines' lengths set the take's pace).
"""
import json
import os
import sys

import soundfile as sf
from kokoro_onnx import Kokoro

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402
from script import BEATS, spoken  # noqa: E402

SAMPLE_LINE = ("Benchmarks put your wells against every peer well in the same formation: drilling days, stages, "
               "twelve-month output. Peers stay anonymous.")


def option(name, default):
    if name in sys.argv:
        return sys.argv[sys.argv.index(name) + 1]
    return default


def samples(kokoro, speed):
    out = os.path.join(config.OUT, "voice_samples")
    os.makedirs(out, exist_ok=True)
    english = [v for v in sorted(kokoro.get_voices()) if v[:2] in ("af", "am", "bf", "bm")]
    for v in english:
        audio, rate = kokoro.create(SAMPLE_LINE, voice=v, speed=speed, lang="en-us")
        sf.write(os.path.join(out, v + ".wav"), audio, rate)
        print(f"{v:<12} {len(audio) / rate:5.2f} s")
    print("samples in", out)


def main():
    voice = option("--voice", config.VOICE)
    speed = float(option("--speed", "1.1"))
    kokoro = Kokoro(f"{config.KOKORO_MODELS}/kokoro-v1.0.onnx", f"{config.KOKORO_MODELS}/voices-v1.0.bin")
    if "--samples" in sys.argv:
        samples(kokoro, speed)
        return
    os.makedirs(config.VOICE_DIR, exist_ok=True)
    for name in os.listdir(config.VOICE_DIR):
        os.remove(os.path.join(config.VOICE_DIR, name))
    index = {}
    for b in BEATS:
        if not spoken(b):
            continue
        audio, rate = kokoro.create(b["say"], voice=voice, speed=speed, lang="en-us")
        sf.write(os.path.join(config.VOICE_DIR, b["key"] + ".wav"), audio, rate)
        index[b["key"]] = {"text": b["say"], "seconds": round(len(audio) / rate, 2), "rate": rate, "voice": voice}
        print(f"{b['key']:<10} {index[b['key']]['seconds']:5.2f} s")
    with open(os.path.join(config.VOICE_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1)
    print(voice, "said:", round(sum(v["seconds"] for v in index.values()), 1), "s")


if __name__ == "__main__":
    main()
