# Companies (pipeline step 2): company groups, their identifiers and published names linked to
# BA codes.
from sqlalchemy import Table, Column, String, Integer, Index, PrimaryKeyConstraint
from .metadata import metadata

# Company names as each name-keyed source publishes them, linked to a BA code where a rule finds one. The
# seed of the companies table (roadmap step 2); only exact rules, never guesses.
company_links = Table(
    "company_links", metadata,
    # a generated key: one published name can have several rows (with and without a business number)
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("source", String(50), nullable=False),
    Column("published_name", String(300), nullable=False),
    Column("business_number", String(9)),            # CRA BN, 9 digits, where the source has one
    Column("ba_code", String(10)),                   # None: no rule found a BA code
    Column("method", String(30)),                    # "name", "business number"
    Index("ix_company_links_ba", "ba_code"),
)

# Companies (backend/pipeline/common/companies.py): our own company ID, so one company can have several BA codes, names and
# Business Numbers, and a parent (a subsidiary, or the buyer of a merged company). Rebuilt on every update from the
# data plus the hand-checked links in reference/company_review.csv (only rows marked "confirmed" are applied).
companies = Table(
    "companies", metadata,
    Column("company_id", String(20), primary_key=True),   # "CO-" + its main BA code, stable across rebuilds
    Column("name", String(300), nullable=False),
    Column("main_ba_code", String(10)),
    Column("parent_company_id", String(20)),              # direct parent (confirmed links only), or None
    Column("group_company_id", String(20), nullable=False),  # top of the parent chain; itself if no parent
    Column("relation", String(20)),                       # to the parent: subsidiary or successor
    Column("since", String(10)),                          # a successor's merger date, where known
)

company_identifiers = Table(
    "company_identifiers", metadata,
    Column("company_id", String(20), nullable=False),
    Column("id_type", String(20), nullable=False),        # ba_code, business_number, name
    Column("value", String(300), nullable=False),
    Column("source", String(50), nullable=False),         # petrinex, ghgrp, federal_grants, review
    Column("method", String(30)),                         # self, name, business number, confirmed
    PrimaryKeyConstraint("company_id", "id_type", "value", "source"),
    Index("ix_company_identifiers_value", "id_type", "value"),
    Index("ix_company_identifiers_company", "company_id"),
)
