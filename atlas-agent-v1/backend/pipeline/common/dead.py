"""What a source drops or blanks for a quality reason, kept as dead letters instead of vanishing (backend/db/dead_queue.py).

to_silver stays pure: these helpers only collect letters on the source (`source.dead`, emptied by runner.run_source
before each to_silver); silver.replace writes them in the same transaction as the source's tables. Only quality drops
belong here (out of range, unparseable, a unit slip, a missing id); scope filters (other provinces, header lines,
months before the data starts) are not bad data and stay plain filters."""
from ...db import dead_queue


def _collect(source, letters):
    if getattr(source, "dead", None) is None:
        source.dead = []
    source.dead.extend(letters)


def drop(source, df, mask, check, table, detail=""):
    """`df` without the rows where the boolean `mask` is true; each dropped row becomes a letter (kind row)."""
    bad = df[mask]
    letters = [dead_queue.letter("pipeline", source.key, table, "row", check, row, detail)
               for row in bad.to_dict("records")]
    _collect(source, letters)
    return df[~mask]


def note(source, df, mask, column, check, table, detail=""):
    """Record that `column` is (or will be) left empty where `mask` is true, without touching `df`: for cleaning code
    that computes the blank itself. Each such row becomes a letter (kind field) holding the row as filed. No source
    (a helper called outside an update): nothing recorded."""
    if source is None:
        return
    bad = df[mask.fillna(False).astype(bool)]
    letters = [dead_queue.letter("pipeline", source.key, table, "field", check, row, detail, column=column)
               for row in bad.to_dict("records")]
    _collect(source, letters)


def blank(source, df, mask, column, check, table, detail=""):
    """`df` with `column` emptied where `mask` is true; each blanked value becomes a letter (kind field) holding the
    whole row as filed."""
    note(source, df, mask, column, check, table, detail)
    out = df.copy()
    out.loc[mask, column] = None
    return out
