"""MOCK data sharing (a demo of the idea, not the finished feature; see docs/projects for the consortium brief): an
operator's users upload a file tied to one of its wells, choose public or private, and Chirality reviews it; approved
public files show in the Shared page's showcase under their operator, well, location and formation. Private files are
for anonymous benchmarking only (not wired to the benchmarks yet).

Kept on disk beside the database (like the Parquet lake), so a database copy keeps its own: `<folder>/index.json` (one
record per file) and `<folder>/files/<id>/<file name>`. The first read seeds the showcase with TAQA North's Caroline
workbook (data/well_data, read in place, not copied) as an approved public share, and the demo account's operator
(business_context/demo_accounts.json, "demo": true) with a MOCK completion summary (synthetic numbers, labelled so in the
file) on its best-producing BC well, waiting for review. Seed version 2 adds MOCK shares from a few more operators on
their own real wells (labelled mock everywhere: title, file name, contents, the `mock` flag), so the showcase has
operators to search and filter; seeds are versioned (`<folder>/seeded.json`), so an existing folder gets new ones once.

A record: id, title, description, category, file_name, size, access ("public" | "private"), status ("pending" |
"approved" | "rejected"), organization (the uploading operator, as its account names it), uploaded_by, uploaded_at,
reviewed_at, review_note, flags (what the reviewer should check), well {id, licence, label, name, province, location,
lat, lon, field, operator, operator_name}, formation, and `stored` (where the file is: "files/<id>/<name>" or
"well_data/<name>"; never sent to the browser)."""
import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid
from collections import Counter

from ...core.config import DATA_DIR
from ...db import get_engine
from ...sharing import roles
from ...sharing.contracts import CONTRACTS

CATEGORIES = ["Logs", "Drilling", "Completion", "Production", "Geology", "Other"]
MAX_BYTES = 50 * 1024 * 1024
SEED_ID = "seed-taqa-caroline"
SEED_VERSION = 3
MOCK_OPERATORS = {"AB": 4, "BC": 3}   # operators given mock shares per province (seed version 2)
MOCK_WELLS = 3            # wells each
# the mock files: (category, title, file stem, a line on what it holds); each operator gets a few, in turn
MOCK_FILES = [
    ("Completion", "Completion summary", "completion_summary", "Stage-by-stage proppant, fluid, rate and pressure."),
    ("Drilling", "Drilling report", "drilling_report", "Daily depth, ROP, mud weight and bit runs."),
    ("Logs", "Mud log", "mud_log", "Gas shows, cuttings descriptions and ROP by depth."),
    ("Production", "Production test", "production_test", "Flowback and initial test rates by day."),
    ("Geology", "Core analysis", "core_analysis", "Porosity, permeability and saturation by sample depth."),
    ("Completion", "Frac design", "frac_design", "Planned stages, clusters, spacing and proppant schedule."),
]
_lock = threading.Lock()


def folder():
    """Where shared files live: beside the SQLite file (data/shared for Atlas's own database), else data/shared."""
    engine = get_engine()
    if engine.dialect.name == "sqlite" and engine.url.database not in (None, "", ":memory:"):
        return os.path.join(os.path.dirname(os.path.abspath(engine.url.database)), "shared")
    return os.path.join(DATA_DIR, "shared")


def _index_path():
    return os.path.join(folder(), "index.json")


def well_context(well_id):
    """The map's facts for a well id ("AB-0523679", a BC WA number…), or None when the map doesn't know it."""
    from .map_details import detail
    found = detail("well", str(well_id))
    if not found:
        return None
    keys = ("id", "licence", "label", "name", "province", "location", "lat", "lon", "field", "operator", "operator_name")
    context = {k: found.get(k) for k in keys}
    # the well's formations as names (the detail lists plain names; an entry may also be {name, ...})
    names = []
    for entry in found.get("formations") or []:
        name = entry
        if isinstance(entry, dict):
            name = entry.get("name")
        if name:
            names.append(str(name))
    context["formations"] = names
    return context


def _workbook_formation(map_id):
    """The formation most of a workbook well's frac stages sit in (the 3D view's data), or None."""
    from .well_3d import well_3d
    try:
        data = well_3d(map_id)
    except Exception:
        return None
    if not data:
        return None
    names = [s.get("formation") for s in data.get("stages", []) if s.get("formation")]
    if not names:
        return None
    return Counter(names).most_common(1)[0][0]


