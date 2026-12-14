"""
================================================================================
 run_all.py - GRADE THE WHOLE CAPSTONE IN ONE RUN
================================================================================

THIS IS THE FILE TO RUN. Non-technical users: don't run it directly, just
double-click the launcher for their computer - RUN_ME.bat on Windows,
RUN_ME.command on a Mac - which checks Python, installs what is missing, and
starts this script. Everything here is plain cross-platform Python; the two
launchers are the only OS-specific pieces.

WHAT IT DOES
------------
  1. Logs in once to discover which of the roster's vaults you can see.
  2. For EACH student's vault: one login, then all 9 lessons' checks run
     against that single session - the whole capstone, 17 checks, in one pass.
     (Running the 9 lesson scripts separately means 9 logins per student;
     this is the same grading logic with a fraction of the round trips.)
  3. Prints a live, colour-coded log as it goes, so you can watch it work.
  4. Writes ONE Excel report + ONE CSV into the Results\\ folder.

WHY THE LESSON FILES ARE STILL SEPARATE
---------------------------------------
Zero grading logic lives here. Each lessonN_checker.py still owns its own
checks and can still be run on its own (`py lesson4_checker.py`) to re-check
one lesson. This file only imports their CHECK_LABELS + check_vault and
sequences them. Add a lesson10_checker.py and add one line to LESSONS below.

ERROR HANDLING (deliberate)
---------------------------
  - A vault that fails to log in     -> that student's whole row is ERROR,
                                        the run continues to the next student.
  - A lesson that throws mid-vault   -> only THAT lesson's checks go ERROR,
                                        the remaining lessons still run.
  - Ctrl+C                           -> stops cleanly and still writes the
                                        report for the students done so far.
Nothing partial is silently dropped: an ERROR is always visible as ERROR.
================================================================================
"""

import datetime
import os
import subprocess
import sys
import time

import vault_common as vc
import report_writer

import lesson1_checker
import lesson2_checker
import lesson3_checker
import lesson4_checker
import lesson5_checker
import lesson6_checker
import lesson7_checker
import lesson8_checker
import lesson9_checker

# The whole capstone, in teaching order. To add a lesson: write its checker
# the same way as the others and add one line here. Nothing else changes.
LESSONS = [
    ("Lesson 1", "Document type, field, template & dependency", lesson1_checker),
    ("Lesson 2", "Notification, role, lifecycle & workflow",     lesson2_checker),
    ("Lesson 3", "NDA document created and signed",              lesson3_checker),
    ("Lesson 4", "Contractor object fields & page layout",       lesson4_checker),
    ("Lesson 5", "Contractor Onboarding workflow",               lesson5_checker),
    ("Lesson 6", "Lisa Limited contractor record",               lesson6_checker),
    ("Lesson 7", "Contractor Documents report",                  lesson7_checker),
    ("Lesson 8", "Contractor Data Insights dashboard",           lesson8_checker),
    ("Lesson 9", "Permission set, profile & group security",     lesson9_checker),
]

LINE = "=" * 78
THIN = "-" * 78


# ------------------------------------------------------------------- colours
def _enable_colour():
    """
    Turn on ANSI colour in the Windows console if we can. Returns True on
    success. Colour is a nicety - if anything here fails we print plain text
    rather than spraying escape codes across the log.
    """
    if not sys.stdout.isatty():
        return False
    if os.name != "nt":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        # -11 = STD_OUTPUT_HANDLE, 0x0004 = ENABLE_VIRTUAL_TERMINAL_PROCESSING
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


COLOUR = _enable_colour()
_CODES = {"PASS": "\033[92m", "REVIEW": "\033[93m", "FAIL": "\033[91m",
          "ERROR": "\033[90m", "HEAD": "\033[96m", "BOLD": "\033[1m",
          "DIM": "\033[90m", "OFF": "\033[0m"}


def c(text, key):
    """Colour `text` with style `key`, or return it untouched if no colour."""
    return f"{_CODES[key]}{text}{_CODES['OFF']}" if COLOUR else text


def shorten(text, width):
    """One-line, length-capped version of an evidence string for the console."""
    text = " ".join(str(text or "").split())
    return text if len(text) <= width else text[:width - 3] + "..."


