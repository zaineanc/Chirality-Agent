import json
import pandas as pd
from sqlalchemy import select
from ...db import get_engine, federal_grants, volumes, company_links
from ..common import quality
from ..common.base import PipelineSource
from ..common.bronze import fetch
from ..common.companies import ba_code_index, business_number_index, link
from ..common.silver import text, number, iso_date, business_number, match_key

# Government of Canada proactive disclosure of grants and contributions (1.3M agreements, updated quarterly;
# the full CSV is 2.3 GB, so the datastore API is queried instead). The API has no full-text search on a table
# this size, only exact filters, so it is asked for every name our operators use (Petrinex names, plus the
# GHGRP names of their facilities' reporting companies) in both upper and title case: one POST request.
# Every amendment is its own row and states the agreement's new total (not the change), so silver keeps only the
# latest amendment of each agreement. Open Government Licence – Canada.

API = "https://open.canada.ca/data/api/3/action/datastore_search"
RESOURCE_ID = "1d15a62f-5656-49ad-8c88-f40ce689d831"
SITE = "https://open.canada.ca/data/en/dataset/432527ab-7aac-45b5-81d6-7597107a7013"
RESULTS = "grants_for_operator_names.json"
PAGE = 10_000
FIELDS = ["ref_number", "amendment_number", "amendment_date", "recipient_business_number", "recipient_legal_name",
          "recipient_operating_name", "prog_name_en", "agreement_title_en", "agreement_number", "agreement_value",
          "agreement_start_date", "agreement_end_date", "description_en", "owner_org", "owner_org_title"]


def query_names():
    """Every name to ask the API for, in the spellings it uses: our operators' Petrinex names, and the GHGRP names
    already linked to one of them (not every GHGRP reporter: many are utilities, plants or municipalities)."""
    with get_engine().connect() as conn:
        names = {n for (n,) in conn.execute(select(volumes.c.operator_name).distinct()) if n}
        names |= {n for (n,) in conn.execute(select(company_links.c.published_name).where(
            (company_links.c.source == "ghgrp") & company_links.c.ba_code.isnot(None)))}
    return sorted({v for n in names for v in (n, n.upper(), n.title())})


def is_relevant(department, program):
    """Employment programs (Canada Summer Jobs and the like) are wage subsidies, not technology or emissions
    initiatives."""
    words = f"{department} {program}".lower()
    return not ("employment and social development" in words or "youth" in words or "employment program" in words)


class FederalGrantsSource(PipelineSource):
    key = "federal_grants"
    name = "Federal grants and contributions"
    rules_version = 1

    def fetch(self, previous):
        names = query_names()
        records, offset = [], 0
        while True:
            body = {"resource_id": RESOURCE_ID, "filters": {"recipient_legal_name": names}, "fields": FIELDS,
                    "limit": PAGE, "offset": offset, "sort": "_id asc"}
            page = json.loads(fetch(API, json=body, timeout=300))
            if not page.get("success"):
                raise RuntimeError(f"datastore API error: {page.get('error')}")
            records += page["result"]["records"]
            offset += PAGE
            if offset >= page["result"]["total"]:
                break
        content = json.dumps({"queried_names": names, "records": records}, ensure_ascii=False, sort_keys=True)
        return {RESULTS: (API, content.encode("utf-8"))}

    def to_silver(self, raw):
        records = json.loads(raw[RESULTS])["records"]
        df = pd.DataFrame(records, columns=FIELDS)
        df["amendment"] = number(df.amendment_number).fillna(0)
        df["agreement"] = text(df.agreement_number).fillna(text(df.ref_number))
        df = (df.sort_values(["amendment", "amendment_date"], na_position="first")
              .drop_duplicates(["owner_org", "agreement"], keep="last"))  # the latest amendment of each agreement
        department = text(df.owner_org_title).str.split(" | ", regex=False).str[0]
        program = text(df.prog_name_en)
        grants = pd.DataFrame({
            "agreement_key": df.owner_org.astype(str) + " " + df.agreement.astype(str),
            "department": department, "program": program,
            "title": text(df.agreement_title_en).str[:500],
            "description": text(df.description_en).str[:1000],
            "recipient_legal_name": text(df.recipient_legal_name),
            "recipient_operating_name": text(df.recipient_operating_name),
            "business_number": business_number(df.recipient_business_number),
            "value": number(df.agreement_value),
            "start_date": iso_date(df.agreement_start_date), "end_date": iso_date(df.agreement_end_date),
            "amendment_number": df.amendment.astype(int),
            "ref_number": text(df.ref_number),
            "relevant": [int(is_relevant(d, p)) for d, p in zip(department.fillna(""), program.fillna(""))],
        })
        companies = grants[["recipient_legal_name", "business_number"]].rename(
            columns={"recipient_legal_name": "published_name"}).dropna(subset=["published_name"])
        # GHGRP names are among the queried names, so their links (and business numbers) count here too
        return {federal_grants: grants}, link(companies, {**ba_code_index(), **_ghgrp_name_index()},
                                              by_bn=business_number_index("ghgrp"))

    def checks(self, tables, links):
        grants = tables[federal_grants]
        linked = float(links.ba_code.notna().mean()) if len(links) else 1.0
        return [
            quality.unique(grants, ["agreement_key"]),
            quality.share_filled(grants, "value", 0.95),
            quality.not_negative(grants, "value"),
            quality.at_least(linked, 0.90, "recipients linked to a BA code",
                             "every queried name is an operator or GHGRP name, so nearly all should link"),
        ]


def _ghgrp_name_index():
    """{match key: BA code} from GHGRP's own name links, so a grant to a GHGRP-named subsidiary links the same way."""
    with get_engine().connect() as conn:
        rows = conn.execute(select(company_links.c.published_name, company_links.c.ba_code)
                            .where((company_links.c.source == "ghgrp") & company_links.c.ba_code.isnot(None))).all()
    return {match_key(name): ba for name, ba in rows}
