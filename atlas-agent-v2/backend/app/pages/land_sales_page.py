"""The Land Sales page: Crown P&NG land sales (land_sale_parcels, pipeline/step1_sources/land_sales.py) as sales, months
and buyers.

A sale = a province's parcels with one sale date (Alberta, BC); Saskatchewan's dates are each disposition's issue date,
spread over the days after a sale, so its sales are grouped by month. Sales from FIRST_DAY (Alberta's results start
there; Saskatchewan's list goes back to 1993 but holds only the dispositions still in force, not every sale).
land_sales(province, buyer): the figures (last 12 months up to the latest sale held), the bonus and hectares sold per
month and province, every sale (offered ones first), the buyers of the last 12 months and every buyer's name (the
Operator picker); with a buyer, all of it for that buyer's parcels alone, a joint bid at its share. land_sale(province, key): one
sale's parcels. Read once per load of the land sale sources (~14k rows, no outlines), then a few milliseconds a call."""
import re
import threading

import pandas as pd
from sqlalchemy import select

from ...db import get_engine, land_sale_parcels
from .land_sales import SOURCE_OF, _loaded

FIRST_DAY = "2024-01-01"
YEAR_DAYS = 365
PROVINCE_ORDER = ("AB", "BC", "SK")
BY_MONTH = {"SK"}                 # provinces whose sales are grouped by month (issue dates, not sale dates)
SHARE = re.compile(r"\s*\(([\d.]+)%\)$")
COLUMNS = ("province", "parcel_id", "sale_date", "parcel", "contract_type", "region", "status", "hectares", "bonus",
           "per_ha", "buyer", "rights", "lands", "lat", "lon")

_cache, _lock = {}, threading.Lock()


def _rows():
    """Every parcel without its outline, with its sale key ("YYYY-MM-DD", or "YYYY-MM" for a month-grouped province);
    read again when a land sale source has loaded since."""
    t = land_sale_parcels.c
    with _lock, get_engine().connect() as conn:
        key = tuple(_loaded(conn, p) for p in SOURCE_OF)
        if _cache.get("key") != key:
            rows = conn.execute(select(*[t[c] for c in COLUMNS])).all()
            frame = pd.DataFrame(rows, columns=COLUMNS)
            frame = frame[frame.sale_date.notna() & (frame.sale_date != "")].copy()
            frame["key"] = frame.sale_date
            monthly = frame.province.isin(BY_MONTH)
            frame.loc[monthly, "key"] = frame.loc[monthly, "sale_date"].str[:7]
            for column in ("hectares", "bonus", "per_ha"):
                frame[column] = pd.to_numeric(frame[column], errors="coerce")
            _cache.clear()
            _cache.update(key=key, frame=frame)
        return _cache["frame"]


def buyer_shares(text):
    """[(name, share 0-1)] of a buyer cell: "A (60%); B (40%)" → [("A", 0.6), ("B", 0.4)]; names without a share
    split what the named shares leave equally."""
    parts = [p.strip() for p in (text or "").split(";") if p.strip()]
    named, bare = [], []
    for part in parts:
        match = SHARE.search(part)
        if match:
            named.append((SHARE.sub("", part).strip(), float(match.group(1)) / 100))
        else:
            bare.append(part)
    left = max(0.0, 1.0 - sum(share for _, share in named))
    if bare:
        named += [(name, left / len(bare)) for name in bare]
    return named


def _month_list(first, last):
    out = []
    for period in pd.period_range(first, last, freq="M"):
        out.append(str(period))
    return out


def _per_ha(bonus, hectares):
    if not hectares:
        return None
    return round(bonus / hectares, 2)


def _sale(province, key, group, offered):
    sold = group[group.status == "Sold"]
    hectares = float(sold.hectares.sum())
    if offered:
        hectares = float(group.hectares.sum())
    bonus = float(sold.bonus.fillna(0).sum())
    top = None
    if len(sold):
        totals = {}
        for buyer, amount in zip(sold.buyer, sold.bonus.fillna(0)):
            for name, share in buyer_shares(buyer):
                totals[name] = totals.get(name, 0.0) + amount * share
        if totals:
            top = max(totals, key=totals.get)
    return {"province": province, "key": key, "date": str(group.sale_date.min()), "offered": offered,
            "parcels": int(len(group)), "sold": int(len(sold)), "no_bid": int((group.status == "No bid").sum()),
            "hectares": round(hectares, 1), "bonus": round(bonus), "per_ha": _per_ha(bonus, hectares),
            "top_buyer": top}


def _amount(value):
    """A parcel's hectares or bonus to add up: 0 for a blank (None or NaN; `NaN or 0` is NaN, which JSON can't carry)."""
    if value is None or pd.isna(value):
        return 0.0
    return float(value)


