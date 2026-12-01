"""Clear BudgetWise v2 for the next test, keeping a copy of the run that just finished.

    python reset.py                     save this run, then empty the app
    python reset.py --note "panel 1"    the same, with a label on the saved folder
    python reset.py --keep              save a copy but leave the app as it is
    python reset.py --list              show every saved session, newest last

Stop the app first if it is running, so nothing is written while the copy is made.
Saved runs go in testing/. Nothing there is committed to git.
"""

from __future__ import annotations

import argparse
import sys

from bw import ai, archive, db, devlog  # importing bw.ai is what reads the .env files


def show_list() -> int:
    rows = archive.sessions()
    if not rows:
        print("No sessions saved yet. Run 'python reset.py' after a test to save one.")
        return 0
    print(archive.history_markdown(rows))
    print(f"Folder: {archive.DIR}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Save this test run and start the app fresh."
    )
    p.add_argument("--note", default=None, help="a short label for the saved folder")
    p.add_argument(
        "--keep", action="store_true", help="save a copy but do not empty the app"
    )
    p.add_argument(
        "--list", action="store_true", dest="show", help="show every saved session"
    )
    a = p.parse_args(argv)

    if a.show:
        return show_list()

    if not db.db_path().is_file():
        print(
            f"There is no database yet at {db.db_path()}, so there is nothing to save."
        )
        print("The app makes it the first time it runs.")
        return 0

    before = archive.summarize()
    rows = before["data"]["counts"]["spending"] + before["data"]["counts"]["income"]
    s = archive.snapshot(a.note, clear=not a.keep)

    if not s["saved"]:
        print("The app was already empty, so there was nothing to save.")
    else:
        folder = archive.DIR / s["folder"]
        print(f"Saved session {s['number']} to {folder}")
        print(
            f"  {rows} entries, {s['ai']['turns']} AI turns"
            + (
                ""
                if s["dev_log_was_on"]
                else "  (the developer log was off, so no AI numbers)"
            )
        )
        if not devlog.enabled():
            print(
                "  To record the AI next time, set BUDGETWISE_DEVLOG=1 before starting the app."
            )
        print(f"  Read {folder / 'summary.md'} for this run,")
        print(f"  or {archive.DIR / 'README.md'} to compare every run.")
    if a.keep:
        print("\nThe app was left as it is (--keep).")
    else:
        print(
            "\nThe app is now empty. Start it with 'python run.py' and it opens at the setup screens."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
