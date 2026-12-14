"""
================================================================================
 lesson6_checker.py - Lesson 6 check (uses vault_common.py for all plumbing)
================================================================================

THE ONE CHECK (from the corrected checklist / project.txt):

  L6.1  A Contractor record for "Lisa Limited" exists AND is in the
        "In Processing" lifecycle state.

WHY THIS IS A *DATA* CHECK (like Lesson 3)
------------------------------------------
This grades a real object RECORD in the contractor__c object, not
configuration. The student creates the Lisa Limited contractor and advances
it (via their onboarding workflow) to the In Processing state.

GROUND TRUTH (validated in Toolbox, LAB-2724):
    SELECT id, name__v, state__v FROM contractor__c
    -> "Dynamic Staffing Solutions-Lisa Limited-000001" | in_processing_state__c
Two facts this proved, both of which shape the code:
  1. state__v returns the STATE'S API NAME (in_processing_state__c), NOT its
     label ("In Processing"). So we match the state by that __c value. This
     is a legitimate API-name match: state__v simply doesn't return a label.
  2. name__v is auto-formatted "{company}-{contractor}-{number}", so "Lisa"
     is only a SUBSTRING. We pull all records (the object is tiny - 8 rows in
     the test vault) and substring-match in Python - which also sidesteps the
     CONTAINS-encoding issue we hit in Lesson 3.

GRADING RULE
------------
  PASS    a "Lisa Limited" record exists AND state is in_processing_state__c
  FAIL    record exists but in another state -> message NAMES the state,
          because the student created the record but didn't advance it
  FAIL    no Lisa record at all -> Lesson 6 not attempted

RUN:  py lesson6_checker.py
================================================================================
"""

import vault_common as vc

CHECK_LABELS = {
    "1_lisa_in_processing": "L6.1 Lisa Limited In Processing",
}

# The In Processing state's API name, as returned by state__v (ground truth).
# We also accept a couple of normalized variants defensively.
IN_PROCESSING_VALUES = {"in_processing_state__c", "in_processing__c"}


def check_vault(api_base, session):
    """Run the Lesson 6 check in one vault; return {key: (STATUS, info)}."""
    res = {}

    # Pull all contractor records (tiny object) and match in Python. Degrade
    # gracefully if state__v isn't selectable in some vault: fall back to
    # id + name only, which still lets us report existence.
    try:
        rows = vc.vql(api_base, session,
                      "SELECT id, name__v, state__v FROM contractor__c")
        have_state = True
    except RuntimeError:
        rows = vc.vql(api_base, session,
                      "SELECT id, name__v FROM contractor__c")
        have_state = False

    # "lisa" + "limited" as the anchor - the record name is
    # "{company}-Lisa Limited-{num}", so both words appear. Requiring both
    # (not just "lisa") avoids matching some unrelated Lisa.
    lisas = [r for r in rows
             if "lisa" in vc.norm(r.get("name__v"))
             and "limited" in vc.norm(r.get("name__v"))]

    if not lisas:
        res["1_lisa_in_processing"] = ("FAIL", "no Contractor record for "
                                               "'Lisa Limited' found - Lesson 6 "
                                               "not attempted")
        return res

    if not have_state:
        # We can prove the record exists but can't read its state.
        names = ", ".join(r.get("name__v") for r in lisas[:3])
        res["1_lisa_in_processing"] = ("REVIEW", f"Lisa Limited record exists "
                                                 f"({names}) but state__v not "
                                                 "readable - verify state manually")
        return res

    # A record in the In Processing state anywhere among matches = done.
    in_proc = next((r for r in lisas
                    if vc.norm(r.get("state__v")) in IN_PROCESSING_VALUES), None)
    if in_proc:
        res["1_lisa_in_processing"] = ("PASS", f"{in_proc.get('name__v')} in "
                                               "In Processing "
                                               f"({in_proc.get('state__v')})")
    else:
        states = ", ".join(f"{r.get('name__v')} in '{r.get('state__v')}'"
                           for r in lisas[:5])
        res["1_lisa_in_processing"] = ("FAIL", f"Lisa Limited found but not in "
                                               f"In Processing: {states} - record "
                                               "not advanced to that state")
    return res


if __name__ == "__main__":
    vc.run_lesson("lesson6", CHECK_LABELS, check_vault)
