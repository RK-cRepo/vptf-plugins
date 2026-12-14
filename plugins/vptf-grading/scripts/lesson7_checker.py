"""
================================================================================
 lesson7_checker.py - Lesson 7 check (uses vault_common.py for all plumbing)
================================================================================

THE ONE CHECK (from the corrected checklist / project.txt):

  L7.1  The "Contractor Documents by Contractor" report exists.

WHY EXISTENCE IS THE RIGHT BAR (same reasoning as Lesson 5)
----------------------------------------------------------
The report is BUILT FROM SCRATCH by the student, so its correct existence -
labeled "Contractor Documents by Contractor" - is the graded deliverable.
We match BY LABEL, never API name. (The report's internals - columns,
filters, grouping - are intentionally NOT graded: the row count and column
set legitimately vary with how many documents a student created, so an
internals check would false-FAIL working-but-cosmetically-different reports.
If a stricter tier is ever wanted, the report MDL definition() exposes the
select columns, WHERE filters, and grouping for inspection.)

GROUND TRUTH (validated in Toolbox, LAB-2724):
    Report contractor_documents_by_contractor__c
    -> label('Contractor Documents by Contractor'), format('tabular')
    Appears in the census as component_type__v = 'Report'.

GRADING RULE
------------
  PASS    a Report labeled "Contractor Documents by Contractor" exists
  REVIEW  no exact label, but a Report whose label contains both
          "contractor" and "documents" exists (naming variance) -> human eyes
  FAIL    no such report

RUN:  py lesson7_checker.py
================================================================================
"""

import vault_common as vc

CHECK_LABELS = {
    "1_report": "L7.1 Contractor Documents by Contractor Report",
}


def check_vault(api_base, session):
    """Run the Lesson 7 check in one vault; return {key: (STATUS, info)}."""
    res = {}

    # Pull all Report components with labels; match in Python (labels, not
    # API names - same rule as every other lesson).
    reports = vc.vql(api_base, session,
                     "SELECT component_name__v, component_type__v, label__v "
                     "FROM vault_component__v "
                     "WHERE component_type__v = 'Report'")

    exact = next((r for r in reports
                  if vc.norm(r.get("label__v")) == "contractor documents by contractor"),
                 None)
    if exact:
        res["1_report"] = ("PASS", exact["component_name__v"])
    else:
        # Naming variance: both key words present but not the exact label.
        near = [r for r in reports
                if "contractor" in vc.norm(r.get("label__v"))
                and "documents" in vc.norm(r.get("label__v"))]
        if near:
            labels = ", ".join(f"{r.get('label__v')} ({r['component_name__v']})"
                               for r in near[:5])
            res["1_report"] = ("REVIEW", f"no exact 'Contractor Documents by "
                                         f"Contractor' label; similar: {labels} "
                                         "- verify manually")
        else:
            res["1_report"] = ("FAIL", "no Report labeled 'Contractor Documents "
                                       "by Contractor' found")
    return res


if __name__ == "__main__":
    vc.run_lesson("lesson7", CHECK_LABELS, check_vault)
