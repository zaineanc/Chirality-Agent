"""The pitch, beat by beat: what is said, what the caption reads, and what the screen shows.

One use case: a Montney completions engineer whose team just brought new wells on and wants to know how they compare.
The opening card sets that up without a word; the narration walks the map, the peer pages, and sharing both ways.
Edit the text here, then rerun voice.py (the narration sets each beat's length), record.py, layout.py and compose.py.

    py tools/video/script.py      prints each beat's length and the total (from the voice files once they exist)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config  # noqa: E402

LIMIT_S = 105.0       # 1:45
GAP_S = 0.35          # silence between two lines
CARD_PAD_S = 0.9      # a card stays this long after its line ends
WORDS_PER_S = 2.7     # the estimate before the voice exists

# kind: "card" (a full-screen title, no app) or "app" (a beat of the recorded take; `take` names its function in
# record.py). A card with no "say" is silent and holds for "hold" seconds.
BEATS = [
    {"key": "hook", "kind": "card", "say": "", "hold": 1.8,
     "title": "Three new Montney wells.", "line": "Are they any good?"},
    {"key": "map", "kind": "app", "take": "map",
     "say": "Atlas brings every public well, facility and pipeline from the Alberta, B.C. and Saskatchewan "
            "regulators onto one map.",
     "kicker": "Map", "caption": "Every regulator's wells, facilities and pipelines"},
    {"key": "layers", "kind": "app", "take": "layers",
     "say": "Layers colour wells by production, and add pipelines and mineral rights.",
     "kicker": "Layers", "caption": "Production, pipelines and mineral rights"},
    {"key": "filter", "kind": "app", "take": "filter",
     "say": "Filters narrow it in seconds. Here, the top twenty-five Montney wells, and the map flies straight "
            "to them.",
     "kicker": "Filters", "caption": "The top 25 Montney wells, in two clicks"},
    {"key": "table", "kind": "app", "take": "table",
     "say": "The table lines them up: rate, twelve-month output, drilling days, stages, frac water and proppant.",
     "kicker": "Table", "caption": "Rate, output, drilling and completions, side by side"},
    {"key": "well", "kind": "app", "take": "well",
     "say": "Open any well for its production history and the chemicals in its frac.",
     "kicker": "Well", "caption": "Production history and frac chemicals"},
    {"key": "bench", "kind": "app", "take": "bench",
     "say": "Benchmarks put your wells against every peer well in the same formation: drilling days, stages, "
            "twelve-month output. Peers stay anonymous.",
     "kicker": "Benchmarks", "caption": "Your Montney wells against every anonymous peer"},
    {"key": "snapshot", "kind": "app", "take": "snapshot",
     "say": "Snapshot shows who's rising, who's buying, and the strongest new wells this quarter, "
            "filtered in a click.",
     "kicker": "Snapshot", "caption": "Rising, buying, and the best new wells"},
    {"key": "compare", "kind": "app", "take": "compare",
     "say": "Compare yourself with your nearest peer, side by side, and share it with one link.",
     "kicker": "Compare", "caption": "You against your nearest peer, in one link"},
    {"key": "share", "kind": "app", "take": "share",
     "say": "Share your own completion data, privately if you choose. It's reviewed, then counted, "
            "anonymously, in everyone's benchmarks.",
     "kicker": "Share", "caption": "Private uploads, reviewed, counted anonymously"},
    {"key": "access", "kind": "app", "take": "access",
     "say": "And it works both ways. The Library holds every approved public file. Filter to Montney "
            "completions, open a peer's frac data, and jump to its well on the map.",
     "kicker": "Library", "caption": "Every approved public file, one click from its well"},
    {"key": "close", "kind": "card",
     "say": "Atlas. Public data, shared knowledge, better wells.",
     "title": "ATLAS", "line": "Public data, shared knowledge, better wells."},
]

# the corner notice on every app shot (names are made up; the uploads are sample files)
NOTICE = "Demo · company names changed · sample files"


def spoken(b):
    return bool(b.get("say"))


def voice_seconds():
    """({beat key: seconds of narration}, whether every spoken line has its voice file); silent beats count 0."""
    path = os.path.join(config.VOICE_DIR, "index.json")
    found = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            index = json.load(f)
        for key, item in index.items():
            if key in keys() and item.get("text") == beat(key)["say"]:
                found[key] = item["seconds"]
    out = {}
    complete = True
    for b in BEATS:
        if not spoken(b):
            out[b["key"]] = 0.0
        elif b["key"] in found:
            out[b["key"]] = found[b["key"]]
        else:
            out[b["key"]] = len(b["say"].split()) / WORDS_PER_S
            complete = False
    return out, complete


def keys():
    return [b["key"] for b in BEATS]


def beat(key):
    for b in BEATS:
        if b["key"] == key:
            return b
    raise KeyError(key)


def card_seconds(b, secs):
    """How long a card holds: a silent one its "hold", a spoken one its line plus the pad."""
    if not spoken(b):
        return b["hold"]
    return secs[b["key"]] + CARD_PAD_S


def planned():
    """[(key, kind, seconds)]: each beat's least length on screen (its line plus the pause after it)."""
    secs, _ = voice_seconds()
    rows = []
    for b in BEATS:
        length = secs[b["key"]] + GAP_S
        if b["kind"] == "card":
            length = card_seconds(b, secs)
        rows.append((b["key"], b["kind"], length))
    return rows


def main():
    secs, real = voice_seconds()
    source = "estimated from word counts (run voice.py for the real lengths)"
    if real:
        source = "from the voice files"
    total = 0.0
    for key, kind, length in planned():
        total += length
        print(f"{key:<10} {kind:<5} {secs[key]:5.1f} s said  {length:5.1f} s on screen")
    print(f"least total {total:.1f} s, {source}; limit {LIMIT_S:.0f} s (page actions add to it: compose.py "
          "prints the film's real length)")
    if total > LIMIT_S:
        raise SystemExit(f"over the limit by {total - LIMIT_S:.1f} s: shorten a line")


if __name__ == "__main__":
    main()
