import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)

# Each option: (its line in the menu, a short note shown before asking to confirm). Option 3's name is the one other
# messages point to ("run 'Update data sources' (menu 3)"). Numbered 1-10 in the menu's groups since 2026-12-22 (3 and
# 5 kept their numbers).
OPTIONS = {
    "1": ("Open Atlas (localhost:8000)", "Builds the app if its code changed (~1 min). Ctrl+C stops it."),
    "2": ("Developer mode (:8000 + :3000)", "Backend with reload and React's dev server. Ctrl+C stops them."),
    "3": ("Update data sources", "~5 min (~30 the first time)."),
    "4": ("Update failed / unchecked sources", "Only the sources that failed or were never checked."),
    "5": ("Export CSVs (data/exports/)", "Summaries, target list and monthly series. The database isn't changed."),
    "6": ("Monthly series to the export database", "Replaces target_monthly there (EXPORT_DB_* in .env)."),
    "7": ("Update data, then monthly series to the export database", "~5 min, then replaces target_monthly there."),
    "8": ("Check the database connection", "Read only."),
    "9": ("List the tables", "Read only."),
    "10": ("Database health check", "Read only."),
}
GROUPS = [("App", ["1", "2"]), ("Data", ["3", "4", "5"]), ("Export database", ["6", "7"]),
          ("Database", ["8", "9", "10"])]
QUIT = "q"


def menu_text():
    lines = ["", "Atlas by Chirality"]
    for title, keys in GROUPS:
        lines.append(f"  {title}")
        lines += [f"    {k:>2}  {OPTIONS[k][0]}" for k in keys]  # right-aligned, so 10 lines up with 1-9
    lines.append(f"    {QUIT:>2}  Quit")
    return "\n".join(lines) + "\n"


# Options that change the data: they hold the shared run lock (backend/core/run_lock.py), so only one runs at a time
# across this terminal and the web panel
LOCKED = {"3", "4", "6", "7"}

# Menu actions whose failures are summarized at the end, with the option to email the error report
RUN_LABELS = {"3": "update (menu 3)", "4": "update of failed and unchecked sources (menu 4)",
              "5": "export (menu 5)", "6": "monthly to export database (menu 6)",
              "7": "update + monthly to export database (menu 7)"}


def choose(ask=None):
    """The option typed, asked again until it is one of the menu's; None to quit (q, or no more input)."""
    ask = ask or input
    while True:
        try:
            choice = ask("What would you like to do? ").strip().lower()
        except EOFError:
            return None
        if choice == QUIT:
            return None
        if choice in OPTIONS:
            return choice
        print(f"Type a number from the menu, or {QUIT} to quit.")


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
    """The menu, shown again after each option (run or cancelled) until q, Ctrl+C at the prompt, or the end of piped
    input (`printf '3\\ny\\n' | python main.py` runs once, then quits)."""
    while True:
        print(menu_text())
        try:
            choice = choose()
        except KeyboardInterrupt:
            choice = None
        if choice is None:
            return
        if confirm(choice):
            act(choice)


def act(choice):
    """Run one confirmed option: the data-changing ones under the shared run lock, the ones in RUN_LABELS with their
    failures summarized at the end."""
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
    # Imports are inside each branch, so each option loads only what it needs
    match choice:
        case "1":
            from backend.app.launcher import start_app
            start_app()
        case "2":
            from backend.app.launcher import startup_frontend_and_backend
            startup_frontend_and_backend()
        case "3":
            from backend.pipeline.run_update import update_all_sources
            update_all_sources()
        case "4":
            from backend.pipeline import update_log
            from backend.db import get_engine
            sources = update_log.retry_sources(get_engine())
            if not sources:
                print("Nothing to update: no source failed in its last update and every source has been checked.")
                return
            print("Updating: " + ", ".join(update_log.LABELS[k] for k in sources))
            from backend.pipeline.run_update import update_all_sources
            update_all_sources(sources)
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
            from backend.pipeline.step5_monthly.monthly import export_monthly_to_db
            export_monthly_to_db()
        case "7":
            from backend.pipeline.step5_monthly.monthly import export_monthly_to_db, check_export_settings
            check_export_settings()  # first, so a wrong setting doesn't cost a whole update
            from backend.pipeline.run_update import update_all_sources
            update_all_sources()
            export_monthly_to_db(rebuild=False)  # the update just stored it
        case "8":
            from backend.db.connection import check_connection
            check_connection()
        case "9":
            from backend.db.catalog import list_tables
            list_tables()
        case "10":
            from backend.db.health import print_health
            print_health()
        case _:
            print("Not a valid input.")


if __name__ == "__main__":
    # Piped output on Windows defaults to cp1252, which cannot print "→" or "m³": print UTF-8 instead of crashing
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
