import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)

MENU = """
Atlas by Chirality — Oil & Gas E&P Tool
  1  Update data sources, then email the operator report
  2  Start the web control panel (backend :8000, frontend :3000)
  3  Update data sources only
  4  Email the operator report only (uses the existing data)
  5  Export the operator and company summaries to CSV, all rows and the target list, plus each target's
     monthly series (data/exports/)
  6  Check the database connection (changes nothing)
  7  List the database tables: rows, last update and what each holds (changes nothing)
"""


# Menu actions whose failures are summarized at the end, with the option to email the error report
RUN_LABELS = {"1": "update + report (menu 1)", "3": "update (menu 3)", "4": "report (menu 4)", "5": "export (menu 5)"}


def main():
    print(MENU)
    choice = input("What would you like to do? ").strip()
    if choice not in RUN_LABELS:
        return run(choice)
    from backend import alerts
    alerts.start_run()
    try:
        run(choice)
    except Exception as e:  # a failure that stopped the action (a failed source never does)
        failure = alerts.record(RUN_LABELS[choice].split(" (")[0], e)
        print(f"\nStopped: {failure.line()}")
    alerts.finish_run(RUN_LABELS[choice])


def run(choice):
    # Imports are inside each branch so the web UI doesn't load the embedding model twice
    match choice:
        case "1":
            from backend.report import run_email_report
            run_email_report()
        case "2":
            from backend.web.launcher import startup_frontend_and_backend
            startup_frontend_and_backend()
        case "3":
            from backend.pipeline.update import update_all_sources
            update_all_sources()
        case "4":
            from backend.report import run_email_report
            run_email_report(update_data=False)
        case "5":
            from backend.pipeline.gold.operator_summary import export_csv, export_target_csv
            from backend.pipeline.gold.monthly import export_monthly
            from backend.targets import load_target_operators
            export_csv()
            export_target_csv(load_target_operators())
            export_monthly(load_target_operators())
        case "6":
            from backend.db_connection import check_connection
            check_connection()
        case "7":
            from backend.db_tables import list_tables
            list_tables()
        case _:
            print("Not a valid input.")


if __name__ == "__main__":
    main()
