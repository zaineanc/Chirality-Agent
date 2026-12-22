import os
import re
from dataclasses import dataclass, field
from sqlalchemy import create_engine, inspect, text, event
from sqlalchemy.engine import URL
from ..core.config import DATA_DIR

# Which database holds the structured data, chosen in .env (DB_TYPE). One module for every kind:
#   sqlite     the local file data/atlas.db (the default: nothing to set)
#   sqlserver  SQL Server on a company server (the kind of database you open in SSMS)
#   azure_sql  Azure SQL Database or Azure SQL Managed Instance
#   postgres   PostgreSQL (e.g. the postgres service in docker-compose.yml, or a company server)
# DATABASE_URL, if set, overrides all of it with a full SQLAlchemy URL.
# Connections to SQL Server are always encrypted, and the server's certificate is checked unless
# DB_TRUST_SERVER_CERTIFICATE=yes. Passwords and secrets come only from .env (never committed) and are never printed.
# Check a connection without changing anything: menu option 8 (check_connection below).

LOCAL_SQLITE_URL = "sqlite:///" + os.path.join(DATA_DIR, "atlas.db").replace("\\", "/")
DEFAULT_DRIVER = "ODBC Driver 18 for SQL Server"
DRIVER_DOWNLOAD = "https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server"
TYPES = {"sqlite": "Local SQLite file", "sqlserver": "SQL Server", "azure_sql": "Azure SQL Database",
         "postgres": "PostgreSQL"}
BOTH = ("sqlserver", "azure_sql")

# DB_AUTH → (the same choice's name in SSMS's Authentication list, ODBC keywords, .env settings it needs, where it works).
# DB_USER is the login, the Entra user name (MFA), the managed identity's client ID (user-assigned only) or the
# service principal's application (client) ID; DB_PASSWORD is the password or the service principal's secret.
AUTH_MODES = {
    "sql": ("SQL Server Authentication", {}, ("DB_USER", "DB_PASSWORD"), BOTH),
    "windows": ("Windows Authentication", {"Trusted_Connection": "yes"}, (), ("sqlserver",)),
    "entra_mfa": ("Microsoft Entra MFA", {"Authentication": "ActiveDirectoryInteractive"}, ("DB_USER",), BOTH),
    "entra_integrated": ("Microsoft Entra Integrated", {"Authentication": "ActiveDirectoryIntegrated"}, (), BOTH),
    "entra_managed_identity": ("Microsoft Entra Managed Identity", {"Authentication": "ActiveDirectoryMsi"}, (), BOTH),
    "entra_service_principal": ("Microsoft Entra Service Principal", {"Authentication": "ActiveDirectoryServicePrincipal"},
                                ("DB_USER", "DB_PASSWORD"), BOTH),
}
USES_PASSWORD = ("sql", "entra_service_principal")


def _yes(value):
    return str(value).strip().lower() in ("1", "yes", "true", "on")


@dataclass(frozen=True)
class DatabaseSettings:
    """The database settings from .env (see .env.example)."""
    type: str = "sqlite"
    url: str = ""              # DATABASE_URL: a full SQLAlchemy URL, overrides everything else
    server: str = ""           # e.g. sql01.corp.local, sql01\SQLEXPRESS, or myserver.database.windows.net
    port: str = ""             # blank = the driver's default (1433; named instances find their own)
    database: str = ""
    auth: str = ""
    user: str = ""
    password: str = field(default="", repr=False)
    driver: str = DEFAULT_DRIVER
    trust_server_certificate: bool = False
    timeout: int = 30          # seconds to wait for a login (a paused Azure serverless database can take ~60)

    @classmethod
    def from_env(cls, env=None):
        if env is None:
            env = os.environ
        get = lambda key, default="": (env.get(key) or default).strip()
        timeout = 30  # seconds, when DB_TIMEOUT is blank or not a number
        if get("DB_TIMEOUT").isdigit():
            timeout = int(get("DB_TIMEOUT"))
        return cls(type=get("DB_TYPE", "sqlite").lower(), url=get("DATABASE_URL"), server=get("DB_SERVER"),
                   port=get("DB_PORT"), database=get("DB_NAME"), auth=get("DB_AUTH", "sql").lower(),
                   user=get("DB_USER"), password=env.get("DB_PASSWORD") or "", driver=get("DB_DRIVER", DEFAULT_DRIVER),
                   trust_server_certificate=_yes(get("DB_TRUST_SERVER_CERTIFICATE", "no")),
                   timeout=timeout)


