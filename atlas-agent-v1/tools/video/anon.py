"""Company-name anonymiser for the video recording server (serve.py): every company's identifying words (the words before its first
generic word: "VERMILION" of "VERMILION ENERGY INC.", "CANADIAN NATURAL" of "Canadian Natural Resources Limited") become
a made-up word, consistently, anywhere in a JSON answer (well and facility names too: their first word is the operator's
short name, mapped to the same made-up word as that operator). Requests carry the made-up names back to the real ones."""
import hashlib
import re
import sqlite3
from collections import Counter, defaultdict

FEATURED = {("VERMILION",): "Northcote", ("REVIEW", "COMMITTEE"): "Halberd Resources"}
# short forms of a company's name made only of ordinary words (which identity() skips): the same made-up word as the
# full name ("Canadian Natural (sample)" in a shared file's "Shared by")
SHORT_NAMES = {("CANADIAN", "NATURAL"): ("CANADIAN", "NATURAL", "RESOURCES")}
OVERRIDES = {"Review Committee": "Halberd Resources", "Operator reviewer": "Halberd reviewer",
             "Vermilion (test)": "Northcote Energy"}

GENERIC = set("""ENERGY RESOURCES RESOURCE OIL OILS GAS PETROLEUM PETROLEUMS INC INC. LTD LTD. LIMITED CORP CORP. CORPORATION
CANADA CANADIAN ULC LP L.P. PARTNERSHIP EXPLORATION EXPLORATIONS PRODUCTION PRODUCTIONS OPERATING OPERATIONS COMPANY CO CO.
INCORPORATED HOLDINGS GROUP SERVICES SOLUTIONS CHEMICALS CHEMICAL MINING TECHNICAL TECHNOLOGIES PARTNERS VENTURES
INTERNATIONAL TRUST FUND (SASK) SASK ALBERTA B.C. BC ULC. AND & OF THE MIDSTREAM PIPELINE PIPELINES""".split())

# words that may never be replaced on their own (UI text, places, formations, products); a company whose identifying
# words are only these is matched by its full name only
PROTECT = set("""ATLAS CHIRALITY MONTNEY ALBERTA BRITISH COLUMBIA SASKATCHEWAN CANADA CANADIAN WESTERN NORTH NORTHERN SOUTH
SOUTHERN EAST EASTERN WEST CENTRAL GREAT BIG NEW FIRST TOTAL SHELL IMPERIAL GEAR JOURNEY SURGE PURE SUMMIT ADVANTAGE
WATER SAND SILICA GUAR BLACK RED WHITE BLUE GREEN GOLD SILVER STAR SUN PRAIRIE RIVER LAKE CREEK MOUNTAIN VALLEY OPERATOR
OPERATORS PEER PEERS REVIEW REVIEWER MEMBER ADMIN SAMPLE MOCK DEMO UNKNOWN OTHER OTHERS VARIOUS NONE N/A PUBLIC PRIVATE
JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER WELL WELLS FACILITY FACILITIES
COMPLETION COMPLETIONS DRILLING PRODUCTION MONTHLY STAGES STAGE LOG LOGS FILE FILES CHECK PASSED FAILED PARTIAL APPROVED
PENDING REJECTED ACTIVE INACTIVE ABANDONED SUSPENDED DORMANT FLOWING PUMPING HORIZONTAL VERTICAL PETRINEX AER BCER BCOGC
ECCC GHGRP CROWN PROVINCE PROVINCIAL FEDERAL NATIONAL NATURAL UNITED STANDARD GENERAL CONTINENTAL PACIFIC ATLANTIC
ARCTIC POLAR NORTHWEST NORTHEAST SOUTHWEST SOUTHEAST MID MIDWEST PEACE BOUNDARY HERITAGE GAS OIL BATTERY PLANT
SATELLITE COMPRESSOR STATION TERMINAL INJECTION DISPOSAL SITE ROYAL ENERGY 3RD PARTY CO-OP COUNTY TOWN CITY VILLAGE
HZ ET AL DIR TEST MAIN UNIT POOL FIELD AREA ZONE""".split())
BASE_PROTECT = set(PROTECT)


