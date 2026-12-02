"""All settings in one place. Secrets and per-machine choices come from atlas-agent-v1/.env (never committed;
copy .env.example to .env to start). Everything else is fixed here, so every machine runs the same way.

Settings read from .env:
    DB_TYPE, DB_SERVER, DB_NAME, DB_AUTH, DB_USER, DB_PASSWORD... or DATABASE_URL
                        optional: a company database (SQL Server, Azure SQL) instead of the local SQLite file;
                        read by backend/db/connection.py
    SENDER_EMAIL, GMAIL_APP_PASSWORD, ALERT_EMAIL
                        optional: email the error report when a run has failures (backend/core/alerts.py)
Updating data sources (menu option 3) needs none of them.
"""
import os
from dotenv import load_dotenv

# atlas-agent-v1/ (two folders above this file: backend/core/). All paths below hang off it, so the project works
# from any location and any working directory.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Values already set in the environment take precedence over .env, so a server or CI job can inject them instead.
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

# Folders
DATA_DIR = os.path.join(PROJECT_ROOT, "data")                    # generated and git-ignored; rebuilt by menu option 3
BUSINESS_CONTEXT_DIR = os.path.join(PROJECT_ROOT, "business_context")  # target list, demo accounts (confidential)

# Structured data: the database is chosen in .env and connected by backend/db/connection.py.

# Email: the error report only (backend/core/alerts.py), sent through Gmail SMTP with an app password (Google account >
# Security > App passwords), not the account password. It carries error details only.
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")
ALERT_EMAIL = (os.getenv("ALERT_EMAIL") or "").strip()