def _buyers(sold):
    """The buyers of the sold parcels given, a joint bid's bonus and hectares split by its shares; largest bonus first."""
    totals = {}
    for row in sold.itertuples():
        for name, share in buyer_shares(row.buyer):
            entry = totals.setdefault(name, {"name": name, "parcels": 0, "hectares": 0.0, "bonus": 0.0, "provinces": set(),
                                             "last": ""})
            entry["parcels"] += 1
            entry["hectares"] += _amount(row.hectares) * share
            entry["bonus"] += _amount(row.bonus) * share
            entry["provinces"].add(row.province)
            entry["last"] = max(entry["last"], row.sale_date)
    out = []
    for entry in totals.values():
        out.append({**entry, "hectares": round(entry["hectares"], 1), "bonus": round(entry["bonus"]),
                    "per_ha": _per_ha(entry["bonus"], entry["hectares"]),
                    "provinces": [p for p in PROVINCE_ORDER if p in entry["provinces"]]})
    out.sort(key=lambda b: (-b["bonus"], b["name"]))
    return out


def _names(held):
    """Every buyer of the sold parcels given, A-Z (a joint bid's partners each)."""
    names = set()
    for cell in held[held.status == "Sold"].buyer:
        for name, _ in buyer_shares(cell):
            names.add(name)
    return sorted(names)


def _bought_by(held, buyer):
    """The sold parcels `buyer` has a share of, their hectares and bonus scaled to that share, filed as its alone."""
    shares = []
    for status, cell in zip(held.status, held.buyer):
        share = 0.0
        if status == "Sold":
            share = sum(s for name, s in buyer_shares(cell) if name == buyer)
        shares.append(share)
    mine = held.assign(share=shares)
    mine = mine[mine.share > 0].copy()
    mine["hectares"] = mine.hectares * mine.share
    mine["bonus"] = mine.bonus * mine.share
    mine["buyer"] = buyer   # already its share: the buyers list and a sale's top buyer must not split it again
    return mine


def land_sales(province=None, buyer=None):
    """The page's data for one province, or every province when None; one buyer's parcels when given (see the
    module's docstring)."""
    frame = _rows()
    provinces = [p for p in PROVINCE_ORDER if (frame.province == p).any()]
    if province:
        frame = frame[frame.province == province]
    held = frame[(frame.status != "Offered") & (frame.sale_date >= FIRST_DAY)]
    offered = frame[frame.status == "Offered"]
    names = _names(held)
    if buyer:
        held = _bought_by(held, buyer)
        offered = offered.iloc[0:0]   # an offered parcel has no buyer yet
    out = {"provinces": provinces, "names": names, "months": [], "monthly": [], "sales": [], "buyers": [],
           "figures": None}
    if not len(held) and not len(offered):
        return out

    sales = []
    for (p, key), group in offered.groupby(["province", "key"]):
        sales.append(_sale(p, key, group, True))
    sales.sort(key=lambda x: x["date"])
    past = []
    for (p, key), group in held.groupby(["province", "key"]):
        past.append(_sale(p, key, group, False))
    past.sort(key=lambda x: x["date"], reverse=True)
    out["sales"] = sales + past

    sold = held[held.status == "Sold"]
    figures = {"next": None}
    if sales:
        figures["next"] = {"date": sales[0]["date"], "province": sales[0]["province"], "parcels": sales[0]["parcels"]}
    if len(held):
        latest = held.sale_date.max()
        start = (pd.Timestamp(latest) - pd.Timedelta(days=YEAR_DAYS)).strftime("%Y-%m-%d")
        year = sold[sold.sale_date > start]
        bonus, hectares = float(year.bonus.fillna(0).sum()), float(year.hectares.fillna(0).sum())
        figures.update(latest=latest, start=start, parcels=int(len(year)), hectares=round(hectares, 1),
                       bonus=round(bonus), per_ha=_per_ha(bonus, hectares))
        out["buyers"] = _buyers(year)

        months = _month_list(FIRST_DAY[:7], latest[:7])
        out["months"] = months
        sold_month = sold.assign(month=sold.sale_date.str[:7])
        for p in [x for x in PROVINCE_ORDER if (sold_month.province == x).any()]:
            part = sold_month[sold_month.province == p].groupby("month")
            bonus_by = part.bonus.sum().reindex(months, fill_value=0.0).fillna(0.0)
            ha_by = part.hectares.sum().reindex(months, fill_value=0.0).fillna(0.0)
            out["monthly"].append({"province": p, "bonus": [round(v) for v in bonus_by],
                                   "hectares": [round(v, 1) for v in ha_by]})
    out["figures"] = figures
    return out


def land_sale(province, key):
    """One sale's parcels (largest bonus first, then the parcel's own number), or None when there is no such sale."""
    frame = _rows()
    group = frame[(frame.province == province) & (frame.key == key)]
    if not len(group):
        return None
    offered = bool((group.status == "Offered").all())
    group = group.sort_values(["bonus", "parcel"], ascending=[False, True], na_position="last")
    parcels = []
    for row in group.itertuples():
        parcels.append({
            "id": f"{row.province}|{row.parcel_id}", "parcel": row.parcel, "status": row.status,
            "contract": row.contract_type, "region": row.region, "hectares": _plain(row.hectares),
            "bonus": _plain(row.bonus), "per_ha": _plain(row.per_ha), "buyer": row.buyer, "rights": row.rights,
            "lands": row.lands, "lat": _plain(row.lat), "lon": _plain(row.lon)})
    return {**_sale(province, key, group, offered), "parcels_list": parcels}


def _plain(value):
    """A number for JSON: None for a blank (NaN)."""
    if value is None or pd.isna(value):
        return None
    return float(value)
