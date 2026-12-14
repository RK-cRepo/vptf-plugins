r"""
================================================================================
 report_writer.py - turns grading results into the files a human reads
================================================================================

WHAT IT PRODUCES (both land in the Results\ folder, timestamped so a re-run
never overwrites or fights an Excel file you still have open):

  Capstone_Results_<date>_<time>.xlsx   <- the one to open. Four sheets:
      1. Summary      one row per student, one colour-coded column per check,
                      plus PASS/REVIEW/FAIL counts and a score %.
      2. Details      one row per student PER CHECK, with the evidence text
                      that explains WHY it passed or failed.
      3. By Lesson    cohort view: for each check, how many students passed,
                      need review, or failed - shows which task the class
                      struggled with.
      4. How to Read  plain-English legend + the manual-verification notes.

  Capstone_Results_<date>_<time>.csv    <- same grid as the Summary sheet,
                                           for anyone who prefers plain CSV.

DEPENDENCY NOTE
---------------
The Excel file needs `openpyxl`. RUN_ME.bat installs it automatically. If it
is genuinely unavailable, this module still writes the CSV and says so - it
never crashes the grading run after all that work.
================================================================================
"""

import csv
import datetime
import os

HERE = os.path.dirname(os.path.abspath(__file__))
# See vault_common.py's DATA_DIR comment: results are written outside the
# plugin's own install folder so they survive a plugin update.
DATA_DIR = os.environ.get("VPTF_GRADER_DATA_DIR", HERE)
RESULTS_DIR = os.path.join(DATA_DIR, "Results")

# Status -> (Excel fill colour, font colour). Chosen to stay readable when
# printed in greyscale as well as on screen.
STATUS_COLOURS = {
    "PASS":   ("C6EFCE", "006100"),   # green
    "REVIEW": ("FFEB9C", "9C6500"),   # amber
    "FAIL":   ("FFC7CE", "9C0006"),   # red
    "ERROR":  ("D9D9D9", "3F3F3F"),   # grey
}

LEGEND = [
    ("PASS", "Verified by the script. The student's configuration or record "
             "was found and matches what the lesson asked for. No action needed."),
    ("REVIEW", "Something close was found, but the script cannot award the "
               "mark on its own - e.g. the item is named slightly differently, "
               "or only part of the requirement is present. OPEN THE VAULT AND "
               "LOOK. The Details sheet says exactly what was found."),
    ("FAIL", "The item was not found at all, or it exists in the wrong state "
             "(for example a document created but never signed). The Details "
             "sheet names the reason."),
    ("ERROR", "The check could not run - usually the vault was unreachable, "
              "the login failed, or the API timed out. This is a TOOL problem, "
              "not a student problem. Re-run the grader for that student."),
]

MANUAL_NOTES = [
    "L2.4 NDA Workflow Content - the script confirms the due-date formula and "
    "the notification step. The Start-step participant (Contractor role) is "
    "not machine-readable; confirm it in the vault if you want full marks.",

    "L9.1 Contractor Actions PermSet + Profile - the script confirms that the "
    "permission set AND the security profile both exist. Whether the permission "
    "set is ASSIGNED to the profile cannot be read through the API - confirm "
    "that mapping in Admin > Users & Groups.",

    "L3.1 doc number (VBW-CTR-NDA-0001) and L5.1's two extra lifecycle states "
    "are course bonuses. They are reported as evidence where visible but are "
    "NOT graded.",

    "Everything is matched by LABEL, never by API name, because students "
    "invent their own API names. A student who labelled something differently "
    "shows up as REVIEW, not FAIL.",
]


