import smtplib
import socket
import sys
from dataclasses import dataclass, asdict
from datetime import datetime
from email.mime.text import MIMEText
from .config import SENDER_EMAIL, GMAIL_APP_PASSWORD, ALERT_EMAIL

# Error codes for everything that can fail in a run, and the error report emailed to ALERT_EMAIL (.env) when
# something did. A run keeps going after a failed source (it keeps its previous data); every failure is recorded
# here with its code, printed at the end, and can be emailed. The email holds only error details: no report text,
# no target-list names. Kept free of heavy imports (no embedding model), so any part of Atlas can use it.

# code: (what happened, what to do)
CODES = {
    "E101": ("Download timed out", "The site is slow or down. Run the update again later."),
    "E102": ("Could not connect", "Check the internet connection (or VPN); the site may be down."),
    "E103": ("The site refused or failed the download",
             "403: the site is blocking the request. 404: the file moved. 5xx: the site is having problems. "
             "If it repeats, the source's address or access rules have changed."),
    "E201": ("Quality checks failed: the new data was not used",
             "The download looks incomplete or different. The previous data is kept; if it repeats, the "
             "source has changed its files."),
    "E202": ("The file's format changed", "Atlas couldn't read the file (columns, layout or zip). Needs a code fix."),
    "E301": ("Database busy", "Another program was writing to the database at the same time (Atlas itself runs one "
                              "action at a time). Close it and try again."),
    "E302": ("Database error", "Check the database file and the free disk space (menu 6 checks the connection)."),
    "E303": ("File or disk error", "Check the free disk space and that no other program has the data files open."),
    "E401": ("A setting is missing", "Add the setting named in the message to .env (see .env.example)."),
    "E501": ("LLM daily limit reached", "The free requests are used up; they reset at 00:00 UTC."),
    "E502": ("The LLM returned empty answers", "Try again later, or set LLM_MODEL in .env to another model."),
    "E503": ("The LLM's answer had no operator table",
             "Nothing was emailed. The raw answer is saved in data/logs/; try the report again."),
    "E504": ("The LLM request failed or timed out", "Try again later; check OPENROUTER_KEY and the model name."),
    "E505": ("The report's prompt is too big for the token budget", "Report on fewer operators."),
    "E601": ("The email could not be sent", "Check SENDER_EMAIL and GMAIL_APP_PASSWORD in .env."),
    "E701": ("No data yet", "Run 'Update data sources' (menu 3) first."),
    "E702": ("No operators to report on", "Mark rows 'high' in the target list, or pick operators in the web panel."),
    "E900": ("Unexpected error", "See the message and the log; the error report has the details."),
}


class AtlasError(RuntimeError):
    """An error Atlas raises on purpose, with its code from CODES."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def classify(error):
    """The error code for an exception."""
    if isinstance(error, AtlasError):
        return error.code
    name, module = type(error).__name__, type(error).__module__ or ""
    text = str(error).lower()
    if name == "QualityError":
        return "E201"
    if module.startswith(("requests", "urllib3")):
        if "Timeout" in name:
            return "E101"
        if "HTTPError" in name:
            return "E103"
        return "E102"
    if module.startswith("openai"):
        if name == "RateLimitError":
            return "E501"
        return "E504"
    if module.startswith("sqlalchemy") or module.startswith("sqlite3"):
        # a locked or busy database is a different fix (another writer) from any other database error
        if "locked" in text or "busy" in text:
            return "E301"
        return "E302"
    if isinstance(error, smtplib.SMTPException):
        return "E601"
    if isinstance(error, (TimeoutError, socket.timeout)):
        return "E101"
    if isinstance(error, ConnectionError):
        return "E102"
    if isinstance(error, OSError):
        return "E303"
    if name in ("BadZipFile", "ParserError", "EmptyDataError", "KeyError", "UnicodeDecodeError"):
        return "E202"
    return "E900"


@dataclass
class Failure:
    source: str     # what failed, e.g. "aer_incidents", "petrinex_volumetric 2026-08", "report"
    code: str
    title: str
    message: str
    at: str

    def line(self):
        return f"[{self.code}] {self.source}: {self.title}. {self.message}"


_failures = []


def start_run():
    """Forget the previous run's failures (called when a menu action or web job starts)."""
    _failures.clear()


def record(source, error):
    """Note a failure (the caller keeps going). Returns it."""
    code = classify(error)
    message = " ".join(str(error).split())[:500] or type(error).__name__
    failure = Failure(source, code, CODES[code][0], message, datetime.now().isoformat(timespec="seconds"))
    _failures.append(failure)
    return failure


def failures():
    return list(_failures)


def failures_as_dicts(items=None):
    if items is None:
        items = _failures
    return [asdict(f) for f in items]


def alert_configured():
    return bool(ALERT_EMAIL and SENDER_EMAIL and GMAIL_APP_PASSWORD)


def summary_lines(items=None):
    """The end-of-run summary: one line per failure, then what to do for each code."""
    if items is None:
        items = _failures
    if not items:
        return ["No failures."]
    lines = [f"{len(items)} failure(s) (a failed data source keeps its previous data):"]
    lines += [f"  {f.line()}" for f in items]
    lines += ["What to do:"] + [f"  {code}: {CODES[code][1]}" for code in sorted({f.code for f in items})]
    return lines


def build_alert(items, run_label):
    """(subject, plain-text body) of the error report."""
    codes = ", ".join(sorted({f.code for f in items}))
    subject = f"Atlas: {len(items)} failure(s) in {run_label} on {datetime.now():%Y-%m-%d} ({codes})"
    body = "\n".join([f"Atlas run: {run_label}", f"Machine: {socket.gethostname()}",
                      f"Finished: {datetime.now():%Y-%m-%d %H:%M}", ""] + summary_lines(items)
                     + ["", "Error codes are listed in atlas-agent-v1/README.md (Error codes)."])
    return subject, body


def send_alert(items, run_label):
    """Email the error report to ALERT_EMAIL from the reporting address. Separate from report emails: it carries
    error details only, so EMAIL_ALLOWED_DOMAINS (which keeps reports inside the company) doesn't apply to it."""
    if not alert_configured():
        raise AtlasError("E401", "Set ALERT_EMAIL, SENDER_EMAIL and GMAIL_APP_PASSWORD in .env to email error reports")
    subject, body = build_alert(items, run_label)
    msg = MIMEText(body, "plain", "utf-8")
    msg["From"], msg["To"], msg["Subject"] = SENDER_EMAIL, ALERT_EMAIL, subject
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as server:
        server.starttls()
        server.login(SENDER_EMAIL, GMAIL_APP_PASSWORD)
        server.sendmail(SENDER_EMAIL, ALERT_EMAIL, msg.as_string())
    print(f"Error report emailed to {ALERT_EMAIL}")


def finish_run(run_label, ask=input):
    """End of a terminal run: print the summary and, if anything failed, offer to email the error report."""
    print("\n" + "\n".join(summary_lines()))
    if not _failures:
        return
    if not alert_configured():
        print("(Set ALERT_EMAIL in .env to be able to email this error report.)")
        return
    if not sys.stdin or not sys.stdin.isatty():
        print("(Not interactive, so the error report wasn't emailed.)")
        return
    if ask(f"Email this error report to {ALERT_EMAIL}? [Y/n] ").strip().lower() in ("", "y", "yes"):
        try:
            send_alert(failures(), run_label)
        except Exception as e:
            print(f"[{classify(e)}] The error report could not be emailed: {e}")