def _seed():
    """TAQA North's Caroline workbook as an approved public share, when data/well_data holds it."""
    index_file = os.path.join(DATA_DIR, "well_data", "index.json")
    if not os.path.exists(index_file):
        return []
    with open(index_file, encoding="utf-8") as f:
        workbooks = json.load(f)
    entry = workbooks.get("AB-0523679")
    if not entry:
        return []
    path = os.path.join(DATA_DIR, "well_data", entry["file"])
    if not os.path.exists(path):
        return []
    well = well_context("AB-0523679") or {"id": "AB-0523679", "licence": "0523679", "province": "AB"}
    well.pop("formations", None)
    well["uwi"] = entry.get("uwi")
    return [{
        "id": SEED_ID, "title": "Well log, survey and frac stages",
        "description": "Composite log (gamma, ROP, gas, porosity), directional survey, formation tops and every frac "
                       "stage's treatment summary for the Caroline Hz well.",
        "category": "Logs", "file_name": entry["file"], "size": os.path.getsize(path), "access": "public",
        "status": "approved", "organization": well.get("operator_name") or "TAQA NORTH LTD.", "uploaded_by": "TAQA North",
        "uploaded_at": "2026-11-12T09:30:00", "reviewed_at": "2026-11-12T14:05:00", "review_note": "", "flags": [],
        "well": well, "formation": _workbook_formation("AB-0523679"), "stored": f"well_data/{entry['file']}"
    }]


def _demo_well(account):
    """The demo operator's best-producing BC well with a formation in Atlas (its company group's), else any of its wells;
    None when it isn't on the target list or has none on the map."""
    from ..routes.common import _target_codes
    from .map_data import _data
    try:
        _, codes = _target_codes(account.get("operator"))
    except Exception:
        return None
    wells = _data()["wells"]
    own = wells[wells.operator.isin(codes) & wells.latitude.notna()]
    if own.empty:
        return None
    best = own[(own.province == "BC") & own.formation.notna()]
    if best.empty:
        best = own
    return str(best.sort_values("boe_12m", ascending=False).iloc[0]["id"])


def _mock_completion_csv(seed_md):
    """A clearly synthetic completion summary: 20 stages along a made-up lateral (no real operator's numbers)."""
    lines = ["# MOCK DATA: synthetic numbers for the Atlas data-sharing demo, not real operator data",
             "stage,interval_top_m,interval_base_m,proppant_t,clean_fluid_m3,avg_rate_m3min,avg_pressure_mpa"]
    for k in range(20):
        top = seed_md + k * 75
        lines.append(f"{k + 1},{top},{top + 75},{90 + (k * 7) % 25},{1150 + (k * 37) % 300},{11 + (k % 4) * 0.5},"
                     f"{58 + (k * 3) % 9}")
    return ("\n".join(lines) + "\n").encode()


def _demo_upload():
    """The demo account's MOCK completion summary as a pending public upload (none without a demo account or a well)."""
    from ..routes.auth import accounts
    account = next((a for a in accounts() if a.get("demo") and a.get("operator")), None)
    if account is None:
        return []
    well_id = _demo_well(account)
    if well_id is None:
        return []
    well = well_context(well_id)
    if well is None:
        return []
    formations = well.pop("formations", [])
    record_id = "seed-demo-mock"
    name = "MOCK_completion_summary.csv"
    target_dir = os.path.join(folder(), "files", record_id)
    os.makedirs(target_dir, exist_ok=True)
    content = _mock_completion_csv(2500)
    with open(os.path.join(target_dir, name), "wb") as f:
        f.write(content)
    formation = None
    if formations:
        formation = formations[0]
    return [{
        "id": record_id, "title": "Completion summary (mock)",
        "description": "Synthetic sample for the demo: 20 frac stages with proppant, fluid, rate and pressure.",
        "category": "Completion", "file_name": name, "size": len(content), "access": "public", "status": "pending",
        "organization": account.get("organization"), "uploaded_by": account.get("name"),
        "uploaded_at": "2026-11-19T10:15:00", "reviewed_at": None, "review_note": "", "flags": [], "mock": True,
        "well": well, "formation": formation, "stored": f"files/{record_id}/{name}"
    }]


def _mock_csv(stem, k):
    """A small, clearly synthetic CSV for a mock file (its first line says so)."""
    lines = [f"# MOCK DATA: synthetic {stem.replace('_', ' ')} for the Atlas data-sharing demo, not real operator data",
             "row,depth_m,value_a,value_b"]
    for i in range(12):
        lines.append(f"{i + 1},{1800 + i * 90 + k * 7},{round(10 + (i * 13 + k) % 40 * 0.7, 1)},{(i * 29 + k * 3) % 100}")
    return ("\n".join(lines) + "\n").encode()