def open_file(path):
    """
    Open a file in whatever app the operating system uses for it - Excel on
    both platforms, in practice. Windows, macOS and Linux each need a
    different call. Returns '' on success or the error text on failure;
    failing to open the report is never fatal, the path is always printed.
    """
    try:
        if os.name == "nt":
            os.startfile(path)                                  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.run(["open", path], check=True)          # macOS
        else:
            subprocess.run(["xdg-open", path], check=True)      # Linux
        return ""
    except Exception as e:
        return str(e)


# ------------------------------------------------------------- check catalogue
def build_catalogue():
    """
    Flatten the LESSONS list into the report's column order.

    Returns (columns, check_index, plan) where
      columns     : ordered list of column labels ("L1.1 NDA Classification", ...)
      check_index : {column label -> "Lesson 1 - Document type, field, ..."}
      plan        : [(lesson_no, title, subtitle, module, [(key, column), ...])]
    """
    columns, check_index, plan = [], {}, []
    for n, (title, subtitle, module) in enumerate(LESSONS, start=1):
        pairs = [(key, label) for key, label in module.CHECK_LABELS.items()]
        for _, label in pairs:
            columns.append(label)
            check_index[label] = f"{title} - {subtitle}"
        plan.append((n, title, subtitle, module, pairs))
    return columns, check_index, plan


# --------------------------------------------------------------- the main run
def grade_vault(vault, plan, columns):
    """
    Grade every lesson in ONE student's vault using ONE session.

    Returns {column label: (STATUS, evidence)} covering every column - a
    lesson that blows up contributes ERROR entries rather than gaps, so the
    report never has a hole you could mistake for a pass.
    """
    checks = {}
    try:
        session = vc.login_to_vault(vault)
    except Exception as e:
        print(f"   {c('ERROR', 'ERROR')}  could not log in: {e}")
        return {col: ("ERROR", f"vault login failed: {e}") for col in columns}

    api_base = vault.get("url")
    for _, title, subtitle, module, pairs in plan:
        print(f"   {c(title, 'HEAD')}  {c(subtitle, 'DIM')}")
        try:
            res = module.check_vault(api_base, session)
        except Exception as e:
            # One lesson failing must not cost the student the other eight.
            for _, label in pairs:
                checks[label] = ("ERROR", f"check could not run: {e}")
                print(f"      {c('ERROR  ', 'ERROR')} {label:<46} "
                      f"{shorten(e, 56)}")
            continue
        for key, label in pairs:
            status, info = res.get(key, ("ERROR", "check returned no result"))
            checks[label] = (status, info)
            print(f"      {c(f'{status:<7}', status)} {label:<46} "
                  f"{c(shorten(info, 56), 'DIM')}")
    return checks


