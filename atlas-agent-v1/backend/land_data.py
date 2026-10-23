import json
import threading
from datetime import date, timedelta
import numpy as np
import pandas as pd
from sqlalchemy import select
from .db import (get_engine, loads, bc_titles, bc_title_owners, bc_title_tracts, bc_title_rights, bc_title_wells,
                 bc_title_shapes, bc_well_locations, company_links)
from .incident_log import _group_names

# BC land (Crown petroleum and natural gas titles, from the tenure registry; source bc_tenure) for the Home map: the land
# layer (active titles' land as GeoJSON: filled boxes and their outline, each title's main holder), a title's details,
# and the land inside a selection. Read once and kept until bc_tenure or the company groups load again. No heavy imports.

KEY_SOURCES = ("bc_tenure", "companies")
# The registry's expiry_date is filled only once a title has ended; an active title's first term ends on
# initial_expiry_date (most active titles are past it and continue). "Expiring" = first term ends within EXPIRING_DAYS.
EXPIRING_DAYS = 365
TOP_HOLDERS = 10
SPLIT_HOLDERS = 6       # holders named in a title's hover split (the rest as "+N more")
_cache, _lock = {}, threading.Lock()


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if value is pd.NA or value is pd.NaT or (isinstance(value, float) and value != value):
        return None
    return value


def _build(conn):
    titles = pd.read_sql(select(bc_titles).where(bc_titles.c.status == "A"), conn)
    shapes = pd.read_sql(select(bc_title_shapes), conn)
    owners = pd.read_sql(select(bc_title_owners), conn)
    owners = owners[owners.title_id.isin(titles.title_id)]
    cl = company_links.c
    links = pd.read_sql(select(cl.published_name, cl.ba_code).where((cl.source == "bc_tenure") & cl.ba_code.isnot(None)), conn)
    code_of = dict(zip(links.published_name, links.ba_code))
    owners["ba_code"] = owners.client_name.map(code_of)
    groups = _group_names(conn)
    owners["group"] = owners.ba_code.map(groups)
    # the main holder: the largest share (ties: the first listed); its key is its BA code when linked, else its client code
    main = owners.sort_values(["title_id", "share"], ascending=[True, False]).drop_duplicates("title_id")
    main = main.assign(holder=main.ba_code.fillna(main.client_code), holder_name=main.group.fillna(main.client_name))
    wells = pd.read_sql(select(bc_title_wells), conn)
    well_counts = wells.groupby("title_id").size()
    titles = (titles.merge(shapes, on="title_id", how="left")
              .merge(main[["title_id", "holder", "holder_name"]], on="title_id", how="left"))
    titles["holders"] = titles.title_id.map(owners.groupby("title_id").size()).fillna(0).astype(int)
    titles["split"] = titles.title_id.map(_splits(owners))
    titles["wells"] = titles.title_id.map(well_counts).fillna(0).astype(int)
    titles["box_list"] = [json.loads(b) if isinstance(b, str) else [] for b in titles.boxes]
    # every box centre with its title's row, for selections
    rows, lon, lat = [], [], []
    for i, boxes in enumerate(titles.box_list):
        for w, s, e, n in boxes:
            rows.append(i)
            lon.append((w + e) / 2)
            lat.append((s + n) / 2)
    return {"titles": titles, "owners": owners, "wells": wells,
            "centres": {"row": np.array(rows, dtype=int), "lon": np.array(lon), "lat": np.array(lat)}}


def _pct(share):
    return f"{round(float(share), 1):g}%" if share == share and share is not None else "share not given"


def _splits(owners):
    """{title: "HOLDER A 60% · HOLDER B 40%"}: every holder (its company group's name when linked, else the registry's
    name) with its share, largest first; past SPLIT_HOLDERS the rest as "+N more"."""
    named = owners.assign(name=owners.group.fillna(owners.client_name).fillna(owners.client_code))
    out = {}
    for title_id, rows in named.sort_values(["title_id", "share"], ascending=[True, False]).groupby("title_id", sort=False):
        parts = [f"{r.name} {_pct(r.share)}" for r in rows.head(SPLIT_HOLDERS).itertuples()]
        if len(rows) > SPLIT_HOLDERS:
            parts.append(f"+{len(rows) - SPLIT_HOLDERS} more")
        out[title_id] = " · ".join(parts)
    return out