def _mock_operators():
    """Seed version 2: MOCK public shares from the operators with the most wells in each province (MOCK_OPERATORS; not
    TAQA North, not the demo account's operator), on each one's best-producing wells. Alberta wells need a formation in
    the map; BC wells take theirs from the well's details. An operator's name is kept in capitals, as Petrinex writes
    it, so a company active in both provinces is one profile."""
    from ..routes.auth import accounts
    from ..routes.common import _target_codes
    from .map_data import _data
    wells = _data()["wells"]
    skip = {"A2TG"}  # TAQA North shares the real workbook
    demo = next((a for a in accounts() if a.get("demo") and a.get("operator")), None)
    if demo:
        try:
            skip |= set(_target_codes(demo["operator"])[1])
        except Exception:
            pass
    placed = wells[wells.latitude.notna() & ~wells.operator.isin(skip)]
    picks = []   # (operator code, its usable wells) per province
    for province, count in MOCK_OPERATORS.items():
        usable = placed[placed.province == province]
        if province == "AB":
            usable = usable[usable.formation.notna()]
        picks += [(code, usable) for code in usable.operator.value_counts().index[:count]]
    records, k = [], 0
    for code, usable in picks:
        best = usable[usable.operator == code].sort_values("boe_12m", ascending=False).head(MOCK_WELLS)
        for well_id in best.id:
            well = well_context(well_id)
            if well is None or not well.get("operator_name"):
                continue
            formations = well.pop("formations", [])
            category, title, stem, what = MOCK_FILES[k % len(MOCK_FILES)]
            record_id = f"seed-mock-{k:02d}"
            name = f"MOCK_{stem}.csv"
            target_dir = os.path.join(folder(), "files", record_id)
            os.makedirs(target_dir, exist_ok=True)
            content = _mock_csv(stem, k)
            with open(os.path.join(target_dir, name), "wb") as f:
                f.write(content)
            formation = None
            if formations:
                formation = formations[0]
            day_of_month = 1 + (k * 3) % 28
            records.append({
                "id": record_id, "title": f"{title} (mock)", "description": f"Synthetic sample for the demo. {what}",
                "category": category, "file_name": name, "size": len(content), "access": "public",
                "status": "approved", "organization": well["operator_name"].upper(), "uploaded_by": "Demo seed",
                "uploaded_at": f"2026-10-{day_of_month:02d}T09:00:00", "reviewed_at": f"2026-10-{day_of_month:02d}T15:00:00",
                "review_note": "", "flags": [], "mock": True, "well": well, "formation": formation,
                "stored": f"files/{record_id}/{name}"})
            k += 1
    return records


def _contract_csv(name, wells):
    """A synthetic file in a contract's layout (its first line says so) for the given wells [(WA number, spud year)];
    the completion file carries two bad rows on purpose (a unit slip, an unknown well) so the demo shows dead letters."""
    lines = [f"# MOCK DATA: synthetic {name.replace('_', ' ')} for the Atlas data-sharing demo, not real operator data"]
    if name == "completion_stages":
        lines.append("licence,province,stage,top_md_m,base_md_m,frac_date,proppant_t,fluid_m3,fluid_system,"
                     "completion_method,clusters,avg_pressure_kpa,max_pressure_kpa,avg_rate_m3_min,npt_hours,stage_cost_cad")
        for w, (wa, year) in enumerate(wells):
            for s in range(1, 31):
                top = 2600 + s * 60 + w * 15
                proppant = 95 + (s * 7 + w * 11) % 40
                lines.append(f"{wa},BC,{s},{top},{top + 60},{year}-09-{1 + s // 3:02d},{proppant},{780 + (s * 13) % 90},"
                             f"slickwater,plug_perf,{6 + s % 3},{52000 + s * 90},{61000 + s * 80},{14 + s % 4},"
                             f"{(s * 3) % 5 * 0.5},{41000 + s * 120}")
        lines.append(f"{wells[0][0]},BC,31,4500,4560,{wells[0][1]}-09-20,9500,800,slickwater,plug_perf,6,52000,61000,14,0,41000")
        lines.append("99999999,BC,1,2600,2660,2024-09-01,100,800,slickwater,plug_perf,6,52000,61000,14,0,41000")
    elif name == "production_monthly":
        lines.append("licence,province,month,oil_m3,condensate_m3,gas_e3m3,water_m3,hours_on")
        wa = wells[0][0]
        for m in range(12):
            month = f"2025-{m + 1:02d}"
            lines.append(f"{wa},BC,{month},0,{round(420 * 0.93 ** m, 1)},{round(2900 * 0.92 ** m, 1)},"
                         f"{round(180 * 0.95 ** m, 1)},{720 - (m % 3) * 24}")
    else:
        lines.append("licence,province,spud_date,rig_release_date,td_md_m,lateral_m,rig,drill_days,npt_hours,well_cost_cad")
        for w, (wa, year) in enumerate(wells):
            lines.append(f"{wa},BC,{year}-03-{2 + w * 5:02d},{year}-03-{14 + w * 5:02d},{5200 + w * 140},{2600 + w * 90},"
                         f"MOCK RIG {w + 1},{12 + w},{6 + w * 2},{4100000 + w * 150000}")
    return ("\n".join(lines) + "\n").encode()