def problems(s):
    """What's missing or wrong in the settings, each naming the .env setting to fix. [] = usable."""
    if s.url:
        return []
    if s.type not in TYPES:
        return [f"DB_TYPE={s.type!r} is not one of: {', '.join(TYPES)}"]
    if s.type == "sqlite":
        return []
    found = []
    for key, value in (("DB_SERVER", s.server), ("DB_NAME", s.database)):
        if not value:
            found.append(f"{key} is not set")
    if s.port and not s.port.isdigit():
        found.append(f"DB_PORT={s.port!r} is not a number")
    if s.type == "postgres":
        return found + _postgres_problems(s)
    if s.auth not in AUTH_MODES:
        return found + [f"DB_AUTH={s.auth!r} is not one of: {', '.join(AUTH_MODES)}"]
    label, _, needs, works_with = AUTH_MODES[s.auth]
    if s.type not in works_with:
        found.append(f"DB_AUTH={s.auth} ({label}) doesn't work with {TYPES[s.type]}")
    values = {"DB_USER": s.user, "DB_PASSWORD": s.password}
    found += [f"{key} is not set (needed for DB_AUTH={s.auth})" for key in needs if not values[key]]
    if s.password and s.auth not in USES_PASSWORD:
        found.append(f"DB_PASSWORD is set but DB_AUTH={s.auth} doesn't use one: remove it from .env")
    if s.type == "azure_sql" and s.trust_server_certificate:
        found.append("DB_TRUST_SERVER_CERTIFICATE=yes isn't needed for Azure SQL (its certificate is valid): remove it")
    return found


def _postgres_problems(s):
    """PostgreSQL signs in with a user name and password (DB_AUTH is SQL Server's list: not used)."""
    found = []
    for key, value in (("DB_USER", s.user), ("DB_PASSWORD", s.password)):
        if not value:
            found.append(f"{key} is not set (PostgreSQL signs in with a user and password)")
    return found


def postgres_url(s):
    """The SQLAlchemy URL for PostgreSQL through psycopg 3 (includes the password: never print it)."""
    port = None
    if s.port:
        port = int(s.port)
    return URL.create("postgresql+psycopg", username=s.user, password=s.password, host=s.server, port=port,
                      database=s.database, query={"connect_timeout": str(s.timeout)})


def _odbc_value(value):
    """A value for an ODBC connection string: wrapped in braces when it contains ; { } or spaces at the ends."""
    value = str(value)
    if any(ch in value for ch in ";{}") or value != value.strip():
        return "{" + value.replace("}", "}}") + "}"
    return value


def odbc_connection_string(s):
    """The ODBC connection string for SQL Server / Azure SQL (includes the password: never print it)."""
    _, keywords, _, _ = AUTH_MODES[s.auth]
    server = s.server
    if s.port:
        server += f",{s.port}"
    if s.type == "azure_sql" and not server.lower().startswith("tcp:"):
        server = "tcp:" + server
        if not s.port:
            server += ",1433"  # Azure SQL listens on TCP 1433
    trust = "no"
    if s.trust_server_certificate:
        trust = "yes"
    parts = {"Driver": "{" + s.driver + "}", "Server": server, "Database": s.database,
             "Encrypt": "yes", "TrustServerCertificate": trust, **keywords}
    if s.user and s.auth != "windows":
        parts["UID"] = s.user
    if s.password and s.auth in USES_PASSWORD:
        parts["PWD"] = s.password
    pairs = []
    for k, v in parts.items():
        if k != "Driver":  # the driver name is already in braces
            v = _odbc_value(v)
        pairs.append(f"{k}={v}")
    return ";".join(pairs)


def database_url(s):
    """The SQLAlchemy URL for these settings. Raises ValueError listing what to fix in .env."""
    found = problems(s)
    if found:
        raise ValueError("Database settings in .env: " + "; ".join(found))
    if s.url:
        return s.url
    if s.type == "sqlite":
        return LOCAL_SQLITE_URL
    if s.type == "postgres":
        return postgres_url(s)
    return URL.create("mssql+pyodbc", query={"odbc_connect": odbc_connection_string(s)})


