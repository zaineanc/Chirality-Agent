import numpy as np
from . import map_data

# The Operators page's Outlook view: where the production of the wells an operator holds today (the map's licensee,
# through the company group's codes, as everywhere else in Atlas) is heading, from each well's own decline.
#
# How: every well still producing in the last REQUIRED_RECENT reported months gets an exponential decline fitted to its
# last FIT_MONTHS months of rate (a straight line through log(boe/d), months with no production left out). A well with
# under MIN_POINTS producing months there can't be fitted on its own and takes the median decline of the group's young
# fitted wells (first production within YOUNG_MONTHS), else of all its fitted wells. Each well then declines from its
# average rate over the last REQUIRED_RECENT months for HORIZON months; the operator's outlook is the sum.
# The range: every well at the 90th / 10th percentile of its own fitted decline (its slope ± Z_10 standard errors),
# so P90 (low) and P10 (high) are the oil-and-gas reserves convention. Wells are moved together, not independently,
# which keeps the range honest for a whole portfolio declining faster or slower than its fit.
# New wells, reactivations and acquisitions are not in it: existing wells only.
# Each province declines from its own last reported month (the regulators report with different lags); "All" adds the
# provinces month by month, with a province's actual months used where it has them. Read-only, from the map cache.

FIT_MONTHS = 12          # months of history each fit uses
MIN_POINTS = 6           # producing months a well needs in them to be fitted on its own
REQUIRED_RECENT = 3      # a well must have produced in one of the last 3 reported months to be forecast
YOUNG_MONTHS = 36        # "young" wells: first production within 3 years of the last month
HORIZON = 24             # months forecast after the latest reported month of any province
D_MIN = 0.002            # nominal decline per month, at least ~2.4 %/yr ...
D_MAX = 0.15             # ... and at most ~85 %/yr
Z_10 = 1.2816            # the normal distribution's 10th / 90th percentile
# The range is at least ±MIN_SPREAD of P50 per month ahead (±18 % a year out). The fits' own uncertainty alone was too
# narrow: a backtest on the DB copy (2026-12-04; fits made 12 and 18 months before the last month, 12 operators, their
# wells producing then) put the next 12 months' P50 within ±5 % of what happened for the large portfolios but -19 % to
# +25 % off for some with a few hundred wells, and those months fell inside P90-P10 under half the time.
MIN_SPREAD = 0.015


def _next_months(last, count):
    """The `count` months after "YYYY-MM" `last`, as "YYYY-MM"."""
    year, month = int(last[:4]), int(last[5:7])
    out = []
    for _ in range(count):
        month += 1
        if month > 12:
            month = 1
            year += 1
        out.append(f"{year:04d}-{month:02d}")
    return out


def _days_in(month):
    """Calendar days of "YYYY-MM"."""
    year, mon = int(month[:4]), int(month[5:7])
    if mon == 12:
        return 31
    return int((np.datetime64(f"{year:04d}-{mon + 1:02d}-01") - np.datetime64(f"{year:04d}-{mon:02d}-01")).astype(int))


def fit_declines(rates):
    """wells × FIT_MONTHS rates (boe/d, the last column = the last reported month; 0 = no production) → per well
    (rate at the last month, decline per month, its standard error, points used), from a least-squares line through
    log(rate) over the producing months. Wells with under 2 producing months get NaN everywhere; the caller decides."""
    rates = np.asarray(rates, dtype=np.float64)
    n_wells, width = rates.shape
    t = np.arange(width, dtype=np.float64)
    ok = rates > 0
    y = np.where(ok, np.log(np.where(ok, rates, 1.0)), 0.0)
    n = ok.sum(axis=1).astype(np.float64)
    tt = np.where(ok, t, 0.0)
    sum_t, sum_y = tt.sum(axis=1), y.sum(axis=1)
    sum_tt, sum_ty = (tt * tt).sum(axis=1), (tt * y).sum(axis=1)
    spread = n * sum_tt - sum_t ** 2
    with np.errstate(divide="ignore", invalid="ignore"):
        slope = (n * sum_ty - sum_t * sum_y) / spread
        intercept = (sum_y - slope * sum_t) / n
        fitted = intercept[:, None] + slope[:, None] * t
        residual = np.where(ok, y - fitted, 0.0)
        variance = (residual ** 2).sum(axis=1) / (n - 2)
        t_spread = sum_tt - sum_t ** 2 / n            # Σ (t - mean t)² over the producing months
        se = np.sqrt(variance / t_spread)
        start = np.exp(intercept + slope * (width - 1))
    bad = (n < 2) | ~np.isfinite(slope)
    slope[bad] = np.nan
    start[bad] = np.nan
    se[bad | (n < 3)] = np.nan
    return start, -slope, se, n.astype(np.int64)