def _contract_seeds():
    """Seed version 3: one MOCK file per contract on the BC operator with the most wells (not the demo account's), on
    its three best-producing wells: completion stages as an operator's file over two wells (pending, with two bad rows),
    monthly production on one well and a drilling summary over all three (approved). Checked after they're saved."""
    from .map_data import _data
    wells = _data()["wells"]
    bc = wells[(wells.province == "BC") & wells.latitude.notna()]
    if not len(bc):
        return []
    code = bc.operator.value_counts().index[0]
    best = bc[bc.operator == code].sort_values("boe_12m", ascending=False).head(3)
    picked = []
    for well_id in best.id:
        well = well_context(well_id)
        if well and well.get("operator_name"):
            picked.append(well)
    if len(picked) < 3:
        return []
    org = picked[0]["operator_name"].upper()
    years = [(str(w["id"]), 2024) for w in picked]
    plans = [("completion_stages", years[:2], None, "pending"), ("production_monthly", years[:1], picked[0], "approved"),
             ("drilling_summary", years, None, "approved")]
    records = []
    for k, (name, on, well, status) in enumerate(plans):
        record_id = f"seed-contract-{k}"
        file_name = f"MOCK_{name}.csv"
        content = _contract_csv(name, on)
        target_dir = os.path.join(folder(), "files", record_id)
        os.makedirs(target_dir, exist_ok=True)
        with open(os.path.join(target_dir, file_name), "wb") as f:
            f.write(content)
        asset = {"kind": "operator", "id": org, "label": org}
        if well is not None:
            asset = {**{k2: v for k2, v in well.items() if k2 != "formations"}, "kind": "well"}
        c = CONTRACTS[name]
        record = {"id": record_id, "title": f"{c['title']} (mock)", "description": f"Synthetic sample for the demo. {c['what']}.",
                  "category": c["category"], "file_name": file_name, "size": len(content), "access": "public",
                  "status": status, "organization": org, "uploaded_by": "Demo seed",
                  "uploaded_at": f"2026-12-0{k + 1}T09:00:00", "reviewed_at": None, "review_note": "", "flags": [],
                  "mock": True, "asset": asset, "formation": None, "stored": f"files/{record_id}/{file_name}",
                  "format": name, "version": 1, "sha256": hashlib.sha256(content).hexdigest(), "validation": "none",
                  "seed_check": True}
        if status == "approved":
            record["reviewed_at"] = f"2026-12-0{k + 1}T15:00:00"
        if well is not None:
            record["well"] = {k2: v for k2, v in asset.items() if k2 != "kind"}
        records.append(record)
    return records


# each seed version's records, added once to a folder that hasn't had that version
SEEDS = {1: lambda: _seed() + _demo_upload(), 2: _mock_operators, 3: _contract_seeds}


def _seeded_path():
    return os.path.join(folder(), "seeded.json")


def _load():
    path = _index_path()
    records = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            records = json.load(f)
    # which seed versions this folder has had (a folder from before versioning had version 1)
    done = 0
    if os.path.exists(_seeded_path()):
        with open(_seeded_path(), encoding="utf-8") as f:
            done = json.load(f).get("version", 0)
    elif os.path.exists(path):
        done = 1
    if done < SEED_VERSION:
        have = {r["id"] for r in records}
        for version in range(done + 1, SEED_VERSION + 1):
            records += [r for r in SEEDS[version]() if r["id"] not in have]
        # contract seeds are checked like an upload (their rows and dead letters written), as their organization
        for r in records:
            if r.pop("seed_check", False):
                _check(r, {"organization": r["organization"], "operator": r["organization"]})
        _save(records)
        os.makedirs(folder(), exist_ok=True)
        with open(_seeded_path(), "w", encoding="utf-8") as f:
            json.dump({"version": SEED_VERSION}, f)
    return records


