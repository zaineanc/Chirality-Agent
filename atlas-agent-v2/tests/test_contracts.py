"""Data contracts for shared files (backend/sharing/contracts.py, validate.py): a good file passes; a missing column
fails the file; bad rows become dead letters (type, limit, unknown well, another well, repeated key); aliases match;
a well's upload fills empty ids; the template lists every field."""
from backend.sharing import validate as V
from backend.sharing.contracts import template_csv, CONTRACTS

WELLS = {("0000001", "AB"): {"id": "AB-0000001"}, ("0000002", "AB"): {"id": "AB-0000002"}}


def resolve(id_text, province):
    return WELLS.get((id_text.zfill(7), province))


HEADER = ["licence", "province", "Stage #", "top_md_m", "base_md_m", "frac_date", "proppant_t", "fluid_m3"]


def row(licence="1", stage="1", top="3000", base="3050", when="2025-03-01", proppant="120", fluid="900", province="AB"):
    return [licence, province, stage, top, base, when, proppant, fluid]


def test_a_good_file_passes_with_its_wells_and_keys():
    out = V.check("completion_stages", HEADER, [row(stage="1"), row(stage="2"), row(licence="2", stage="1")], resolve)
    assert out["status"] == "passed" and out["dead"] == [] and out["wells"] == ["AB-0000001", "AB-0000002"]
    assert out["valid"][0][0] == "AB-0000001|1" and out["valid"][0][2]["proppant_t"] == 120


def test_a_missing_required_column_fails_the_whole_file():
    out = V.check("completion_stages", HEADER[:-1], [row()[:-1]], resolve)
    assert out["status"] == "failed" and "fluid_m3" in out["file_errors"][0] and out["valid"] == []


def test_bad_rows_are_dead_letters_and_the_rest_pass():
    rows = [row(stage="1"), row(stage="2", proppant="9000"), row(stage="3", fluid="lots"), row(stage="4", base="2000"),
            row(licence="99", stage="5"), row(stage="1"), row(stage="6", when="2099-01-01")]
    out = V.check("completion_stages", HEADER, rows, resolve)
    assert out["status"] == "partial" and len(out["valid"]) == 1
    checks = [d["check"] for d in out["dead"]]
    assert checks == ["proppant_t above 2000", "fluid_m3 not a number", "base above top", "unknown well",
                      "repeated key", checks[-1]]
    assert checks[-1].startswith("frac_date after") and out["dead"][0]["row_number"] == 3
    assert out["dead"][0]["row"]["Stage #"] == "2", "the row is kept as filed"


def test_a_wells_upload_fills_empty_ids_and_rejects_another_wells_rows():
    header = HEADER[2:]
    out = V.check("completion_stages", header, [row()[2:]], resolve, default_well={"id": "AB-0000001"})
    assert out["status"] == "passed" and out["wells"] == ["AB-0000001"]
    mixed = V.check("completion_stages", HEADER, [row(licence="2")], resolve, default_well={"id": "AB-0000001"})
    assert [d["check"] for d in mixed["dead"]] == ["row for another well"] and mixed["status"] == "failed"


def test_a_well_not_under_the_operator_is_flagged_once_not_rejected():
    out = V.check("completion_stages", HEADER, [row(stage="1"), row(stage="2")], resolve, own=lambda w: False)
    assert out["status"] == "passed" and len(out["flags"]) == 1


def test_the_format_is_guessed_from_the_header_and_the_template_lists_every_field():
    assert V.guess_format(HEADER) == "completion_stages"
    assert V.guess_format(["md", "gamma"]) == "document"
    assert V.guess_format(["uwi", "province", "month", "oil", "condensate", "gas", "water", "hours"]) == "production_monthly"
    text = template_csv("drilling_summary")
    assert text.splitlines()[-1] == ",".join(f.name for f in CONTRACTS["drilling_summary"]["fields"])
    assert "# td_md_m: number, m, required" in text


def test_every_contract_file_follows_the_open_data_contract_standard():
    # the official ODCS v3.2.0 JSON Schema (Bitol, Apache-2.0), kept beside the contracts so the test runs offline
    import json
    import os
    import jsonschema
    import yaml
    from backend.sharing import contracts
    with open(os.path.join(contracts.FOLDER, "odcs-json-schema-v3.2.0.json"), encoding="utf-8") as f:
        schema = json.load(f)
    files = sorted(n for n in os.listdir(contracts.FOLDER) if n.endswith(".odcs.yaml"))
    assert files == ["completion_stages.odcs.yaml", "drilling_summary.odcs.yaml", "production_monthly.odcs.yaml"]
    validator = jsonschema.Draft201909Validator(schema)
    for name in files:
        with open(os.path.join(contracts.FOLDER, name), encoding="utf-8") as f:
            doc = yaml.safe_load(f)
        problems = [f"{'/'.join(map(str, e.path))}: {e.message}" for e in validator.iter_errors(doc)]
        assert not problems, f"{name}: " + "; ".join(problems[:5])
        assert doc["schema"][0]["name"] + ".odcs.yaml" == name, "a file is named after its table"