def _common_words():
    """Words the app's own code and docs write in lower case (ordinary words: development, regulator, supply...)."""
    import os
    root = os.environ.get("ATLAS_ROOT", "")
    found = set()
    for base in ("backend", "frontend/src", "README.md", "tests"):
        top = os.path.join(root, base)
        paths = [top]
        if os.path.isdir(top):
            paths = [os.path.join(d, f) for d, _, fs in os.walk(top) for f in fs
                     if f.endswith((".py", ".js", ".md", ".yaml"))]
        for path in paths:
            try:
                text = open(path, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            found.update(re.findall(r"\b[a-z][a-z\-']{2,}\b", text))
    return {w.upper() for w in found}


COMMON = set()
# companies named with an ordinary word: never replaced alone, only with the word after it
COMPANY_WORDS = {"SHELL", "IMPERIAL", "TOTAL", "ADVANTAGE", "SURGE", "JOURNEY", "GEAR", "PURE", "SUMMIT", "PROGRESS",
                 "HARVEST", "STRATEGIC", "PRAIRIE", "CRESCENT"}   # the words above (places from the data are added to PROTECT at build)

A = ["Ash", "Brack", "Cinder", "Dun", "Ever", "Fell", "Glen", "Hel", "Iron", "Kest", "Lark", "Marl", "Nor",
     "Oak", "Pell", "Quill", "Raven", "Stone", "Thorn", "Umber", "Vale", "Wren", "Yew", "Bram", "Cal", "Dray", "Elm",
     "Bel", "Cor", "Dal", "Fen", "Gar", "Har", "Kel", "Lin", "Mor", "Pen", "Ros", "Sel", "Tar", "Wil"]
B = ["cote", "berd", "grove", "mere", "ridge", "ford", "stead", "holm", "wick", "more", "brook", "field", "gate", "shaw",
     "ton", "way", "bury", "dale", "hurst", "leigh", "ley", "marsh", "port", "thorpe"]
M = ["", "an", "ar", "el", "en", "il", "in", "o", "or", "um", "er", "is", "al", "on", "ul", "ad", "ev", "ir", "os", "ab", "ith", "aw", "ey", "ott"]
WORDS = [a + b for a in A for b in B] + [a + m + b for m in M[1:] for a in A for b in B]

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9&'\-\.]*")


def _norm(word):
    return word.upper().rstrip(".,;:")


def _style(fake, original):
    """The made-up word in the string's case: UPPER when the whole string is in capitals, else as written."""
    letters = [c for c in original if c.isalpha()]
    if letters and all(c.isupper() for c in letters) and len(letters) > 1:
        return fake.upper()
    return fake


def identity(name):
    """The identifying words of a company name (a tuple of upper words), or None for numbered companies and junk."""
    words = [_norm(w) for w in TOKEN.findall(str(name))]
    words = [w for w in words if w]
    if not words or sum(c.isalpha() for c in "".join(words)) < 3:
        return None
    if words[0][0].isdigit():
        return None
    for key in FEATURED:
        if tuple(words[:len(key)]) == key:
            return key
    key = []
    for w in words:
        if w in GENERIC and key:
            break
        if w in GENERIC:
            continue
        key.append(w)
    if not key:
        return None
    if len(key) > 1 and all(k in COMMON or k in PROTECT for k in key):
        return None
    if len(key) == 1 and key[0] in COMPANY_WORDS:
        # a company named with an ordinary word (Shell, Imperial): matched with the word after it (Shell Canada)
        rest = words[words.index(key[0]) + 1:]
        if not rest:
            return None
        return (key[0], rest[0])
    if len(key) == 1 and (key[0] in PROTECT or len(key[0]) < 3):
        return None
    return tuple(key[:4])


class Anon:
    def __init__(self):
        self.fake = {}        # identity tuple -> made-up word(s)
        self.first = defaultdict(list)   # first word -> identity tuples starting with it (longest first)
        self.upper_only = set()          # abbreviations from well names: matched only when written in capitals
        self.reverse = {}     # rewritten string -> original (requests carry them back)
        self.replaced = Counter()        # (original word(s), made-up) seen, for the check
        self.used = set()
        self.alias = {}       # a well-name abbreviation -> its operator's identity (same made-up word)
        self.store = None
        self.places = set()
        self.rigs = set()     # drilling contractors' words (PRECISION of "PRECISION 709")

    def load(self, path):
        import json, os
        self.store = path
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for k, v in json.load(f):
                    self.fake[tuple(k)] = v
                    self.used.add(v)

    def save(self):
        import json
        if self.store:
            with open(self.store, "w", encoding="utf-8") as f:
                json.dump([[list(k), v] for k, v in self.fake.items()], f)

    def word(self, key):
        key = self.alias.get(key, key)
        if key not in self.fake:
            self._assign(key)
            self.dirty = True
        return self.fake[key]

    def _assign(self, key):
        if key in self.fake:
            return self.fake[key]
        if key in FEATURED:
            word = FEATURED[key]
        else:
            h = int(hashlib.sha1(" ".join(key).encode()).hexdigest(), 16)
            i = h % len(WORDS)
            tries = 0
            while WORDS[i] in self.used or WORDS[i].upper() in ("NORTHCOTE", "HALBERD"):
                i = (i + 1) % len(WORDS)
                tries += 1
                if tries > len(WORDS):
                    raise RuntimeError('out of made-up names')
            word = WORDS[i]
        self.used.add(word)
        self.fake[key] = word
        return word

    def add(self, name, upper_only=False, major=False):
        key = self.key_for(name, major)
        if key is None:
            return None
        if key not in self.first[key[0]]:
            self.first[key[0]].append(key)
            self.first[key[0]].sort(key=len, reverse=True)
        if upper_only and len(key) == 1:
            self.upper_only.add(key)
        return key

    @staticmethod
    def key_for(name, major=False):
        key = identity(name)
        if key is None and major:
            # a producing operator is always anonymised: by its full name when its words are ordinary ones
            words = [_norm(x) for x in TOKEN.findall(str(name))]
            words = [x for x in words if x and x not in ("INC", "LTD", "LIMITED", "CORP", "ULC", "CORPORATION")]
            if len(words) >= 2 and not words[0][0].isdigit():
                key = tuple(words[:4])
        return key

    def build(self, db_path, data):
        """Names from the database copy and the map's operators; well / facility first words linked to operators."""
        for key in FEATURED:
            self._assign(key)
            self.first[key[0]].append(key)
        COMMON.update(_common_words())
        # places, fields, pools and formations are never company words
        w = data["wells"]
        for col in ("field", "formation", "pool_name"):
            for v in set(w[col].dropna().astype(str)):
                PROTECT.update(_norm(x) for x in TOKEN.findall(v))
        for v in set(data["formations"]["formation"].dropna().astype(str)):
            PROTECT.update(_norm(x) for x in TOKEN.findall(v))
        # place words inside well and facility names (after the operator's short name): MICA, GLACIER, DAWSON
        firsts, places = Counter(), set()
        for col, frame in (("well_name", w), ("facility_name", data["facilities"])):
            for v in frame[col].dropna().astype(str):
                toks = [_norm(x) for x in TOKEN.findall(v)]
                if toks:
                    firsts[toks[0]] += 1
                    places.update(t for t in toks[1:] if t.isalpha())
        PROTECT.update(t for t in places if firsts[t] < 5)
        self.places = {t for t in places if firsts[t] < 50}
        c = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        q = """select operator_name from operator_summary union select operator_name from volumes
            union select operator_name from facility_operator_history union select licensee_name from ab_well_locations
            union select operator from bcer_frac_disclosures union select licensee from aer_frac_disclosures
            union select operator_name from bc_pipelines union select operator_name from ab_pipelines
            union select supplier from frac_chemicals union select licensee from well_transfers
            union select buyer from land_sale_parcels union select operator_name from bc_dormant_wells
            union select operator_name from incident_events union select legal_name from business_associates
            union select licensee_name from incidents union select company_legal_name from ghgrp_emissions
            union select company_trade_name from ghgrp_emissions union select recipient_operating_name from federal_grants"""
        names = [r[0] for r in c.execute(q) if r[0]]
        c.close()
        ops = {}
        for code, value in data["operators"].items():
            nm = value[0]
            if nm:
                names.append(nm)
                ops[code] = nm
        for nm in sorted(set(names)):
            self.add(nm)
        c = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        rigs = Counter()
        for (r,) in c.execute("select rig from bc_well_metrics where rig is not null"):
            parts = str(r).split()
            if not parts:
                continue
            first = _norm(parts[0])
            if first.replace("-", "").replace("&", "").isalpha() and len(first) > 1:
                rigs[first] += 1
        self.rigs = {r for r, n in rigs.items() if n >= 3 and r not in ("RIG", "UNKNOWN", "SERVICE")}
        for (nm,) in c.execute("select distinct operator_name from operator_summary"):
            if nm:
                self.add(nm, major=True)
        c.close()
        for nm in ops.values():
            self.add(nm, major=True)
        # a well or facility name's first word is its operator's short name: same made-up word as the operator
        votes = defaultdict(Counter)
        w = data["wells"]
        for nm, op in zip(w["well_name"], w["operator"]):
            if isinstance(nm, str) and nm.strip() and op in ops:
                votes[_norm(nm.split()[0])][op] += 1
        f = data["facilities"]
        for nm, op in zip(f["facility_name"], f["operator_ba"]):
            if isinstance(nm, str) and nm.strip() and op in ops:
                votes[_norm(nm.split()[0])][op] += 1
        for word, counter in votes.items():
            if sum(counter.values()) < 2 or (word in PROTECT and word not in COMPANY_WORDS) or word in GENERIC or len(word) < 2 or word[0].isdigit():
                continue
            if not any(ch.isalpha() for ch in word) or word in self.places:
                continue
            key = (word,)
            if key in FEATURED:
                continue
            op_key = self.key_for(ops[counter.most_common(1)[0][0]], major=True)
            if op_key is not None and op_key != key:
                self.alias[key] = op_key
            if key in self.first[word]:
                continue
            self.first[word].append(key)
            self.first[word].sort(key=len, reverse=True)
            self.upper_only.add(key)

        for short, full in SHORT_NAMES.items():
            self.alias[short] = full
            if short not in self.first[short[0]]:
                self.first[short[0]].append(short)
                self.first[short[0]].sort(key=len, reverse=True)

    # ------------------------------------------------------------------ rewriting
    def text(self, s):
        if s in OVERRIDES:
            out = OVERRIDES[s]
            self.reverse[out] = s
            return out
        if len(s) < 2 or not any(c.isalpha() for c in s):
            return s
        toks = list(TOKEN.finditer(s))
        if not toks:
            return s
        ups = [_norm(t.group()) for t in toks]
        out = []
        last = 0
        i = 0
        changed = False
        while i < len(toks):
            t = toks[i]
            cands = self.first.get(ups[i])
            hit = None
            if cands and (t.group()[0].isupper() or t.group()[0].isdigit()):
                for key in cands:
                    n = len(key)
                    if tuple(ups[i:i + n]) == key:
                        # a well-name abbreviation: only as the first word of a well or facility name
                        if key in self.upper_only and (t.group() != t.group().upper() or i != 0 or len(toks) < 3):
                            continue
                        if n == 1 and key[0] in self.places and i != 0 and key not in FEATURED:
                            continue
                        if n == 1 and key[0] in COMMON and key not in FEATURED and key not in self.upper_only:
                            nxt = ""
                            if i + 1 < len(ups):
                                nxt = ups[i + 1]
                            well_name = s == s.upper() and i == 0 and len(toks) >= 3
                            if nxt not in GENERIC and not well_name:
                                continue
                        hit = key
                        break
            if hit is None and ups[i] in self.rigs:
                # a rig: the contractor's word before the rig number (PRECISION 709, ENSIGN DRILLING 123)
                j = i + 1
                while j < len(ups) and ups[j] in ("DRILLING", "RIG", "ENERGY", "SERVICES", "RIGS", "#"):
                    j += 1
                if j < len(ups) and (ups[j][0].isdigit() or ups[j].startswith("#")):
                    hit = ("RIG", ups[i])
                    n = 1
                    start, end = t.start(), t.end()
                    fake = _style(self.word(hit), s)
                    self.replaced[(s[start:end], fake)] += 1
                    out.append(s[last:start])
                    out.append(fake)
                    last = end
                    changed = True
                    i += 1
                    continue
            if hit is None:
                i += 1
                continue
            n = len(hit)
            start = t.start()
            end = toks[i + n - 1].end()
            original = s[start:end]
            # keep a trailing '.' that belonged to the sentence / designator, not the name
            if original.endswith(".") and not hit[-1].endswith("."):
                end -= 1
                original = original[:-1]
            fake = _style(self.word(hit), s)
            self.replaced[(original, fake)] += 1
            out.append(s[last:start])
            out.append(fake)
            last = end
            changed = True
            i += n
        if not changed:
            return s
        out.append(s[last:])
        result = "".join(out)
        self.reverse.setdefault(result, s)
        return result

    def pin(self, original, rewritten):
        """The sign-in's accounts: their made-up names always map back to exactly these real ones."""
        if isinstance(original, str) and isinstance(rewritten, str):
            if original != rewritten:
                self.reverse[rewritten] = original
        elif isinstance(original, list) and isinstance(rewritten, list):
            for a, b in zip(original, rewritten):
                self.pin(a, b)
        elif isinstance(original, dict) and isinstance(rewritten, dict):
            for k in original:
                if k in rewritten:
                    self.pin(original[k], rewritten[k])

    def walk(self, obj):
        if isinstance(obj, str):
            return self.text(obj)
        if isinstance(obj, list):
            return [self.walk(x) for x in obj]
        if isinstance(obj, dict):
            return {self._key(k): self.walk(v) for k, v in obj.items()}
        return obj

    def _key(self, k):
        """A dict key is rewritten only when it reads as a name (has a space); codes and field names stay."""
        if isinstance(k, str) and " " in k:
            return self.text(k)
        return k

    def back(self, s):
        """A made-up string from an earlier answer back to the real one (request parameters and bodies)."""
        return self.reverse.get(s, s)

    def back_walk(self, obj):
        if isinstance(obj, str):
            return self.back(obj)
        if isinstance(obj, list):
            return [self.back_walk(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self.back_walk(v) for k, v in obj.items()}
        return obj
