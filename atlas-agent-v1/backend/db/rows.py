# What a load writes: a table's own columns (not a generated id), and rows whose primary key isn't
# repeated.


def data_columns(table):
    """A table's columns that loads write: all but a generated `id` key, which the database fills in."""
    return [c.name for c in table.columns if not (c.name == "id" and c.autoincrement is True)]


def unique_rows(table, df):
    """`df` without rows that repeat an earlier row's primary key (the last copy kept), so one repeated row in a
    published file can't fail a whole load; prints how many were left out. Tables with a generated key: unchanged."""
    key = [c.name for c in table.primary_key.columns if c.name in data_columns(table)]
    if not key or not len(df) or not set(key) <= set(df.columns):
        return df
    unique = df.drop_duplicates(key, keep="last")
    if len(unique) < len(df):
        print(f"[db] {table.name}: {len(df) - len(unique):,} rows repeat a key ({', '.join(key)}), the last copy kept")
    return unique


def split_unique(table, df):
    """(rows kept, rows left out) for unique_rows' rule: the second frame holds every row that repeats a later row's
    primary key (empty when nothing repeats), so the load can record them as dead letters."""
    key = [c.name for c in table.primary_key.columns if c.name in data_columns(table)]
    if not key or not len(df) or not set(key) <= set(df.columns):
        return df, df.iloc[0:0]
    repeated = df.duplicated(key, keep="last")
    return df[~repeated], df[repeated]
