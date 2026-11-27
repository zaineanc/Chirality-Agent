import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)

# Each option: (its line in the menu, a short note shown before asking to confirm). Option 3's name is the one other
# messages point to ("run 'Update data sources' (menu 3)")
OPTIONS = {
    "1": ("Update data, then email the report", "~5 min (~30 the first time), then 1 LLM request and an email."),
    "2": ("Open Atlas (localhost:8000)", "Builds the app if its code changed (~1 min). Ctrl+C stops it."),
    "3": ("Update data sources", "~5 min (~30 the first time). No LLM request, no email."),
    "4": ("Email the report", "1 LLM request, then an email. No download."),
    "5": ("Export CSVs (data/exports/)", "Summaries, target list and monthly series. The database isn't changed."),
    "6": ("Check the database connection", "Read only."),
    "7": ("List the tables", "Read only."),
    "8": ("Monthly series to the export database", "Replaces target_monthly there (EXPORT_DB_* in .env)."),
    "9": ("Update data, then monthly series to the export database", "~5 min, then replaces target_monthly there."),
    "10": ("Update failed / unchecked sources", "No LLM request, no email."),
    "11": ("Developer mode (:8000 + :3000)", "Backend with reload and React's dev server. Ctrl+C stops them."),
    "12": ("Move volumes to Parquet (data/lake)",
           "Stop Atlas first. Checks every month; asks before removing old tables."),
    "13": ("Copy Parquet volumes into the database", "Checks every month; the files are kept."),
    "14": ("Database health check", "Read only."),
}
# the numbers right-aligned, so the options line up past 9
MENU = "\nAtlas by Chirality\n" + "".join(f"  {k:>2}  {label}\n" for k, (label, _) in OPTIONS.items())


# Options that change the data or use an LLM request: they hold the shared run lock (backend/core/run_lock.py), so only
# one runs at a time across this terminal and the web panel
LOCKED = {"1", "3", "4", "8", "9", "10", "12", "13"}

# Menu actions whose failures are summarized at the end, with the option to email the error report
RUN_LABELS = {"1": "update + report (menu 1)", "3": "update (menu 3)", "4": "report (menu 4)", "5": "export (menu 5)",
              "8": "monthly to export database (menu 8)", "9": "update + monthly to export database (menu 9)",
              "10": "update of failed and unchecked sources (menu 10)",
              "12": "move the volumes to Parquet files (menu 12)",
              "13": "copy the Parquet volumes into the database (menu 13)"}


def confirm(choice, ask=None):
    """Show what the chosen option will do and ask y/n (asked again until the answer is y or n). True to go ahead;
    no answer (end of input) counts as no."""
    ask = ask or input
    label, effect = OPTIONS[choice]
    print(f"\nYou chose {choice}: {' '.join(label.split())}.\n{effect}")
    while True:
        try:
            answer = ask("Continue? [y/n] ").strip().lower()
        except EOFError:
            answer = "n"
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            print("Cancelled: nothing was done.")
            return False
        print("Please type y or n.")


def main():
    print(MENU)
    choice = input("What would you like to do? ").strip()
    if choice not in OPTIONS:
        print("Not a valid input.")
        return
    if not confirm(choice):
        return
    lock = None
    if choice in LOCKED:
        from backend.core.run_lock import RunLock, Busy
        try:
            lock = RunLock(RUN_LABELS[choice], "terminal menu").acquire()
        except Busy as e:
            print(f"\n{e}")
            return
    try:
        if choice not in RUN_LABELS:
            return run(choice)
        from backend.core import alerts
        alerts.start_run()
        try:
            run(choice)
        except Exception as e:  # a failure that stopped the action (a failed source never does)
            failure = alerts.record(RUN_LABELS[choice].split(" (")[0], e)
            print(f"\nStopped: {failure.line()}")
        alerts.finish_run(RUN_LABELS[choice])
    finally:
        if lock:
            lock.release()


def run(choice):
    # Imports are inside each branch so the web UI doesn't load the embedding model twice
    match choice:
        case "1":
            from backend.report import run_email_report
            run_email_report()
        case "2":
            from backend.app.launcher import start_app
            start_app()
        case "11":
            from backend.app.launcher import startup_frontend_and_backend
            startup_frontend_and_backend()
        case "3":
            from backend.pipeline.run_update import update_all_sources
            update_all_sources()
        case "4":
            from backend.report import run_email_report
            run_email_report(update_data=False)
        case "5":
            from backend.pipeline.step4_summaries.operator_summary import export_csv, export_target_csv
            from backend.pipeline.step5_monthly.monthly import export_monthly, export_operator_monthly
            from backend.core.targets import load_target_operators
            from backend.core.progress import progress
            with progress("Exporting", total=5) as steps:
                steps.item("Operator and company summaries")
                export_csv()
                steps.advance()
                steps.item("Target-list summaries")
                export_target_csv(load_target_operators())
                steps.advance()
                steps.item("Monthly series and breakdowns (about 40 s)")
                export_monthly(load_target_operators())
                steps.advance()
                steps.item("Every operator's monthly series")
                print(f"Every operator's monthly series: {export_operator_monthly()}")
                steps.advance()
                steps.item("The Exports page's files")
                from backend.pipeline.step6_exports.exports import build_exports, LATEST_DIR
                build_exports()
                print(f"The Exports page's files: {LATEST_DIR}")
                steps.advance()
        case "6":
            from backend.db.connection import check_connection
            check_connection()
        case "7":
            from backend.db.catalog import list_tables
            list_tables()
        case "8":
            from backend.pipeline.step5_monthly.monthly import export_monthly_to_db
            export_monthly_to_db()
        case "9":
            from backend.pipeline.step5_monthly.monthly import export_monthly_to_db, check_export_settings
            check_export_settings()  # first, so a wrong setting doesn't cost a whole update
            from backend.pipeline.run_update import update_all_sources
            update_all_sources()
            export_monthly_to_db(rebuild=False)  # the update just stored it
        case "10":
            from backend.pipeline import update_log
            from backend.db import get_engine
            sources = update_log.retry_sources(get_engine())
            if not sources:
                print("Nothing to update: no source failed in its last update and every source has been checked.")
                return
            print("Updating: " + ", ".join(update_log.LABELS[k] for k in sources))
            from backend.pipeline.run_update import update_all_sources
            update_all_sources(sources)
        case "12":
            from backend.db.volume_migration import move_to_parquet
            move_to_parquet()
        case "13":
            from backend.db.volume_migration import move_to_database
            move_to_database()
        case "14":
            from backend.db.health import print_health
            print_health()
        case _:
            print("Not a valid input.")


if __name__ == "__main__":
    main()