def _save(records):
    os.makedirs(folder(), exist_ok=True)
    temp = _index_path() + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=1)
    os.replace(temp, _index_path())


ASSET_KINDS = ("well", "facility", "pipeline")


def _asset(record):
    """The asset a record is tied to, {kind, id, ...}: its `asset`, or (records from before assets) its `well`."""
    found = record.get("asset")
    if found:
        return found
    return {**(record.get("well") or {}), "kind": "well"}


def _visible(record, account):
    """Whether the account may see a record: approved public files, its own organization's, or anything (the admin)."""
    return roles.sees(account, record)


def _public(record):
    """A record as the browser gets it: everything but where the file is stored, with its asset."""
    out = {k: v for k, v in record.items() if k != "stored"}
    out["asset"] = _asset(record)
    return out


def file_counts(account):
    """{(asset kind, asset id): how many files the account may see on it} (the Assets view's Files column)."""
    with _lock:
        records = _load()
    counts = Counter()
    for r in records:
        if _visible(r, account):
            for key in _asset_keys(r):
                counts[key] += 1
    return dict(counts)


def _asset_keys(record):
    """The (kind, id) pairs a record shows on: its asset, or, for an operator's file covering many wells, each well."""
    a = _asset(record)
    if a.get("kind") == "operator":
        return [("well", str(w)) for w in record.get("wells") or []]
    return [(a.get("kind"), str(a.get("id")))]


def for_asset(account, kind, asset_id):
    """The files on one asset that the account may see, newest first."""
    with _lock:
        records = _load()
    rows = []
    for r in records:
        if (kind, str(asset_id)) in _asset_keys(r) and _visible(r, account):
            rows.append(_public(r))
    rows.sort(key=lambda r: r["uploaded_at"], reverse=True)
    return rows


def asset_context(kind, asset_id):
    """The map's facts for an asset, kept on its record (a well: as well_context; a facility or pipeline from the map's
    details), with "kind"; None when the map doesn't know it."""
    if kind == "well":
        well = well_context(asset_id)
        if well is None:
            return None
        return {**well, "kind": "well"}
    if kind not in ASSET_KINDS:
        return None
    from .map_details import detail
    found = detail(kind, str(asset_id))
    if not found:
        return None
    keys = ("licence", "name", "type", "status", "province", "location", "lat", "lon", "operator", "operator_name",
            "substance", "from_location", "to_location")
    context = {k: found.get(k) for k in keys if found.get(k) is not None}
    context["id"] = str(asset_id)
    label = context["id"]
    if kind == "pipeline" and context.get("licence"):
        label = context["licence"]
    context.update(kind=kind, label=label, formations=[])
    return context


def _is_admin(account):
    return account.get("role") == "admin"


def _same_operator(well, account):
    """Whether the well's operator in Atlas is the account's own (its operator's name, compared without case)."""
    own = str(account.get("operator") or account.get("organization") or "").strip().lower()
    names = {str(well.get(k) or "").strip().lower() for k in ("operator_name", "group")}
    return bool(own) and own in names


def listing(scope, account):
    """The files a scope shows: "public" (approved public files, everyone), "mine" (the account's organization's, every
    status and access), "review" (pending ones, the admin only)."""
    with _lock:
        records = _load()
    if scope == "mine":
        rows = [r for r in records if r["organization"] == account.get("organization")]
    elif scope == "review":
        if not roles.reviews(account):
            return None
        rows = [r for r in records if r["status"] == "pending" and roles.can_review(account, r)]
    else:
        rows = [r for r in records if r["status"] == "approved" and r["access"] == "public"]
    rows.sort(key=lambda r: r["uploaded_at"], reverse=True)
    return [_public(r) for r in rows]


def _safe_name(name):
    """A file name with no folders and nothing a file system rejects."""
    base = os.path.basename(str(name or "file")).strip() or "file"
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base)[:150]


def _store(stream, target_dir, name):
    """Write an upload to target_dir/name in chunks: (size, sha256). ValueError (folder removed) over MAX_BYTES."""
    os.makedirs(target_dir, exist_ok=True)
    target = os.path.join(target_dir, name)
    size = 0
    digest = hashlib.sha256()
    with open(target, "wb") as out:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_BYTES:
                out.close()
                shutil.rmtree(target_dir, ignore_errors=True)
                raise ValueError("The file is over 50 MB")
            digest.update(chunk)
            out.write(chunk)
    return size, digest.hexdigest()


def _asset_key(record):
    a = _asset(record)
    return (a.get("kind"), str(a.get("id")))


