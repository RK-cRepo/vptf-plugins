"""
================================================================================
 lesson8_checker.py - Lesson 8 check (uses vault_common.py for all plumbing)
================================================================================

THE ONE CHECK (from the corrected checklist / project.txt):

  L8.1  The "Contractor Data Insights" dashboard exists AND has the student-
        added component "Contractor Documents and Status" (bringing it to 4
        charts total).

CORRECTION BAKED IN (vs. the original checklist)
------------------------------------------------
  - The dashboard's real label is "Contractor Data Insights" (NOT
    "Contractor Insights").
  - The dashboard PRE-EXISTS with 3 charts; the student ADDS one:
    "Contractor Documents and Status" (a Column chart). "4 components" = the
    3 pre-existing + the 1 added.

GROUND TRUTH (validated in Toolbox, LAB-2724): the Dashboard MDL's
dashboard_markup lists every chart as a <vault:chart ... label="..."> element.
The completed vault shows exactly 4:
    "Number of Contractors", "Product Support by Area of Specialty",
    "Contractors by Area of Specialty", and the added
    "Contractor Documents and Status".
So we can both COUNT the charts and CONFIRM the added one by label.

GRADING RULE (as requested)
---------------------------
  PASS    dashboard exists, has >= 4 charts, AND the "Contractor Documents
          and Status" chart is present (the actual deliverable)
  REVIEW  dashboard exists but has fewer than 4 charts, OR the added chart
          isn't found -> the student likely didn't add the component; needs
          a human glance (message reports the count and whether the added
          chart was seen)
  FAIL    no "Contractor Data Insights" dashboard at all

RUN:  py lesson8_checker.py
================================================================================
"""

import re
import vault_common as vc

CHECK_LABELS = {
    "1_dashboard": "L8.1 Contractor Data Insights Dashboard",
}


def check_vault(api_base, session):
    """Run the Lesson 8 check in one vault; return {key: (STATUS, info)}."""
    res = {}

    # Find the dashboard by label from the census (labels, not API names).
    dashboards = vc.vql(api_base, session,
                        "SELECT component_name__v, component_type__v, label__v "
                        "FROM vault_component__v "
                        "WHERE component_type__v = 'Dashboard'")

    dash = next((d for d in dashboards
                 if vc.norm(d.get("label__v")) == "contractor data insights"), None)
    if dash is None:
        # naming variance safety net
        near = next((d for d in dashboards
                     if "contractor" in vc.norm(d.get("label__v"))
                     and "insight" in vc.norm(d.get("label__v"))), None)
        if near:
            dash = near
        else:
            res["1_dashboard"] = ("FAIL", "no Dashboard labeled 'Contractor Data "
                                          "Insights' found")
            return res

    # Pull the dashboard MDL and inspect its charts.
    mdl = vc.mdl_get(api_base, session, f"Dashboard.{dash['component_name__v']}")
    if not mdl.strip():
        res["1_dashboard"] = ("REVIEW", f"dashboard exists ({dash['component_name__v']}) "
                                        "but its MDL could not be retrieved - count "
                                        "its components manually")
        return res

    # Count chart elements. Each dashboard component is a <vault:chart ...>.
    chart_count = len(re.findall(r"<vault:chart\b", mdl))

    # Confirm the ADDED component by label - this is the true deliverable.
    # In the markup it appears as: label="Contractor Documents and Status"
    added_present = "contractor documents and status" in mdl.lower()

    if chart_count >= 4 and added_present:
        res["1_dashboard"] = ("PASS", f"{chart_count} components incl. "
                                      "'Contractor Documents and Status'")
    elif added_present:
        # Added chart present but total < 4 (a pre-existing one was removed?).
        res["1_dashboard"] = ("REVIEW", f"added 'Contractor Documents and Status' "
                                        f"chart is present but only {chart_count} "
                                        "components total (expected 4) - verify")
    else:
        # The student didn't add the required component.
        res["1_dashboard"] = ("REVIEW", f"dashboard exists with {chart_count} "
                                        "component(s) but the added 'Contractor "
                                        "Documents and Status' chart was NOT found "
                                        "- likely not added; verify manually")
    return res


if __name__ == "__main__":
    vc.run_lesson("lesson8", CHECK_LABELS, check_vault)
