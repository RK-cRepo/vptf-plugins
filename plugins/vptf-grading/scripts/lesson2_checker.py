"""
================================================================================
 lesson2_checker.py - Lesson 2 checks (uses vault_common.py for all plumbing)
================================================================================

THE FOUR CHECKS (from the corrected checklist / project.txt audit):

  L2.1  Contractor NDA Results Notification
        VQL: a Notificationtemplate component labeled "Contractor NDA Results".
        (Proven queryable in the test vault: contractor_nda_results__c.)

  L2.2  Contractor Application Role
        NEW PATTERN: application roles are NOT components - they are records
        of the application_role__v OBJECT. So this is a plain object query:
            SELECT id, name__v, label__v FROM application_role__v
        PASS if a role is labeled "Contractor". The project text explicitly
        instructs "Label it Contractor and name it contractor__c", so a
        name__v == contractor__c match is an acceptable fallback - one of
        the rare cases where an API-name match is legitimate, because the
        course dictates the exact name.

  L2.3  Contractor NDA Lifecycle (a RENAME, which makes labels perfect here)
        Students rename the pre-existing "Capstone" lifecycle to
        "Contractor NDA Lifecycle". VQL: Doclifecycle labeled
        "Contractor NDA Lifecycle" -> PASS. If instead a lifecycle still
        labeled "Capstone" exists -> FAIL with the explicit reason
        "rename not done" (much more useful to the grader than a bare FAIL).

  L2.4  Contractor NDA Workflow - CONTENT check (the workflow PRE-EXISTS!)
        Existence proves nothing: the course ships the workflow and students
        only UPDATE it (Start-step participant, task due-date formula
        Workday(Workflow.start_date, 3, 1), and an added notification step
        using the Contractor NDA Results template). So:
          1. Find the Objectworkflow labeled "Contractor NDA" via VQL.
          2. MDL-GET its full definition.
          3. Look for two EVIDENCE MARKERS of the student's edits:
               - the due-date formula:      "workday(" in the definition
               - the notification step:     the L2.1 template's API name
                 appears in the definition (cross-referenced by label first,
                 so student naming cannot break it - same trick as L1.4).
          Both markers -> PASS | one -> REVIEW | none -> FAIL.
        CONFIRMED: workflow definitions ARE retrievable via MDL GET (verified
        in Toolbox on a completed vault - Objectworkflow.contractor_nda__c
        returned a 7.7 kB definition, which also showed the workflow bound
        to the NDA lifecycle via document_content_lifecycle('...capstone__c')).
        The "could not retrieve definition" branch below remains as a guard
        for odd vaults, but is no longer the expected path.

RUN:  py lesson2_checker.py
      (credentials.json + students.json in the same folder, as for lesson 1;
       "list_only": true in credentials.json = dry run.)
================================================================================
"""

import vault_common as vc

CHECK_LABELS = {
    "1_notification": "L2.1 NDA Results Notification",
    "2_app_role":     "L2.2 Contractor Application Role",
    "3_lifecycle":    "L2.3 Contractor NDA Lifecycle",
    "4_workflow":     "L2.4 NDA Workflow Content",
}