def _data():
    with get_engine().connect() as conn:
        key = tuple(conn.execute(select(loads.c.source, loads.c.loaded_at).where(loads.c.source.in_(KEY_SOURCES))
                                 .order_by(loads.c.source, loads.c.unit)).all())
        with _lock:
            if _cache.get("key") != key:
                _cache.clear()
                _cache.update(_build(conn), key=key)
            return _cache


def _held_by(d, codes):
    """The active titles any of whose holders links to one of `codes` (None = every title)."""
    titles = d["titles"]
    if codes is None:
        return titles
    held = set(d["owners"][d["owners"].ba_code.isin(codes)].title_id)
    return titles[titles.title_id.isin(held)]


def land(codes=None):
    """The land layer as GeoJSON: per active title a MultiPolygon (its boxes; properties id, holder, holder_name, type,
    term_ends = the first term's end, area_ha, holders, wells) and a MultiLineString (its outline; id, holder, line=1). Every title, or those held
    (in any share) by `codes`. Kept with the data until it changes."""
    d = _data()
    layer_key = ("land", None if codes is None else tuple(sorted(codes)))
    if layer_key not in d:
        d[layer_key] = _land(d, codes)
    return d[layer_key]


def _land(d, codes):
    # filtered to a company group: every title is shown as the group's (one key, its name, its combined share), not
    # as the partner with the largest share
    mine = {}
    if codes is not None:
        own = d["owners"][d["owners"].ba_code.isin(codes)].sort_values("share", ascending=False)
        key = sorted(codes)[0]
        for title_id, rows in own.groupby("title_id", sort=False):
            first = rows.iloc[0]
            name = first.group if isinstance(first.group, str) else first.client_name
            mine[title_id] = (key, name, float(rows.share.fillna(0).sum()))
    features = []
    for r in _held_by(d, codes).itertuples():
        if not r.box_list:
            continue
        holder, holder_name, share = mine.get(r.title_id, (r.holder, r.holder_name, None))
        props = {"id": int(r.title_id), "holder": holder, "holder_name": holder_name, "type": r.title_type,
                 "term_ends": r.initial_expiry_date, "area_ha": r.area_ha, "holders": int(r.holders), "wells": int(r.wells),
                 "split": r.split if isinstance(r.split, str) else None}
        if share is not None:
            props["share"] = share
        features.append({"type": "Feature", "properties": props, "geometry": {
            "type": "MultiPolygon", "coordinates": [[[[w, s], [e, s], [e, n], [w, n], [w, s]]] for w, s, e, n in r.box_list]}})
        if isinstance(r.outline, str):
            features.append({"type": "Feature", "properties": {"id": int(r.title_id), "holder": holder, "line": 1},
                             "geometry": {"type": "MultiLineString", "coordinates": json.loads(r.outline)}})
    return _plain({"type": "FeatureCollection", "features": features})


