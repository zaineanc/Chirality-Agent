"""All settings in one place. Secrets and per-machine choices come from metafor-agent-v3/.env (never committed;
copy .env.example to .env to start). Everything else is fixed here, so every machine runs the same way.

Settings read from .env:
    OPENROUTER_KEY      required for anything that calls the LLM (the report)
    LLM_MODEL           optional, overrides the default model below
    DATABASE_URL        optional, overrides the local SQLite database
    SENDER_EMAIL, GMAIL_APP_PASSWORD, EMAIL_RECIPIENTS
                        required only to email reports (menu options 1 and 4)
    EMAIL_ALLOWED_DOMAINS
                        optional, limits which domains reports can be emailed to
Updating data sources (menu option 3) needs none of them.
"""
import os
from dotenv import load_dotenv

# metafor-agent-v3/ (the folder above backend/). All paths below hang off it, so the project works from any
# location and any working directory.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Values already set in the environment take precedence over .env, so a server or CI job can inject them instead.
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

# Folders
DATA_DIR = os.path.join(PROJECT_ROOT, "data")                    # generated and git-ignored; rebuilt by menu option 3
VECTOR_DB_DIR = os.path.join(DATA_DIR, "vector_db")              # FAISS index + chunks per document source
BUSINESS_CONTEXT_DIR = os.path.join(PROJECT_ROOT, "business_context")  # company profile + target list (confidential)

# Structured data (volumes, and later AER tables). A local SQLite file by default; set DATABASE_URL in .env
# to use a company database instead (e.g. mssql+pyodbc://... or postgresql+psycopg://...).
# Forward slashes because SQLAlchemy URLs don't accept Windows backslashes.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///" + os.path.join(DATA_DIR, "metafor.db").replace("\\", "/"))

# LLM (OpenRouter, OpenAI-compatible API). Any model on openrouter.ai can be set as LLM_MODEL; names ending
# in ":free" cost nothing but share a daily request limit per account.
OPENROUTER_KEY = os.getenv("OPENROUTER_KEY")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
LLM_MODEL = os.getenv("LLM_MODEL", "nvidia/nemotron-3.5-lightning:free")

# Embeddings — must match whatever the vector DBs were built with. Runs locally (downloaded once from Hugging
# Face); changing it means every chunk is re-embedded on the next update.
EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# Email. Sent through Gmail SMTP with an app password (Google account > Security > App passwords), not the
# account password. EMAIL_RECIPIENTS is comma-separated: "a@x.com, b@y.com".
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")
EMAIL_RECIPIENTS = [e.strip() for e in os.getenv("EMAIL_RECIPIENTS", "").split(",") if e.strip()]
# Optional safety check, comma-separated (e.g. "chiralityresearch.com"): reports are only emailed to addresses
# at these domains, from the menu and the web control panel alike. Empty = no restriction.
EMAIL_ALLOWED_DOMAINS = [d.strip().lower().lstrip("@") for d in os.getenv("EMAIL_ALLOWED_DOMAINS", "").split(",")
                         if d.strip()]