def _format_of(fmt, path, name):
    """The upload's format: a contract's name, or "document". Empty `fmt` = guessed from a table's header."""
    if fmt in CONTRACTS or fmt == "document":
        return fmt
    if fmt:
        raise ValueError(f"Format must be document or one of {', '.join(CONTRACTS)}")
    from ...sharing.validate import read_table, guess_format
    try:
        header, _ = read_table(path, name)
    except Exception:  # not a table (a PDF, a LAS file): a document
        return "document"
    return guess_format(header)


def upload(account, asset_id, category, access, title, description, formation, file_name, stream, asset_kind="well",
           fmt=""):
    """Save an upload as pending review; returns the record (the existing one when the same organization already
    shared the same file on the same asset with the same access: a retry). `fmt`: "" (guess), "document" or a contract's name. No asset = an
    operator's file covering many wells (contract formats only: each row names its well). ValueError for anything the
    form got wrong."""
    if category not in CATEGORIES:
        raise ValueError(f"Type must be one of {', '.join(CATEGORIES)}")
    if access not in ("public", "private"):
        raise ValueError("Access must be public or private")
    asset = None
    formations = []
    flags = []
    if asset_id:
        asset = asset_context(asset_kind, asset_id)
        if asset is None:
            raise ValueError(f"No {asset_kind} {asset_id!r} on the map")
        formations = asset.pop("formations", [])
        if not _same_operator(asset, account) and not _is_admin(account):
            flags.append(f"The {asset_kind}'s licence isn't under this operator in Atlas: check it was theirs for the data's dates")
    elif fmt not in CONTRACTS:
        raise ValueError("Pick an asset, or a contract format for a file covering several wells")
    else:
        asset = {"kind": "operator", "id": account.get("organization"), "label": account.get("organization")}
    record_id = uuid.uuid4().hex[:12]
    name = _safe_name(file_name)
    target_dir = os.path.join(folder(), "files", record_id)
    size, sha = _store(stream, target_dir, name)
    try:
        chosen_format = _format_of(fmt, os.path.join(target_dir, name), name)
    except ValueError:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise
    with _lock:
        same = [r for r in _load() if r.get("sha256") == sha and r.get("organization") == account.get("organization")
                and r.get("access") == access and _asset_key(r) == (asset.get("kind"), str(asset.get("id")))]
    if same:   # the same file again (a retry, a double click): the record it already has
        shutil.rmtree(target_dir, ignore_errors=True)
        return _public(same[0])
    chosen_formation = (formation or "").strip()
    if not chosen_formation and formations:
        chosen_formation = formations[0]
    record = {"id": record_id, "title": (title or "").strip() or name, "description": (description or "").strip(),
              "category": category, "file_name": name, "size": size, "access": access, "status": "pending",
              "organization": account.get("organization"), "uploaded_by": account.get("name"),
              "uploaded_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "reviewed_at": None, "review_note": "",
              "flags": flags, "asset": asset, "formation": chosen_formation or None,
              "stored": f"files/{record_id}/{name}", "format": chosen_format, "version": 1, "sha256": sha,
              "validation": "none"}
    if asset_kind == "well" and asset_id:  # well records keep `well` too (Home's Details and older records read it)
        record["well"] = {k: v for k, v in asset.items() if k != "kind"}
    if chosen_format in CONTRACTS:
        _check(record, account)
    with _lock:
        records = _load()
        records.append(record)
        _save(records)
    return _public(record)


def resolve_well(id_text, province):
    """The map's well for a licence, WA number or UWI (any spelling) in a province (None = any), as well_context gives
    it; None when Atlas doesn't know it."""
    from .map_data import _data
    from .sharing_assets import _well_uwis, _plain_text
    d = _data()
    if "share_well_index" not in d:
        index = {}
        for well_id, prov in zip(d["wells"].id, d["wells"].province):
            licence = str(well_id)
            if prov != "BC":
                licence = licence.split("-", 1)[-1]
            index[(prov, _plain_text(licence).lstrip("0"))] = str(well_id)
        for well_id, uwis in _well_uwis(d).items():
            for uwi in uwis:
                index[("UWI", _plain_text(uwi))] = str(well_id)
        d["share_well_index"] = index
    index = d["share_well_index"]
    plain = _plain_text(id_text)
    found = None
    provinces = ["AB", "SK", "BC"]
    if province:
        provinces = [province]
    for prov in provinces:
        found = found or index.get((prov, plain.lstrip("0")))
    found = found or index.get(("UWI", plain))
    if found is None:
        return None
    return well_context(found)


