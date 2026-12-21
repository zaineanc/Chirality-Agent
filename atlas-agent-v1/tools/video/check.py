"""Look for real company names in what the recording showed: record.py saves the page's text at the end of every
beat (timeline.json "texts"); this matches it against every company name in the data copy, by the same identifying
words anon.py replaces. Every hit is printed for a person to judge (an ordinary word can match a company's name).

    py tools/video/check.py
"""
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import anon  # noqa: E402
import config  # noqa: E402

NAMES_SQL = """select operator_name from operator_summary union select legal_name from business_associates
    union select operator_name from volumes union select licensee from well_transfers"""


def real_keys():
    """{identifying words (upper tuple): one real name}: every company in the data copy, plus the short forms."""
    conn = sqlite3.connect(f"file:{os.path.join(config.DATA, 'metafor.db')}?mode=ro", uri=True)
    keys = {}
    for (name,) in conn.execute(NAMES_SQL):
        if not name:
            continue
        key = anon.Anon.key_for(name, major=True)
        if key:
            keys.setdefault(key, name)
    conn.close()
    for short in anon.SHORT_NAMES:
        keys.setdefault(short, " ".join(short).title())
    return keys


def ordinary_words():
    """Words that are the app's own vocabulary (its code and docs), place words, and short codes: a one-word match on
    one of these is the word itself, not a company."""
    os.environ.setdefault("ATLAS_ROOT", config.APP_ROOT)
    return anon._common_words() | anon.PROTECT | anon.GENERIC


def hits(text, keys, ordinary):
    words = [anon._norm(w) for w in anon.TOKEN.findall(text)]
    found = set()
    for i in range(len(words)):
        for n in (4, 3, 2, 1):
            key = tuple(words[i:i + n])
            if n == 1 and (key[0] in ordinary or len(key[0]) < 4):
                continue
            if len(key) == n and key in keys:
                found.add((" ".join(key), keys[key]))
                break
    return found


def main():
    with open(os.path.join(config.TAKES, "main", "timeline.json"), encoding="utf-8") as f:
        texts = json.load(f).get("texts", [])
    if not texts:
        raise SystemExit("no page text in the take: record again with the current record.py")
    keys = real_keys()
    ordinary = ordinary_words()
    total = 0
    for beat, text in texts:
        found = hits(text, keys, ordinary)
        total += len(found)
        for words, name in sorted(found):
            print(f"{beat:<10} {words!r}  (real company: {name})")
    print(f"{total} possible real names in {len(texts)} page snapshots")


if __name__ == "__main__":
    main()
