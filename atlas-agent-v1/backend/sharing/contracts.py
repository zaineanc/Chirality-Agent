"""Data contracts for shared files: for each kind of table an operator shares, its columns, units, identifiers and
allowed values. Each contract is a YAML file in the Open Data Contract Standard v3.2.0 (odcs/<table>.odcs.yaml; the
standard's JSON Schema beside them, checked by tests/test_contracts.py). The fields are a DRAFT chosen to join Atlas's
public data and fill what it lacks (cost, NPT, design); replace them once the members agree a data dictionary. Change a
column or a limit = bump the file's `version`.

Where Atlas reads each rule in a file: a column's type = `logicalType` (a date with format yyyy-MM is a month), limits
= `logicalTypeOptions` minimum / maximum, allowed values = `enum`, other header spellings = `synonyms`, the row's key =
`primaryKey` (with the row's well), and the extensions ODCS leaves open as `customProperties`: `unit`, `notAfter`
(today / this month), the contract's `atlasLabel` / `atlasCategory`, and a schema quality rule's `notLessThan`
({column, than}) beside its SQL for other tools.

This package imports nothing from the report, business-context or target-list code (the handover rule)."""
import os
from collections import namedtuple

import yaml

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "odcs")
ORDER = ("completion_stages", "production_monthly", "drilling_summary")   # as the upload form lists them

# kind: text, int, number, date (YYYY-MM-DD), month (YYYY-MM), choice. low / high: limits (numbers, or "today" /
# "this month" for dates). aliases: other header spellings accepted.
Field = namedtuple("Field", "name kind unit required low high choices aliases")


def _custom(item, name, default=None):
    """A customProperties entry's value by its property name."""
    for entry in item.get("customProperties") or []:
        if entry.get("property") == name:
            return entry.get("value")
    return default


def _kind(prop):
    """The checker's kind for an ODCS property."""
    logical = prop.get("logicalType", "string")
    options = prop.get("logicalTypeOptions") or {}
    if prop.get("enum"):
        return "choice"
    if logical == "integer":
        return "int"
    if logical == "number":
        return "number"
    if logical == "date" and options.get("format") == "yyyy-MM":
        return "month"
    if logical == "date":
        return "date"
    return "text"


def _field(prop):
    options = prop.get("logicalTypeOptions") or {}
    high = options.get("maximum")
    if high is None:
        high = _custom(prop, "notAfter")
    choices = tuple(str(e["value"]) for e in prop.get("enum") or [])
    aliases = tuple(s["synonym"] for s in prop.get("synonyms") or [])
    return Field(prop["name"], _kind(prop), _custom(prop, "unit", ""), bool(prop.get("required")),
                 options.get("minimum"), high, choices, aliases)


def load(path):
    """(table name, contract dict, pairs) from one ODCS file: the contract as the checker uses it, and its rules that
    tie two columns as (table, the larger, the smaller, check name)."""
    with open(path, encoding="utf-8") as f:
        doc = yaml.safe_load(f)
    table = doc["schema"][0]
    props = table["properties"]
    keyed = sorted((p for p in props if p.get("primaryKey")), key=lambda p: p.get("primaryKeyPosition", 0))
    contract = {"label": _custom(doc, "atlasLabel"), "title": doc["name"], "category": _custom(doc, "atlasCategory"),
                "version": str(doc["version"]), "key": tuple(p["name"] for p in keyed),
                "what": table.get("dataGranularityDescription", ""), "status": doc.get("status"),
                "file": os.path.basename(path), "fields": [_field(p) for p in props]}
    pairs = []
    for rule in table.get("quality") or []:
        tie = _custom(rule, "notLessThan")
        if tie:
            pairs.append((table["name"], tie["column"], tie["than"], rule["name"]))
    return table["name"], contract, pairs


def _load_all():
    contracts, pairs = {}, []
    for name in ORDER:
        table, contract, ties = load(os.path.join(FOLDER, f"{name}.odcs.yaml"))
        contracts[table] = contract
        pairs += ties
    return contracts, pairs


CONTRACTS, PAIRS = _load_all()


def contract_path(name):
    """The ODCS file of a contract (served as it is to anyone who wants the agreement itself)."""
    return os.path.join(FOLDER, CONTRACTS[name]["file"])


def summary():
    """The contracts as the browser gets them: [{name, label, title, category, version, what, fields}]."""
    out = []
    for name, c in CONTRACTS.items():
        fields = [{"name": f.name, "kind": f.kind, "unit": f.unit, "required": f.required, "low": f.low,
                   "high": f.high, "choices": list(f.choices)} for f in c["fields"]]
        out.append({"name": name, "label": c["label"], "title": c["title"], "category": c["category"],
                    "version": c["version"], "status": c["status"], "what": c["what"], "fields": fields})
    return out


def _limits(f):
    parts = []
    if f.choices:
        parts.append("one of " + " / ".join(f.choices))
    if f.low is not None and f.high is not None:
        parts.append(f"{f.low} to {f.high}")
    elif f.low is not None:
        parts.append(f"at least {f.low}")
    return "; ".join(parts)


def template_csv(name):
    """A contract as a CSV to fill in: a `#` line per field (the CSV reader skips them), then the header row."""
    c = CONTRACTS[name]
    lines = [f"# Atlas data contract: {c['title']} v{c['version']} ({c['file']}, Open Data Contract Standard). "
             f"{c['what']}. Delete these # lines or keep them.",
             "# Name each row's well by uwi or licence, with its province (AB, SK or BC)."]
    for f in c["fields"]:
        bits = [f.kind]
        if f.unit:
            bits.append(f.unit)
        if f.required:
            bits.append("required")
        limits = _limits(f)
        if limits:
            bits.append(limits)
        lines.append(f"# {f.name}: {', '.join(bits)}")
    lines.append(",".join(f.name for f in c["fields"]))
    return "\n".join(lines) + "\n"