def _check(record, account):
    """Check a contract file and keep the result on the record; its valid rows and dead letters replace the record's
    earlier ones (one transaction), so a recheck or a new version never duplicates them."""
    from ...sharing.validate import read_table, check
    from ...db import dead_queue, shared_rows
    from sqlalchemy import delete, insert
    path = os.path.join(folder(), record["stored"])
    default = None
    if _asset(record).get("kind") == "well":
        default = {"id": str(_asset(record).get("id"))}
    known = {}

    def resolve(id_text, province):
        key = (id_text, province)
        if key not in known:
            known[key] = resolve_well(id_text, province)
        return known[key]

    def own(well):
        return _is_admin(account) or _same_operator(well, account)
    try:
        header, rows = read_table(path, record["file_name"])
        result = check(record["format"], header, rows, resolve, default, own)
    except Exception as e:  # unreadable: the whole file is the dead letter
        result = {"status": "failed", "file_errors": [f"Unreadable: {e}"], "valid": [], "dead": [], "flags": [],
                  "rows_total": 0, "wells": []}
    contract = record["format"]
    letters = []
    for err in result["file_errors"]:
        letters.append(dead_queue.letter("submission", record["id"], contract, "file", err.split(":")[0], None, err))
    for d in result["dead"]:
        letters.append(dead_queue.letter("submission", record["id"], contract, d["kind"], d["check"], d["row"],
                                         d["detail"], row_number=d["row_number"]))
    with get_engine().begin() as conn:
        conn.execute(delete(shared_rows).where(shared_rows.c.record_id == record["id"]))
        if result["status"] != "failed" and result["valid"]:
            conn.execute(insert(shared_rows), [
                {"record_id": record["id"], "row_key": key[:120], "contract": contract, "well_id": well_id,
                 "row_json": json.dumps(row, sort_keys=True)} for key, well_id, row in result["valid"]])
        dead_queue.replace_letters(conn, "submission", record["id"], letters)
    record["validation"] = result["status"]
    record["contract_version"] = CONTRACTS[contract]["version"]
    record["rows_total"] = result["rows_total"]
    record["rows_valid"] = len(result["valid"])
    record["rows_dead"] = len(result["dead"])
    record["file_errors"] = result["file_errors"]
    record["row_flags"] = result["flags"]
    if _asset(record).get("kind") == "operator":
        record["wells"] = result["wells"]


