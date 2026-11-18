import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)

# Each option: (its line in the menu, what it will do, shown before asking to confirm)
OPTIONS = {
    "1": ("Update data sources, then email the operator report",
          "Downloads the latest data (about 5 minutes, ~45 on a first run), then uses 1 of today's free LLM requests "
          "and emails the report to the recipients in .env."),
    "2": ("Start Atlas in the browser (http://localhost:8000)",
          "Builds the app if its code changed (about a minute), starts it and opens it in the browser; stop it with "
          "Ctrl+C."),
    "3": ("Update data sources only",
          "Downloads the latest data from every source and rebuilds the summaries (about 5 minutes, ~45 on a first "
          "run). No LLM request, no email."),
    "4": ("Email the operator report only (uses the existing data)",
          "Uses 1 of today's free LLM requests and emails the report to the recipients in .env. No download."),
    "5": ("Export the operator and company summaries to CSV, all rows and the target list, plus each target's\n"
          "     monthly series and every operator's monthly series (data/exports/)",
          "Writes CSV files to data/exports/. The database isn't changed."),
    "6": ("Check the database connection (changes nothing)", "Checks the database settings and the connection."),
    "7": ("List the database tables: rows, last update and what each holds (changes nothing)",
          "Lists every table with its rows and last update."),
    "8": ("Write each target's monthly series to the export database (EXPORT_DB_* in .env)",
          "Rebuilds the monthly series and replaces the target_monthly table in the export database. Nothing else "
          "there changes."),
    "9": ("Update data sources, then write the monthly series to the export database",
          "Downloads the latest data (about 5 minutes), then replaces the target_monthly table in the export "
          "database."),
    "10": ("Update only the sources that failed or were never checked",
           "Updates the sources whose last update failed and those no update has checked yet, then rebuilds the "
           "summaries. No LLM request, no email."),
    "11": ("Start Atlas in developer mode (live reload while editing the code: backend :8000, frontend :3000)",
           "Starts the backend with auto-reload and React's development server; slower pages. Stop them with Ctrl+C."),
    "12": ("Move the per-well and per-facility volumes to Parquet files (data/lake)",
           "Copies the two largest tables out of the database into Parquet files, checks every month, then Atlas reads "
           "the files. Asks before removing the old tables and compacting the database. Stop Atlas first."),
    "13": ("Copy the Parquet volume files into the database (the way back, or after switching to a company server)",
           "Copies the Parquet volume files into the database set in .env, checks every month, then Atlas reads the "
           "database. The files are kept."),
    "14": ("Check the database's health: integrity, space, tables, volume files, overdue sources (changes nothing)",
           "Runs the health checks every update ends with and prints them. Reads only."),
}
MENU = "\nAtlas by Chirality — Oil & Gas E&P Tool\n" + "".join(f"  {k}  {label}\n" for k, (label, _) in OPTIONS.items())


# Options that change the data or use an LLM request: they hold the shared run lock (backend/core/run_lock.py), so only
# one runs at a time across this terminal and the web panel
LOCKED = {"1", "3", "4", "8", "9", "10", "12", "13"}

# Menu actions whose failures are summarized at the end, with the option to email the error report
RUN_LABELS = {"1": "update + report (menu 1)", "3": "update (menu 3)", "4": "report (menu 4)", "5": "export (menu 5)",
              "8": "monthly to export database (menu 8)", "9": "update + monthly to export database (menu 9)",
              "10": "update of failed and unchecked sources (menu 10)",
              "12": "move the volumes to Parquet files (menu 12)", "13": "copy the Parquet volumes into the database (menu 13)"}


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