def main():
    # Force line buffering so the live log appears as it happens even when
    # the output is piped to a file (in a normal console window Python does
    # this anyway - this just guarantees it everywhere).
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass

    run_started = datetime.datetime.now()
    columns, check_index, plan = build_catalogue()

    print()
    print(c(LINE, "HEAD"))
    print(c("  VEEVA VAULT CAPSTONE GRADER", "BOLD"))
    print("  Vault Platform Technical Foundations (2026 Update)")
    print(c(LINE, "HEAD"))
    print(f"  Started      : {run_started:%d %b %Y  %H:%M}")
    print(f"  Roster       : {len(vc.STUDENTS)} student(s) in students.json")
    print(f"  Grading      : {len(LESSONS)} lessons, {len(columns)} checks each")
    print(f"  Signed in as : {vc.USERNAME}")
    print()

    sel, missing, total = vc.discover_vaults()
    print(f"Found {total} vault(s) on this account; {len(sel)} match the roster:")
    for v in sel:
        print(f"   - {v.get('name'):<10} {v['student']}")
    if missing:
        print()
        print(c("WARNING - these roster vaults are NOT visible to this account:", "REVIEW"))
        print(f"   {', '.join(missing)}")
        print("   They will be left out of the report. Check the spelling in "
              "students.json,")
        print("   or ask for access to those vaults, then run again.")

    if vc.LIST_ONLY:
        print()
        print(c('"list_only" is set to true in credentials.json, so nothing was '
                'graded.', "REVIEW"))
        print('Open credentials.json, change it to  "list_only": false,  save, '
              'and run again.')
        return 0
    if not sel:
        vc.die("No vaults matched the roster - check students.json against the "
               "list above.")

    rows = []
    interrupted = False
    for i, vault in enumerate(sel, start=1):
        header = f"[{i}/{len(sel)}]  {vault.get('name')}  -  {vault['student']}"
        print()
        print(c(THIN, "HEAD"))
        print(c(header, "BOLD"))
        print(c(THIN, "HEAD"))
        started = time.time()
        try:
            checks = grade_vault(vault, plan, columns)
        except KeyboardInterrupt:
            interrupted = True
            print()
            print(c("Stopped by the user (Ctrl+C). Writing a report for the "
                    "students graded so far...", "REVIEW"))
            break

        rows.append({"vault": vault.get("name"), "student": vault["student"],
                     "checks": checks})
        tally = {"PASS": 0, "REVIEW": 0, "FAIL": 0, "ERROR": 0}
        for status, _ in checks.values():
            tally[status] = tally.get(status, 0) + 1
        print(f"   {c('RESULT', 'BOLD')}  "
              f"{c(str(tally['PASS']) + ' pass', 'PASS')}, "
              f"{c(str(tally['REVIEW']) + ' review', 'REVIEW')}, "
              f"{c(str(tally['FAIL']) + ' fail', 'FAIL')}"
              + (f", {c(str(tally['ERROR']) + ' error', 'ERROR')}"
                 if tally["ERROR"] else "")
              + f"   ({time.time() - started:.0f}s)")

    if not rows:
        print()
        print(c("No students were graded, so no report was written.", "FAIL"))
        return 1

    # ------------------------------------------------------------- summary --
    print()
    print(c(LINE, "HEAD"))
    print(c("  RESULTS", "BOLD"))
    print(c(LINE, "HEAD"))
    print(f"  {'Vault':<10} {'Student':<26} {'Pass':>5} {'Review':>7} "
          f"{'Fail':>5} {'Score':>7}")
    print(f"  {THIN[:74]}")
    for r in rows:
        tally = {"PASS": 0, "REVIEW": 0, "FAIL": 0, "ERROR": 0}
        for status, _ in r["checks"].values():
            tally[status] = tally.get(status, 0) + 1
        pct = round(100.0 * tally["PASS"] / len(columns))
        passed = c("%5d" % tally["PASS"], "PASS")
        review = c("%7d" % tally["REVIEW"], "REVIEW")
        failed = c("%5d" % tally["FAIL"], "FAIL")
        print(f"  {r['vault']:<10} {r['student'][:26]:<26} "
              f"{passed} {review} {failed} {pct:>6}%")

    review_total = sum(1 for r in rows for s, _ in r["checks"].values()
                       if s == "REVIEW")
    error_total = sum(1 for r in rows for s, _ in r["checks"].values()
                      if s == "ERROR")

    xlsx, csv_path, note = report_writer.write_reports(rows, columns,
                                                       check_index, run_started)
    print()
    print(c("REPORT SAVED", "BOLD"))
    if xlsx:
        print(f"   Excel : {xlsx}")
    print(f"   CSV   : {csv_path}")
    if note:
        print(f"   {c(note, 'REVIEW')}")
    print()
    print(f"   Score % counts PASS only. {review_total} check(s) came back "
          f"{c('REVIEW', 'REVIEW')} across the cohort")
    print("   - open the Details sheet, filter Status = REVIEW, and look at "
          "those in the vault.")
    if error_total:
        print(f"   {c(str(error_total) + ' check(s) returned ERROR', 'ERROR')} "
              "(a tool/connection problem, not a student problem) - re-run to "
              "retry them.")
    if interrupted:
        print(f"   {c('NOTE: the run was stopped early', 'REVIEW')} - this "
              "report covers only the students listed above.")

    # Offer to open the workbook - a non-technical user should not have to go
    # hunting through folders for it.
    if xlsx and sys.stdin.isatty():
        try:
            answer = input("\nOpen the Excel report now? [Y/n]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = "n"
        if answer in ("", "y", "yes"):
            error = open_file(xlsx)
            if error:
                print(f"   Could not open it automatically ({error}). Open it "
                      "from the path above.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(1)