def _clamp(decline):
    return np.clip(decline, D_MIN, D_MAX)


def _province_outlook(d, rows, last, end_months):
    """One province's wells (matrix rows): their actual boe per month up to column `last`, and P90 / P50 / P10 boe per
    month for `end_months` (the months after `last`), plus figures about the fit."""
    m, days, months = d["matrix"], d["days"], d["months"]
    first_col = max(0, last - FIT_MONTHS + 1)
    window = m[rows, first_col:last + 1].astype(np.float64) / days[first_col:last + 1]
    if window.shape[1] < FIT_MONTHS:  # fewer months in the data than a fit uses: pad the front with "no production"
        window = np.hstack([np.zeros((len(rows), FIT_MONTHS - window.shape[1])), window])
    recent = (window[:, -REQUIRED_RECENT:] > 0).any(axis=1)
    rows, window = rows[recent], window[recent]

    start, decline, se, points = fit_declines(window)
    fitted = points >= MIN_POINTS
    # first producing month (a column of the data) of each well, to tell young wells from old
    producing = m[rows, :last + 1] > 0
    first = np.where(producing.any(axis=1), producing.argmax(axis=1), last)
    young = (last - first) < YOUNG_MONTHS

    pool = fitted & young
    if pool.sum() < 5:
        pool = fitted
    typical_d, typical_se = 0.05, 0.02         # no fitted wells at all: a plain 5 %/month with a wide range
    if pool.any():
        typical_d = float(np.median(_clamp(decline[pool])))
        good_se = se[pool & np.isfinite(se)]
        if len(good_se):
            typical_se = float(np.median(good_se))
    # Every well declines from its actual average rate over the last REQUIRED_RECENT months (downtime included), not
    # from its fitted line's end: low partial months bend a log fit, and on the DB copy the fitted ends added up to
    # ~15 % more than the wells produced. Wells too new (or too erratic) to fit alone: the mean of their producing
    # months (they came on part-way through) and the typical decline.
    recent_rates = window[:, -REQUIRED_RECENT:]
    start = recent_rates.mean(axis=1)
    alone = ~fitted
    recent_count = np.maximum((recent_rates[alone] > 0).sum(axis=1), 1)
    start[alone] = recent_rates[alone].sum(axis=1) / recent_count
    decline[alone] = typical_d
    se[alone] = typical_se
    se[~np.isfinite(se)] = typical_se

    h = np.arange(1, len(end_months) + 1, dtype=np.float64)
    month_days = np.array([_days_in(mo) for mo in end_months], dtype=np.float64)
    out = {}
    for name, d_well in (("p90", decline + Z_10 * se), ("p50", decline), ("p10", decline - Z_10 * se)):
        rate = start[:, None] * np.exp(-_clamp(d_well)[:, None] * h)
        out[name] = rate.sum(axis=0) * month_days
    out["p90"] = np.minimum(out["p90"], out["p50"] * (1 - MIN_SPREAD * h))
    out["p10"] = np.maximum(out["p10"], out["p50"] * (1 + MIN_SPREAD * h))
    total = float(np.nansum(start))
    annual = None
    if total > 0:  # the production-weighted decline, as an effective yearly rate
        monthly = float(np.nansum(start * _clamp(decline)) / total)
        annual = 1 - float(np.exp(-12 * monthly))
    out["figures"] = {"wells": int(len(rows)), "fitted": int(fitted.sum()), "typical": int(alone.sum()),
                      "decline": annual, "last": months[last]}
    return out