def title_detail(title_id):
    """One title's details: its terms, holders (share, linked BA code and company group), tract locations, rights by
    zone, and its wells (with their names and status where the map has them); None if unknown."""
    try:
        title_id = int(title_id)
    except (TypeError, ValueError):
        return None
    d = _data()
    rows = d["titles"][d["titles"].title_id == title_id]
    with get_engine().connect() as conn:
        if rows.empty:  # a cancelled title: its terms only
            row = conn.execute(select(bc_titles).where(bc_titles.c.title_id == title_id)).mappings().first()
            if not row:
                return None
            r = pd.Series(dict(row))
        else:
            r = rows.iloc[0]
        tracts = pd.read_sql(select(bc_title_tracts).where(bc_title_tracts.c.title_id == title_id)
                             .order_by(bc_title_tracts.c.tract_number, bc_title_tracts.c.row_number), conn)
        rights = pd.read_sql(select(bc_title_rights).where(bc_title_rights.c.title_id == title_id)
                             .order_by(bc_title_rights.c.tract_number, bc_title_rights.c.right_order), conn)
        wa = [w for (w,) in conn.execute(select(bc_title_wells.c.wa_num).where(bc_title_wells.c.title_id == title_id))]
        names = dict(conn.execute(select(bc_well_locations.c.wa_num, bc_well_locations.c.well_name)
                                  .where(bc_well_locations.c.wa_num.in_(wa))).all()) if wa else {}
        owners = pd.read_sql(select(bc_title_owners).where(bc_title_owners.c.title_id == title_id), conn)
    o = d["owners"].set_index(["title_id", "client_code"])
    holders = [{"name": x.client_name or x.client_code, "client_code": x.client_code, "share": x.share,
                "ba_code": o.ba_code.get((title_id, x.client_code)), "group": o.group.get((title_id, x.client_code))}
               for x in owners.sort_values("share", ascending=False).itertuples()]
    return _plain({
        "kind": "title", "id": title_id, "province": "BC", "type": r.get("title_type"), "status": r.get("status"),
        "issue_date": r.get("issue_date"), "effective_date": r.get("effective_date"), "term": r.get("term"),
        "term_ends": r.get("initial_expiry_date"), "ended": r.get("expiry_date"), "area_ha": r.get("area_ha"), "bonus_paid": r.get("bonus_paid"),
        "dollar_per_ha": r.get("dollar_per_ha"), "lat": r.get("latitude"), "lon": r.get("longitude"),
        "fractional": r.get("fractional"),
        "holders": holders,
        "tracts": [{"tract": int(x.tract_number), "system": x.land_system, "where": x.high_desc, "cells": x.low_desc}
                   for x in tracts.itertuples()],
        "rights": [{"tract": int(x.tract_number), "include": x.include != "E", "right": x.right_code,
                    "zone": x.description} for x in rights.itertuples()],
        "wells": [{"id": w, "name": names.get(w)} for w in sorted(wa)]})


def land_selection(shapes, codes=None, today=None):
    """The active titles with land inside any of `shapes` (a box centre inside; each title once), of every holder or
    those held by `codes`: count, hectares, hectares per holder (each holder's share of each title), titles expiring
    whose first term ends within EXPIRING_DAYS and titles with no wells."""
    from .map_data import inside
    d = _data()
    titles, c = d["titles"], d["centres"]
    picked = np.zeros(len(titles), dtype=bool)
    if shapes and len(c["row"]):
        hit = np.logical_or.reduce([inside(c["lon"], c["lat"], s) for s in shapes])
        picked[np.unique(c["row"][hit])] = True
    if codes is not None:
        picked &= titles.title_id.isin(set(d["owners"][d["owners"].ba_code.isin(codes)].title_id)).values
    chosen = titles[picked]
    today = today or date.today()
    soon = (today + timedelta(days=EXPIRING_DAYS)).isoformat()
    held = d["owners"][d["owners"].title_id.isin(chosen.title_id)].merge(chosen[["title_id", "area_ha"]], on="title_id")
    held = held.assign(ha=held.area_ha.fillna(0) * held.share.fillna(0) / 100,
                       name=held.group.fillna(held.client_name).fillna(held.client_code))
    by_holder = held.groupby("name").ha.sum().sort_values(ascending=False)
    total = float(chosen.area_ha.fillna(0).sum())
    return _plain({
        "titles": int(len(chosen)), "area_ha": round(total, 1),
        "expiring": int(chosen.initial_expiry_date.between(today.isoformat(), soon).sum()),
        "no_wells": int((chosen.wells == 0).sum()),
        "holders": [[name, round(float(ha), 1), round(float(ha / total), 4) if total else 0.0]
                    for name, ha in by_holder.head(TOP_HOLDERS).items() if ha > 0],
        "more_holders": max(0, int((by_holder > 0).sum()) - TOP_HOLDERS)})
