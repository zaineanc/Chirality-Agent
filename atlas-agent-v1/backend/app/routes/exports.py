# Downloads: the summaries as the last update built them, the export files (the Exports page) and the
# monthly series.
from fastapi import APIRouter, HTTPException, Response

router = APIRouter()


def _export(kind, targets_only=False):
    """A summary table as a CSV download, exactly as the last update built it (never rebuilt here, so it can't
    clash with a running update; the update replaces the tables in one transaction). `targets_only`: just the
    rows for the target list."""
    from ...pipeline.step4_summaries.operator_summary import summary_record, stored_summary, summary_csv, target_summaries
    from ...core.targets import load_target_operators
    record = summary_record(kind)
    if not record:
        raise HTTPException(status_code=404, detail="The operator summary hasn't been built yet: run 'Update data' first.")
    if targets_only:
        targets = load_target_operators()
        if not targets:
            raise HTTPException(status_code=404, detail="No target list: add business_context/target_operators.csv.")
        summaries = target_summaries(targets)  # (operator summary, company summary)
        if kind == "operator":
            df = summaries[0]
        else:
            df = summaries[1]
        kind = f"target_{kind}"
    else:
        df = stored_summary(kind)
    filename = f"{kind}_summary_{record['built_at'][:10].replace('-', '')}.csv"
    return Response(summary_csv(df), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/export/operator_summary")
def export_operator_summary():
    """One row per BA code."""
    return _export("operator")


@router.get("/export/company_summary")
def export_company_summary():
    """One row per company group (confirmed links in reference/company_review.csv)."""
    return _export("company")


@router.get("/export/target_operator_summary")
def export_target_operator_summary():
    """The operator summary's rows for the target list, in its order."""
    return _export("operator", targets_only=True)


@router.get("/export/target_company_summary")
def export_target_company_summary():
    """The company groups holding the target list's operators."""
    return _export("company", targets_only=True)


@router.get("/exports")
def exports_index():
    """The Exports page's list: every export built at the last update, with its rows, size, build time and columns."""
    from ...pipeline.step6_exports.exports import read_manifest
    index = read_manifest()
    if not index:
        raise HTTPException(status_code=404, detail="No exports yet: run 'Update data' (or menu 5) to build them.")
    return index


@router.get("/exports/{key}.parquet")
def exports_parquet(key: str):
    """A large export's Parquet file as built at the last update."""
    from fastapi.responses import FileResponse
    from ...pipeline.step6_exports.exports import export_file, read_manifest
    path = export_file(key, fmt="parquet")
    if not path:
        raise HTTPException(status_code=404, detail=f"No Parquet file for {key!r}.")
    built = (read_manifest() or {}).get("exports", {}).get(key, {}).get("built_at", "")[:10].replace("-", "")
    return FileResponse(path, media_type="application/vnd.apache.parquet",
                        headers={"Content-Disposition": f'attachment; filename="{key}_{built}.parquet"'})


@router.get("/exports/{key}")
def exports_file(key: str):
    """One export's file as built at the last update, streamed as stored (gzipped; the browser saves a plain .csv)."""
    from fastapi.responses import FileResponse
    from ...pipeline.step6_exports.exports import export_file, read_manifest
    path = export_file(key)
    if not path:
        raise HTTPException(status_code=404, detail=f"No {key!r} export: run 'Update data' (or menu 5) to build it.")
    built = (read_manifest() or {}).get("exports", {}).get(key, {}).get("built_at", "")[:10].replace("-", "")
    return FileResponse(path, media_type="text/csv; charset=utf-8",
                        headers={"Content-Encoding": "gzip",
                                 "Content-Disposition": f'attachment; filename="{key}_{built}.csv"'})


@router.get("/export/operator_monthly")
def export_operator_monthly():
    """Every operator's monthly series as one CSV (one row per BA code × month, with the keys that join it to the other
    data), computed from the stored data, read-only."""
    from datetime import date
    from ...pipeline.step5_monthly.monthly import compute_operator_monthly
    from ...pipeline.step4_summaries.operator_summary import summary_csv
    return Response(summary_csv(compute_operator_monthly()), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="operators_monthly_{date.today():%Y%m%d}.csv"'})


@router.get("/export/target_monthly")
def export_target_monthly(target: str | None = None):
    """Monthly series for time-series analysis (computed from the stored data, read-only), as a zip: one target's
    monthly.csv, by_facility_type.csv and by_area.csv, or without `target` a folder per target plus all_targets_*.csv."""
    from datetime import date
    from ...pipeline.step5_monthly.monthly import monthly_zip, _slug
    from ...core.targets import load_target_operators
    targets = load_target_operators()
    if not targets:
        raise HTTPException(status_code=404, detail="No target list: add business_context/target_operators.csv.")
    stamp = f"{date.today():%Y%m%d}"
    if target is None:
        return Response(monthly_zip(targets), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="target_monthly_{stamp}.zip"'})
    chosen = [t for t in targets if t["name"] == target]
    if not chosen:
        raise HTTPException(status_code=404, detail=f"{target!r} isn't on the target list.")
    return Response(monthly_zip(chosen, single=True), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="monthly_{_slug(target)}_{stamp}.zip"'})