def _timestamped_paths():
    """Build Results\\Capstone_Results_<date>_<time>.{xlsx,csv}."""
    os.makedirs(RESULTS_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    base = os.path.join(RESULTS_DIR, f"Capstone_Results_{stamp}")
    return base + ".xlsx", base + ".csv"


def _counts(row, columns):
    """Tally PASS/REVIEW/FAIL/ERROR for one student across every check."""
    tally = {"PASS": 0, "REVIEW": 0, "FAIL": 0, "ERROR": 0}
    for col in columns:
        status = row["checks"].get(col, ("ERROR", ""))[0]
        tally[status] = tally.get(status, 0) + 1
    return tally


# ------------------------------------------------------------------- the CSV
def write_csv(path, rows, columns):
    """
    Summary grid as plain CSV: one row per student, one column per check,
    then the tallies and the score. Mirrors the Excel Summary sheet.
    """
    header = (["Vault", "Student"] + columns
              + ["Passed", "Needs Review", "Failed", "Errors", "Score", "Score %"])
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            t = _counts(r, columns)
            total = len(columns)
            pct = round(100.0 * t["PASS"] / total) if total else 0
            w.writerow([r["vault"], r["student"]]
                       + [r["checks"].get(c, ("ERROR", ""))[0] for c in columns]
                       + [t["PASS"], t["REVIEW"], t["FAIL"], t["ERROR"],
                          f"{t['PASS']}/{total}", f"{pct}%"])
    return path


# ----------------------------------------------------------------- the Excel
def write_excel(path, rows, columns, check_index, run_started):
    """
    Write the four-sheet workbook. `check_index` maps a column label to its
    lesson title, so the Details and By Lesson sheets can group by lesson.

    Returns the path, or None if openpyxl is not installed.
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        return None

    wb = Workbook()

    title_font = Font(bold=True, size=14)
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="44546A")
    thin = Side(style="thin", color="BFBFBF")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    centre = Alignment(horizontal="center", vertical="center", wrap_text=True)
    wrap = Alignment(vertical="top", wrap_text=True)

    def style_status(cell, status):
        fill, colour = STATUS_COLOURS.get(status, STATUS_COLOURS["ERROR"])
        cell.fill = PatternFill("solid", fgColor=fill)
        cell.font = Font(bold=True, color=colour)
        cell.alignment = centre
        cell.border = box

    # ---------------------------------------------------------- 1. Summary --
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "Vault Platform Technical Foundations - Capstone Results"
    ws["A1"].font = title_font
    ws["A2"] = (f"Graded {run_started:%d %b %Y at %H:%M}   |   "
                f"{len(rows)} student(s)   |   {len(columns)} checks each   |   "
                "green = pass, amber = look at it, red = not done")
    ws["A2"].font = Font(italic=True, color="595959")

    header = (["Vault", "Student"] + columns
              + ["Passed", "Needs Review", "Failed", "Errors", "Score %"])
    head_row = 4
    for i, name in enumerate(header, start=1):
        c = ws.cell(row=head_row, column=i, value=name)
        c.font = head_font
        c.fill = head_fill
        c.alignment = centre
        c.border = box
    ws.row_dimensions[head_row].height = 46

    for n, r in enumerate(rows):
        excel_row = head_row + 1 + n
        t = _counts(r, columns)
        total = len(columns)
        ws.cell(row=excel_row, column=1, value=r["vault"]).border = box
        ws.cell(row=excel_row, column=2, value=r["student"]).border = box
        for i, col in enumerate(columns, start=3):
            status = r["checks"].get(col, ("ERROR", ""))[0]
            cell = ws.cell(row=excel_row, column=i, value=status)
            style_status(cell, status)
        base = 3 + len(columns)
        for offset, val in enumerate([t["PASS"], t["REVIEW"], t["FAIL"], t["ERROR"]]):
            c = ws.cell(row=excel_row, column=base + offset, value=val)
            c.alignment = centre
            c.border = box
        pct = ws.cell(row=excel_row, column=base + 4,
                      value=(t["PASS"] / total) if total else 0)
        pct.number_format = "0%"
        pct.alignment = centre
        pct.border = box
        pct.font = Font(bold=True)

    last_row = head_row + len(rows)
    ws.freeze_panes = ws.cell(row=head_row + 1, column=3)
    ws.auto_filter.ref = (f"A{head_row}:"
                          f"{get_column_letter(len(header))}{max(last_row, head_row)}")
    ws.column_dimensions["A"].width = 11
    ws.column_dimensions["B"].width = 26
    for i in range(3, 3 + len(columns)):
        ws.column_dimensions[get_column_letter(i)].width = 13
    for i in range(3 + len(columns), len(header) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 9

    # ---------------------------------------------------------- 2. Details --
    ws2 = wb.create_sheet("Details")
    det_header = ["Vault", "Student", "Lesson", "Check", "Status",
                  "What the grader found (evidence)"]
    for i, name in enumerate(det_header, start=1):
        c = ws2.cell(row=1, column=i, value=name)
        c.font = head_font
        c.fill = head_fill
        c.alignment = centre
        c.border = box
    row_no = 2
    for r in rows:
        for col in columns:
            status, info = r["checks"].get(col, ("ERROR", "check did not run"))
            values = [r["vault"], r["student"], check_index.get(col, ""), col,
                      status, info]
            for i, val in enumerate(values, start=1):
                c = ws2.cell(row=row_no, column=i, value=val)
                c.border = box
                c.alignment = wrap
            style_status(ws2.cell(row=row_no, column=5), status)
            row_no += 1
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:F{max(row_no - 1, 1)}"
    for letter, width in (("A", 11), ("B", 24), ("C", 34), ("D", 34),
                          ("E", 10), ("F", 95)):
        ws2.column_dimensions[letter].width = width

    # -------------------------------------------------------- 3. By Lesson --
    ws3 = wb.create_sheet("By Lesson")
    ws3["A1"] = "How the whole class did on each check"
    ws3["A1"].font = title_font
    ws3["A2"] = ("Use this to spot a task everybody struggled with - that is "
                 "usually a teaching point, not 17 careless students.")
    ws3["A2"].font = Font(italic=True, color="595959")
    les_header = ["Lesson", "Check", "Passed", "Needs Review", "Failed",
                  "Errors", "Class pass rate"]
    for i, name in enumerate(les_header, start=1):
        c = ws3.cell(row=4, column=i, value=name)
        c.font = head_font
        c.fill = head_fill
        c.alignment = centre
        c.border = box
    for n, col in enumerate(columns):
        excel_row = 5 + n
        tally = {"PASS": 0, "REVIEW": 0, "FAIL": 0, "ERROR": 0}
        for r in rows:
            s = r["checks"].get(col, ("ERROR", ""))[0]
            tally[s] = tally.get(s, 0) + 1
        vals = [check_index.get(col, ""), col, tally["PASS"], tally["REVIEW"],
                tally["FAIL"], tally["ERROR"]]
        for i, val in enumerate(vals, start=1):
            c = ws3.cell(row=excel_row, column=i, value=val)
            c.border = box
            c.alignment = wrap if i <= 2 else centre
        rate = ws3.cell(row=excel_row, column=7,
                        value=(tally["PASS"] / len(rows)) if rows else 0)
        rate.number_format = "0%"
        rate.alignment = centre
        rate.border = box
        rate.font = Font(bold=True)
    ws3.freeze_panes = "A5"
    for letter, width in (("A", 34), ("B", 36), ("C", 10), ("D", 14),
                          ("E", 10), ("F", 9), ("G", 15)):
        ws3.column_dimensions[letter].width = width

    # ------------------------------------------------------ 4. How to Read --
    ws4 = wb.create_sheet("How to Read")
    ws4["A1"] = "How to read this report"
    ws4["A1"].font = title_font
    line = 3
    ws4.cell(row=line, column=1, value="The four statuses").font = Font(bold=True, size=12)
    line += 1
    for status, meaning in LEGEND:
        c = ws4.cell(row=line, column=1, value=status)
        style_status(c, status)
        m = ws4.cell(row=line, column=2, value=meaning)
        m.alignment = wrap
        ws4.row_dimensions[line].height = 46
        line += 1

    line += 1
    ws4.cell(row=line, column=1,
             value="Things the script cannot check for you").font = Font(bold=True, size=12)
    line += 1
    for note in MANUAL_NOTES:
        c = ws4.cell(row=line, column=2, value=note)
        c.alignment = wrap
        ws4.row_dimensions[line].height = 46
        line += 1

    line += 1
    ws4.cell(row=line, column=1, value="The other sheets").font = Font(bold=True, size=12)
    line += 1
    for name, what in (
        ("Summary", "One row per student. Scan the colours; the Score % counts "
                    "PASS only, so amber REVIEW cells are NOT counted as passes "
                    "until you have looked at them."),
        ("Details", "One row per student per check, with the evidence text. "
                    "Filter Status = REVIEW to get your to-do list."),
        ("By Lesson", "One row per check across the whole class - shows which "
                      "task the cohort found hardest."),
    ):
        ws4.cell(row=line, column=1, value=name).font = Font(bold=True)
        c = ws4.cell(row=line, column=2, value=what)
        c.alignment = wrap
        ws4.row_dimensions[line].height = 46
        line += 1

    ws4.column_dimensions["A"].width = 16
    ws4.column_dimensions["B"].width = 110

    wb.save(path)
    return path


def write_reports(rows, columns, check_index, run_started):
    """
    Write both files and return (xlsx_path_or_None, csv_path, note).
    `note` is a human-readable warning when the Excel file was skipped.
    """
    xlsx_path, csv_path = _timestamped_paths()
    write_csv(csv_path, rows, columns)
    note = ""
    try:
        written = write_excel(xlsx_path, rows, columns, check_index, run_started)
    except Exception as e:                      # never lose a run over formatting
        written, note = None, f"Excel report could not be written ({e})."
    if written is None and not note:
        note = ("Excel report skipped - the 'openpyxl' library is not installed. "
                "Run RUN_ME.bat (it installs it automatically) or run:  "
                "py -m pip install openpyxl")
    return written, csv_path, note