def engine_options(url, s=None):
    """create_engine options for this kind of database."""
    if str(url).startswith("mssql"):
        # fast_executemany: bulk inserts in one round trip (the pipeline replaces tables of up to ~700k rows);
        # pool_pre_ping/pool_recycle: Azure closes idle connections
        options = {"pool_pre_ping": True, "pool_recycle": 1800}
        if "pyodbc" in str(url):
            timeout = 30  # seconds to wait for a login when there are no settings
            if s:
                timeout = s.timeout
            options.update(fast_executemany=True, connect_args={"timeout": timeout})
        return options
    if str(url).startswith("postgresql"):
        # pool_pre_ping: a server restarted (or a laptop woken from sleep) leaves dead connections in the pool
        return {"pool_pre_ping": True, "pool_recycle": 1800}
    return {}


def make_engine(url=None, settings=None):
    """An engine for `url`, or for the .env settings when `url` is None. Creates no tables."""
    s = settings or DatabaseSettings.from_env()
    url = url or database_url(s)
    if str(url).startswith("sqlite:///"):
        os.makedirs(os.path.dirname(str(url)[len("sqlite:///"):]) or ".", exist_ok=True)
    if str(url).startswith("mssql+pyodbc"):
        try:
            import pyodbc  # noqa: F401
        except ImportError:
            raise RuntimeError("SQL Server needs the pyodbc package: pip install -r requirements-sqlserver.txt") from None
    if str(url).startswith("postgresql"):
        try:
            import psycopg  # noqa: F401
        except ImportError:
            raise RuntimeError("PostgreSQL needs the psycopg package: pip install -r requirements-postgres.txt") from None
    engine = create_engine(url, **engine_options(url, s))
    if str(url).startswith("sqlite"):
        event.listen(engine, "connect", _sqlite_settings)
    return engine