def check_vault(api_base, session):
    """Run the four Lesson 2 checks in one vault; return {key: (STATUS, info)}."""
    res = {}

    # One VQL pull feeds checks 1, 3 and 4: all notification templates,
    # document lifecycles, and workflows - with labels, no name filters
    # (same reasoning as lesson 1: match labels in Python, not in VQL).
    comps = vc.vql(api_base, session,
                   "SELECT component_name__v, component_type__v, label__v "
                   "FROM vault_component__v "
                   "WHERE component_type__v LIKE 'Notificationtemplate%' "
                   "OR component_type__v LIKE 'Doclifecycle%' "
                   "OR component_type__v LIKE 'Objectworkflow%'")
    notifs = [c for c in comps if c["component_type__v"] == "Notificationtemplate"]
    lifecycles = [c for c in comps if c["component_type__v"] == "Doclifecycle"]
    workflows = [c for c in comps if c["component_type__v"] == "Objectworkflow"]

    # ---- CHECK 1: Notification template labeled "Contractor NDA Results" --
    notif = next((n for n in notifs
                  if vc.norm(n.get("label__v")) == "contractor nda results"), None)
    if notif:
        res["1_notification"] = ("PASS", notif["component_name__v"])
    else:
        # Near-miss: any custom notification mentioning contractor+nda gets
        # human eyes instead of a blind FAIL (there are 300+ built-in
        # templates, so we require BOTH words to keep the list short).
        near = [n.get("label__v") for n in notifs
                if "contractor" in vc.norm(n.get("label__v"))
                and "nda" in vc.norm(n.get("label__v"))]
        res["1_notification"] = (
            ("REVIEW", f"no exact 'Contractor NDA Results' label; similar: "
                       f"{', '.join(near[:5])} - verify manually")
            if near else
            ("FAIL", "no Notificationtemplate labeled 'Contractor NDA Results'"))

    # ---- CHECK 2: Application role (OBJECT RECORDS, not components) -------
    # GROUND TRUTH (verified in Toolbox on a completed vault): on the
    # application_role__v object, the queryable field name__v holds the
    # DISPLAY LABEL ("Contractor", "Marketing Manager"...) - the Query
    # Builder itself lists it as "Label (name__v)". So label matching here
    # means matching name__v. We still try label__v first in case some
    # vault version exposes it, and fall back gracefully if it errors.
    try:
        roles = vc.vql(api_base, session,
                       "SELECT id, name__v, label__v FROM application_role__v")
    except RuntimeError:
        roles = vc.vql(api_base, session,
                       "SELECT id, name__v FROM application_role__v")

    def role_matches(r):
        # Accept "Contractor" in either field, plus the project-dictated
        # API name contractor__c if any vault surfaces it here.
        vals = {vc.norm(r.get("label__v")), vc.norm(r.get("name__v"))}
        return "contractor" in vals or "contractor__c" in vals

    role = next((r for r in roles if role_matches(r)), None)
    if role:
        res["2_app_role"] = ("PASS", f"{role.get('label__v') or role.get('name__v')}")
    else:
        near = [r.get("label__v") or r.get("name__v") for r in roles
                if "contractor" in vc.norm(str(r.get("label__v", "")) + " "
                                           + str(r.get("name__v", "")))]
        res["2_app_role"] = (
            ("REVIEW", f"no role labeled 'Contractor'; contractor-ish roles: "
                       f"{', '.join(near[:5])} - verify manually")
            if near else
            ("FAIL", f"no application role labeled 'Contractor' "
                     f"({len(roles)} roles checked)"))

    # ---- CHECK 3: Lifecycle renamed "Capstone" -> "Contractor NDA Lifecycle"
    lc = next((l for l in lifecycles
               if vc.norm(l.get("label__v")) == "contractor nda lifecycle"), None)
    if lc:
        res["3_lifecycle"] = ("PASS", lc["component_name__v"])
    else:
        still_capstone = next((l for l in lifecycles
                               if vc.norm(l.get("label__v")) == "capstone"), None)
        if still_capstone:
            # The most diagnostic FAIL in the whole lesson: the lifecycle is
            # sitting there under its ORIGINAL name - the rename task was
            # simply not done.
            res["3_lifecycle"] = ("FAIL", f"lifecycle still labeled 'Capstone' "
                                          f"({still_capstone['component_name__v']}) "
                                          "- rename not done")
        else:
            near = [l.get("label__v") for l in lifecycles
                    if "contractor" in vc.norm(l.get("label__v"))
                    and "nda" in vc.norm(l.get("label__v"))]
            res["3_lifecycle"] = (
                ("REVIEW", f"no exact label; similar lifecycle(s): "
                           f"{', '.join(near[:5])} - verify manually")
                if near else
                ("FAIL", "no Doclifecycle labeled 'Contractor NDA Lifecycle' "
                         "(and none labeled 'Capstone' either)"))

    # ---- CHECK 4: Workflow CONTENT (pre-existing workflow, edited by student)
    # Find the workflow by label first ("Contractor NDA"), loosening to any
    # workflow whose label contains both words if the exact label is absent.
    wf = next((w for w in workflows
               if vc.norm(w.get("label__v")) == "contractor nda"), None)
    if wf is None:
        wf = next((w for w in workflows
                   if "contractor" in vc.norm(w.get("label__v"))
                   and "nda" in vc.norm(w.get("label__v"))), None)

    if wf is None:
        res["4_workflow"] = ("FAIL", "no Objectworkflow labeled 'Contractor NDA' "
                                     "- workflow missing entirely")
    else:
        mdl = vc.mdl_get(api_base, session,
                         f"Objectworkflow.{wf['component_name__v']}")
        if not mdl.strip():
            # First-run calibration guard: if workflow definitions are not
            # retrievable this way, say so honestly instead of guessing.
            res["4_workflow"] = ("REVIEW", f"workflow found "
                                           f"({wf['component_name__v']}) but its "
                                           "definition could not be retrieved - "
                                           "check Start step / due date / "
                                           "notification step manually")
        else:
            low = mdl.lower()
            markers = []
            # Marker A - Task 5's due-date formula. "workday(" is distinctive
            # enough that its presence means the formula was configured.
            if "workday(" in low:
                markers.append("due-date formula Workday(...)")
            # Marker B - Task 6's notification step, cross-referenced via the
            # ACTUAL API name of the template we resolved by label in check 1
            # (naming-proof, same construction as lesson 1's dependency check).
            if notif and notif["component_name__v"] in mdl:
                markers.append(f"notification step -> {notif['component_name__v']}")
            elif notif is None and ("notification" in low):
                # Template itself is missing/mislabeled but the workflow does
                # reference SOME notification - worth human eyes, not credit.
                markers.append("some notification step (template unverified)")

            if len(markers) >= 2:
                res["4_workflow"] = ("PASS", f"{wf['component_name__v']}: "
                                             + "; ".join(markers))
            elif len(markers) == 1:
                res["4_workflow"] = ("REVIEW", f"{wf['component_name__v']}: only "
                                               f"found {markers[0]} - verify the "
                                               "other edits manually")
            else:
                res["4_workflow"] = ("FAIL", f"{wf['component_name__v']}: workflow "
                                             "exists but shows no evidence of the "
                                             "student's edits (no Workday() formula, "
                                             "no notification-template reference)")
    return res


if __name__ == "__main__":
    vc.run_lesson("lesson2", CHECK_LABELS, check_vault)