NEW_WINDOW = 12          # "new" wells: first production in the last 12 reported months (the pace and first-year output)
CURVE_VINTAGES = 36      # the new-well curve averages wells that came on in the last 3 years ...
CURVE_MIN_WELLS = 5      # ... at each month on production that at least 5 of them have reached


def new_wells(d, rows, last):
    """The new-well side of the outlook for matrix `rows` up to column `last`: {"pace": wells a month that first
    produced in the last NEW_WINDOW months, "wells_12": how many, "new_rate" / "base_rate": boe/d in the last month
    from those wells / from the rest, "curve": a new well's average boe/d in its 1st, 2nd ... HORIZON-th calendar month
    on production (downtime included, the first month usually partial), "curve_wells", "producing": wells with output
    in the last month}. Wells whose first month is the
    data's first month (2022-01) may be older and are left out of the curve and the pace. The curve past the months
    enough wells have reached carries on at the decline of its last 6 months; no curve under CURVE_MIN_WELLS wells."""
    m, days = d["matrix"], d["days"]
    out = {"pace": 0.0, "wells_12": 0, "new_rate": 0.0, "base_rate": 0.0, "curve": None, "curve_wells": 0,
           "producing": 0}
    if not len(rows):
        return out
    history = m[rows, :last + 1].astype(np.float64)
    producing = history > 0
    has = producing.any(axis=1)
    first = np.where(has, producing.argmax(axis=1), -1)
    started = has & (first >= 1)
    recent = started & (first > last - NEW_WINDOW)
    rate_now = history[:, last] / days[last]
    out["wells_12"] = int(recent.sum())
    out["pace"] = out["wells_12"] / NEW_WINDOW
    out["new_rate"] = float(rate_now[recent].sum())
    out["base_rate"] = float(rate_now[~recent].sum())
    out["producing"] = int((history[:, last] > 0).sum())   # wells with output in the last month (boe/d per well)

    vintage = np.flatnonzero(started & (first > last - CURVE_VINTAGES))
    out["curve_wells"] = int(len(vintage))
    if len(vintage) < CURVE_MIN_WELLS:
        return out
    ages = last - first[vintage] + 1          # calendar months each well has been on (the last month included)
    curve = []
    for age in range(HORIZON):
        reached = vintage[ages > age]
        if len(reached) < CURVE_MIN_WELLS:
            break
        cols = first[reached] + age
        curve.append(float(np.mean(history[reached, cols] / days[cols])))
    if len(curve) < 3:
        return out
    tail = np.array(curve[-6:])
    decline = D_MAX
    if (tail > 0).all() and len(tail) >= 2:
        decline = float(_clamp(-np.polyfit(np.arange(len(tail)), np.log(tail), 1)[0]))
    while len(curve) < HORIZON:
        curve.append(curve[-1] * float(np.exp(-decline)))
    out["curve"] = [round(v, 2) for v in curve]
    return out


def _last_reported(d, province):
    """The last month (a column) in which the province's wells, all operators, reported production; -1 if none."""
    w = d["wells"]
    rows = w.prow.values[(w.province.values == province) & (w.prow.values >= 0)]
    if not len(rows) or not d["months"]:
        return -1
    reported = np.flatnonzero(d["matrix"][rows].sum(axis=0) > 0)
    if not len(reported):
        return -1
    return int(reported[-1])


def _plain(values):
    out = []
    for v in values:
        if v is None or v != v:
            out.append(None)
        else:
            out.append(round(float(v), 1))
    return out