def _sqlite_settings(dbapi_connection, _record):
    """Every SQLite connection: wait up to 30 s for a lock instead of failing at once; WAL, so the app's reads aren't
    blocked while an update writes (measured on the DB copy: a read waited 39.8 s during a large delete in the old
    rollback-journal mode, 0.02 s in WAL); synchronous NORMAL, SQLite's recommended setting with WAL. Switching an
    existing file to WAL is a one-time change; it stays WAL."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA busy_timeout = 30000")
        cursor.execute("PRAGMA journal_mode = WAL")
        cursor.execute("PRAGMA synchronous = NORMAL")
    except Exception as e:  # e.g. a read-only file: keep the connection as it is
        print(f"[db] SQLite settings not applied: {e}")
    finally:
        cursor.close()


def describe(s=None):
    """Where the data lives, safe to print (never the password or secret)."""
    s = s or DatabaseSettings.from_env()
    if s.url:
        from sqlalchemy.engine import make_url
        shown = make_url(s.url).render_as_string(hide_password=True)
        return "DATABASE_URL " + re.sub(r"(?i)((?:pwd|password)(?:=|%3D))[^;&]*", r"\1***", shown)
    if s.type == "sqlite":
        return f"{TYPES['sqlite']} {LOCAL_SQLITE_URL[len('sqlite:///'):]}"
    port = ""
    if s.port:
        port = f":{s.port}"
    if s.type == "postgres":
        return f"{TYPES['postgres']} {s.server}{port} / {s.database} (as {s.user})"
    label = s.auth
    if s.auth in AUTH_MODES:
        label = AUTH_MODES[s.auth][0]
    who = ""
    if s.user and s.auth != "windows":  # Windows sign-in uses the logged-in account, not DB_USER
        who = f" as {s.user}"
    return f"{TYPES.get(s.type, s.type)} {s.server}{port} / {s.database} ({label}{who})"


def _postgres_ready(conn):
    """The PostgreSQL part of the connection check: who, which server, the encoding, and whether Atlas can create its
    tables in the public schema (it creates and replaces its own tables)."""
    version, name, login, encoding, can_create = conn.execute(text(
        "SELECT version(), current_database(), current_user, pg_encoding_to_char(encoding), "
        "has_schema_privilege('public', 'CREATE') FROM pg_database WHERE datname = current_database()")).one()
    print(f"  [ok] Connected to {name} as {login}: {version.split(',')[0]}")
    if encoding != "UTF8":
        print(f"  [!] Encoding {encoding}: names with characters outside it could fail to save. Create the database "
              "with ENCODING 'UTF8' (the postgres image's default).")
    else:
        print("  [ok] Encoding UTF8")
    if not can_create:
        print("  [x] This user can't create tables in the public schema. Atlas creates and replaces its own tables: "
              "make the user the database's owner (or GRANT CREATE ON SCHEMA public).")
        return False
    print("  [ok] Can create, read and write tables")
    return True


def check_connection(settings=None):
    """Menu option 8: check the settings, the driver and the connection, and report the database's collation,
    permissions and which Atlas tables exist. Changes nothing. Returns True if Atlas can use the database."""
    from . import metadata
    s = settings or DatabaseSettings.from_env()
    print(f"Database: {describe(s)}")
    found = problems(s)
    for p in found:
        print(f"  [x] {p}")
    if found:
        print("Fix these in .env (see .env.example), then check again.")
        return False
    url = database_url(s)
    mssql = str(url).startswith("mssql")
    postgres = str(url).startswith("postgresql")
    if postgres:
        try:
            import psycopg  # noqa: F401
        except ImportError:
            print("  [x] The psycopg package isn't installed: pip install -r requirements-postgres.txt")
            return False
    if mssql:
        try:
            import pyodbc
        except ImportError:
            print("  [x] The pyodbc package isn't installed: pip install -r requirements-sqlserver.txt")
            return False
        if not s.url and s.driver not in pyodbc.drivers():
            installed = [d for d in pyodbc.drivers() if "SQL Server" in d]
            print(f"  [x] ODBC driver {s.driver!r} isn't installed (installed: {', '.join(installed) or 'none'}). "
                  f"Download: {DRIVER_DOWNLOAD}, or set DB_DRIVER to an installed one.")
            return False
        if s.trust_server_certificate:
            print("  [!] DB_TRUST_SERVER_CERTIFICATE=yes: the connection is encrypted but the server's certificate isn't "
                  "checked. Use it only for a server with a self-signed certificate on the company network.")
    engine = make_engine(url, s)
    try:
        with engine.connect() as conn:
            if mssql:
                row = conn.execute(text("SELECT @@VERSION, DB_NAME(), SUSER_SNAME(), "
                                        "CAST(DATABASEPROPERTYEX(DB_NAME(), 'Collation') AS nvarchar(128)), "
                                        "HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'CREATE TABLE'), "
                                        "HAS_PERMS_BY_NAME('dbo', 'SCHEMA', 'ALTER')")).one()
                version, name, login, collation, can_create, can_alter = row
                print(f"  [ok] Connected to {name} as {login}: {version.splitlines()[0]}")
                if "UTF8" not in (collation or "").upper():
                    print(f"  [!] Collation {collation}: names with characters outside Windows-1252 could be changed. A "
                          "UTF-8 collation (e.g. Latin1_General_100_CI_AS_SC_UTF8, chosen when the database is created) avoids it.")
                else:
                    print(f"  [ok] Collation {collation}")
                if not (can_create and can_alter):
                    print("  [x] This login can't create tables in dbo. Atlas creates and replaces its own tables: grant "
                          "db_ddladmin, db_datareader and db_datawriter (see README, 'Company database').")
                    return False
                print("  [ok] Can create, read and write tables")
            elif postgres:
                if not _postgres_ready(conn):
                    return False
            else:
                conn.execute(text("SELECT 1"))
                print("  [ok] Connected")
            present = set(inspect(conn).get_table_names())
    except Exception as e:  # show the driver's message: it says what failed (login, firewall, certificate...)
        print(f"  [x] Could not connect: {str(e).splitlines()[0][:400]}")
        return False
    finally:
        engine.dispose()
    ours = [t.name for t in metadata.sorted_tables]
    have = [t for t in ours if t in present]
    if have:
        line = f"  [ok] {len(have)} of {len(ours)} Atlas tables exist"
        if len(have) != len(ours):
            line += f"; the rest are created on first use: {', '.join(t for t in ours if t not in present)}"
        print(line)
    else:
        print(f"  [ok] No Atlas tables yet: the first update (menu option 3) creates all {len(ours)} and fills them")
    return True
