"""
================================================================================
 lesson5_checker.py - Lesson 5 check (uses vault_common.py for all plumbing)
================================================================================

THE ONE CHECK (from the corrected checklist / project.txt):

  L5.1  The Contractor Onboarding Workflow exists.

WHY EXISTENCE IS THE RIGHT BAR HERE (contrast with Lesson 2)
-----------------------------------------------------------
Lesson 2's "Contractor NDA" workflow PRE-EXISTS in the course - students
only edit it - so there we had to inspect its INTERNALS (existence proved
nothing). This Lesson 5 workflow is CREATED FROM SCRATCH by the student, so
its mere existence, correctly labeled, is the graded deliverable. We match
BY LABEL, never API name.

GROUND TRUTH (validated in Toolbox, LAB-2724):
    Objectworkflow contractor_onboarding__c -> label('Contractor Onboarding')
    Appears in the census as component_type__v = 'Objectworkflow'.
    (Bonus per checklist, NOT graded here: the workflow introduces two new
    lifecycle states, Supporting Products / Ineligible - a deeper check if
    ever wanted.)

GRADING RULE
------------
  PASS    an Objectworkflow labeled "Contractor Onboarding" exists
  REVIEW  no exact label, but a workflow whose label contains both
          "contractor" and "onboarding" exists (naming variance) -> human eyes
  FAIL    no such workflow

RUN:  py lesson5_checker.py
================================================================================
"""

import vault_common as vc

CHECK_LABELS = {
    "1_onboarding_workflow": "L5.1 Contractor Onboarding Workflow",
}


def check_vault(api_base, session):
    """Run the Lesson 5 check in one vault; return {key: (STATUS, info)}."""
    res = {}

    # Pull all object workflows with labels; match in Python (no name filter
    # - same reasoning as every other lesson: labels, not API names).
    workflows = vc.vql(api_base, session,
                       "SELECT component_name__v, component_type__v, label__v "
                       "FROM vault_component__v "
                       "WHERE component_type__v = 'Objectworkflow'")

    exact = next((w for w in workflows
                  if vc.norm(w.get("label__v")) == "contractor onboarding"), None)
    if exact:
        res["1_onboarding_workflow"] = ("PASS", exact["component_name__v"])
    else:
        # Naming variance: label carries both key words but isn't exact.
        near = [w for w in workflows
                if "contractor" in vc.norm(w.get("label__v"))
                and "onboarding" in vc.norm(w.get("label__v"))]
        if near:
            labels = ", ".join(f"{w.get('label__v')} ({w['component_name__v']})"
                               for w in near[:5])
            res["1_onboarding_workflow"] = ("REVIEW", f"no exact 'Contractor "
                                                      f"Onboarding' label; similar: "
                                                      f"{labels} - verify manually")
        else:
            res["1_onboarding_workflow"] = ("FAIL", "no Objectworkflow labeled "
                                                    "'Contractor Onboarding' found")
    return res


if __name__ == "__main__":
    vc.run_lesson("lesson5", CHECK_LABELS, check_vault)