def operator_outlook(codes):
    """{"months", "days", "scopes": {"All" | province: {"actual", "p90", "p50", "p10" (boe per month, None where not
    applicable), "figures"}}}: the outlook of the wells `codes` hold today, per province they hold producing wells in,
    and all of them together."""
    d = map_data._data()
    w, months = d["wells"], list(d["months"])
    if not months:
        return {"months": [], "days": [], "scopes": {}}
    held = w[w.operator.isin(list(codes)) & (w.prow.values >= 0)]
    provinces = sorted(set(held.province.values))
    lasts = {p: _last_reported(d, p) for p in provinces}
    lasts = {p: col for p, col in lasts.items() if col >= 0}
    if not lasts:
        return {"months": [], "days": [], "scopes": {}}
    newest = max(lasts.values())
    axis = months[:newest + 1] + _next_months(months[newest], HORIZON)
    days = [_days_in(mo) for mo in axis]
    size = len(axis)

    scopes = {}
    parts = []
    for province, last in lasts.items():
        rows = held.prow.values[held.province.values == province].astype(np.int64)
        result = _province_outlook(d, rows, last, axis[last + 1:])
        actual = np.full(size, np.nan)
        actual[:last + 1] = m_sum(d, rows, last)
        lines = {"actual": actual}
        for name in ("p90", "p50", "p10"):
            line = np.full(size, np.nan)
            line[last + 1:] = result[name]
            line[last] = actual[last]       # the forecast starts from the last actual month, so the lines join
            lines[name] = line
        parts.append((last, lines))
        if result["figures"]["wells"]:
            scopes[province] = _scope(lines, result["figures"], axis, last)
            scopes[province]["new"] = new_wells(d, rows, last)

    if len(scopes) > 1:
        first_last = min(lasts.values())
        actual = np.full(size, np.nan)
        actual[:first_last + 1] = sum(lines["actual"][:first_last + 1] for _, lines in parts)
        lines_all = {"actual": actual}
        for name in ("p90", "p50", "p10"):
            line = np.full(size, np.nan)
            for col in range(first_last, size):
                total = 0.0
                for last, lines in parts:
                    if col <= last:
                        total += lines["actual"][col]
                    else:
                        total += lines[name][col]
                line[col] = total
            lines_all[name] = line
        figures = {"wells": sum(scopes[p]["figures"]["wells"] for p in scopes),
                   "fitted": sum(scopes[p]["figures"]["fitted"] for p in scopes),
                   "typical": sum(scopes[p]["figures"]["typical"] for p in scopes),
                   "decline": _weighted_decline(scopes), "last": months[first_last]}
        scopes["All"] = _scope(lines_all, figures, axis, first_last)
        every_row = held.prow.values[held.province.isin(list(lasts)).values].astype(np.int64)
        scopes["All"]["new"] = new_wells(d, every_row, first_last)
    elif len(scopes) == 1:
        scopes["All"] = next(iter(scopes.values()))
    return {"months": axis, "days": days, "scopes": scopes, "horizon": HORIZON}


def m_sum(d, rows, last):
    """The rows' boe per month up to column `last`."""
    if not len(rows):
        return np.zeros(last + 1)
    return d["matrix"][rows, :last + 1].sum(axis=0, dtype=np.float64)


def _weighted_decline(scopes):
    """The provinces' yearly declines weighted by their last month's production."""
    total, weighted = 0.0, 0.0
    for scope in scopes.values():
        decline, base = scope["figures"]["decline"], scope["figures"]["base"]
        if decline is None or not base:
            continue
        total += base
        weighted += base * decline
    if not total:
        return None
    return weighted / total


def _scope(lines, figures, axis, last):
    """A scope's lines as JSON, with its next-12-month and last-12-month figures (boe per day, averaged over the
    months' days)."""
    days = np.array([_days_in(mo) for mo in axis], dtype=np.float64)
    ahead = slice(last + 1, last + 13)
    behind = slice(max(0, last - 11), last + 1)
    figures = dict(figures)
    figures["base"] = float(lines["actual"][last] / days[last])
    figures["last_12"] = float(np.nansum(lines["actual"][behind]) / days[behind].sum())
    for name in ("p90", "p50", "p10"):
        figures[f"next_12_{name}"] = float(np.nansum(lines[name][ahead]) / days[ahead].sum())
    return {"last": axis[last], "figures": figures, **{name: _plain(line) for name, line in lines.items()}}