def new_version(account, record_id, file_name, stream):
    """The uploading organization replaces a record's file with a fixed one: same id and asset, version + 1, pending
    again, checked again (its rows and dead letters replaced). The same file again changes nothing. None if unknown;
    PermissionError for anyone else."""
    with _lock:
        record = next((r for r in _load() if r["id"] == record_id), None)
    if record is None:
        return None
    if record["organization"] != account.get("organization"):
        raise PermissionError("Only the operator that shared a file can send a new version")
    name = _safe_name(file_name)
    staging = os.path.join(folder(), "files", record_id + ".new")
    size, sha = _store(stream, staging, name)
    if sha == record.get("sha256"):
        shutil.rmtree(staging, ignore_errors=True)
        return _public(record)
    with _lock:
        records = _load()
        record = next(r for r in records if r["id"] == record_id)
        target_dir = os.path.join(folder(), "files", record_id)
        if record["stored"].startswith("files/"):
            shutil.rmtree(target_dir, ignore_errors=True)
        os.replace(staging, target_dir)
        record.update({"file_name": name, "size": size, "sha256": sha, "stored": f"files/{record_id}/{name}",
                       "version": record.get("version", 1) + 1, "status": "pending", "reviewed_at": None,
                       "review_note": "", "uploaded_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        if record.get("format") in CONTRACTS:
            _check(record, account)
        _save(records)
    return _public(record)


def records_by_id():
    """{record id: record} (the dead-letter screens' role checks)."""
    with _lock:
        return {r["id"]: r for r in _load()}


def review(account, record_id, approve, note=""):
    """The admin approves or rejects a pending file; returns the record, None if unknown. PermissionError for members."""
    if not roles.reviews(account):
        raise PermissionError("Only reviewers review shared files")
    with _lock:
        records = _load()
        record = next((r for r in records if r["id"] == record_id), None)
        if record is None:
            return None
        if not roles.can_review(account, record):
            raise PermissionError("This file isn't yours to review")
        record["status"] = "approved"
        if not approve:
            record["status"] = "rejected"
        record["reviewed_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        record["review_note"] = (note or "").strip()
        _save(records)
    return _public(record)


def remove(account, record_id):
    """The uploading organization (or the admin) takes a file down: gone from the showcase and the well's history.
    True if removed, None if unknown; PermissionError for anyone else."""
    with _lock:
        records = _load()
        record = next((r for r in records if r["id"] == record_id), None)
        if record is None:
            return None
        if record["organization"] != account.get("organization") and not _is_admin(account):
            raise PermissionError("Only the operator that shared a file can remove it")
        records.remove(record)
        _save(records)
    # an uploaded file is deleted with its record; a seeded workbook stays where it was (data/well_data)
    if record["stored"].startswith("files/"):
        shutil.rmtree(os.path.join(folder(), "files", record_id), ignore_errors=True)
    _forget_rows(record_id)
    return True


def _forget_rows(record_id):
    """A removed record's valid rows and dead letters go with it (its decisions stay, harmless)."""
    from ...db import dead_queue, shared_rows
    from sqlalchemy import delete
    with get_engine().begin() as conn:
        conn.execute(delete(shared_rows).where(shared_rows.c.record_id == record_id))
        dead_queue.replace_letters(conn, "submission", record_id, [])


def file_for(account, record_id):
    """(path, file name) to download, None if unknown; PermissionError when the account may not have it (a public,
    approved file: anyone signed in; otherwise the uploading organization and the admin)."""
    with _lock:
        records = _load()
    record = next((r for r in records if r["id"] == record_id), None)
    if record is None:
        return None
    if not roles.sees(account, record):
        raise PermissionError("This file isn't shared with your organization")
    if record["stored"].startswith("well_data/"):
        path = os.path.join(DATA_DIR, record["stored"])
    else:
        path = os.path.join(folder(), record["stored"])
    if not os.path.exists(path):
        return None
    return path, record["file_name"]


# ---------- a well's files on the map ----------

PREVIEW_ROWS = 1000   # rows a table preview returns (the whole file stays a download)


def for_well(account, well_id):
    """The files shared on one well that the account may see: approved public ones, and every file of its own
    organization (any status or access; the admin sees all), newest first."""
    return for_asset(account, "well", well_id)


def _cell(value):
    """A cell as JSON can carry it: dates as ISO text, numbers and text as they are, blanks as None."""
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (int, float, str, bool)):
        return value
    return str(value)


def _table(rows):
    """{columns, rows, total, truncated} from a sheet's rows: the first row with anything in it is the header, then up
    to PREVIEW_ROWS rows (empty rows skipped)."""
    rows = [row for row in rows if any(v not in (None, "") for v in row)]
    if not rows:
        return {"columns": [], "rows": [], "total": 0, "truncated": False}
    header = []
    for k, name in enumerate(rows[0]):
        header.append(str(name).strip() or f"Column {k + 1}")
    width = len(header)
    body = [[_cell(v) for v in list(row)[:width]] + [None] * max(0, width - len(row)) for row in rows[1:]]
    return {"columns": header, "rows": body[:PREVIEW_ROWS], "total": len(body), "truncated": len(body) > PREVIEW_ROWS}


def preview(account, record_id, sheet=None):
    """A shared file as a table, for viewing in the browser: a CSV (lines starting with # are notes, skipped) or one sheet
    of an Excel workbook (the first unless `sheet` names another). {sheets, sheet, columns, rows, total, truncated}, or
    {"unsupported": True} for any other file type; None if unknown. PermissionError as for a download."""
    found = file_for(account, record_id)
    if found is None:
        return None
    path, name = found
    extension = os.path.splitext(name)[1].lower()
    if extension in (".csv", ".txt"):
        import csv
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            lines = [line for line in f if not line.lstrip().startswith("#")]
        return {"sheets": [], "sheet": None, **_table(list(csv.reader(lines)))}
    if extension in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            names = book.sheetnames
            chosen = names[0]
            if sheet in names:
                chosen = sheet
            rows = []
            for row in book[chosen].iter_rows(values_only=True):
                rows.append(list(row))
                if len(rows) > PREVIEW_ROWS * 3:   # enough to fill the preview after blank rows are skipped
                    break
            table = _table(rows)
            # the true row count of a long sheet: its dimension (read only; the preview stops early)
            if len(rows) > PREVIEW_ROWS * 3 and book[chosen].max_row:
                table["total"] = max(table["total"], book[chosen].max_row - 1)
                table["truncated"] = True
        finally:
            book.close()
        return {"sheets": names, "sheet": chosen, **table}
    return {"unsupported": True, "sheets": [], "sheet": None, "columns": [], "rows": [], "total": 0, "truncated": False}
