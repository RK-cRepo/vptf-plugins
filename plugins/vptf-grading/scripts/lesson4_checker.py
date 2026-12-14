"""
================================================================================
 lesson4_checker.py - Lesson 4 checks (uses vault_common.py for all plumbing)
================================================================================

THE CHECKS (from the corrected checklist / project.txt, all validated against
the completed vault LAB-2724's MDL):

  L4.1  Five new fields exist on the Contractor object, matched BY LABEL
        inside the Object.contractor__c MDL definition:
            - "NDA Status"                    (nda_status__c, Picklist)
            - "Drug Test Results"             (drug_test_results__c, Picklist)
            - "Background Check Report Results" (background_check_report_results__c)
            - "Drug Test Document"            (drug_test_document__c, Attachment)
            - "HR Representative"             (hr_representative__c, Object ref)
        Reported as one combined check: PASS if all five labels present;
        REVIEW listing which are missing if some (but not all) are found;
        FAIL if none.

  L4.2  HR & Manager layout has the relabeled page + Onboarding Details section.
        The layout is a SEPARATE Pagelayout component (not part of the object
        MDL). We locate it BY LABEL ("HR and Manager Layout") from the VQL
        census, then MDL-fetch it and confirm two things in its page_markup:
            - a page labeled "Contract and Onboarding Information" (the relabel;
              the course starts it as "Contract Information")
            - a section named/titled "Onboarding Details"
        Both present -> PASS | one -> REVIEW | neither -> FAIL.

WHY THE LAYOUT NEEDS A LOCATE-THEN-FETCH DANCE
----------------------------------------------
The MDL read endpoint addresses components by API NAME
(/mdl/components/Pagelayout.{name}), but we refuse to hardcode the name
(auto-generated, can differ per student). So we resolve the name BY LABEL
from vault_component__v first. If Pagelayout isn't in the census (some
component types aren't), we fall back to the standard name and, failing
that, REVIEW - never a silent FAIL. Matching is always by label; only the
LOOKUP path degrades.

RUN:  py lesson4_checker.py
================================================================================
"""

import vault_common as vc

CHECK_LABELS = {
    "1_object_fields": "L4.1 Contractor Fields (5)",
    "2_layout":        "L4.2 HR&Manager Onboarding Layout",
}

# The five field labels the lesson requires, normalized for comparison.
REQUIRED_FIELD_LABELS = [
    "nda status",
    "drug test results",
    "background check report results",
    "drug test document",
    "hr representative",
]

# Pretty names for reporting (same order as above).
FIELD_DISPLAY = {
    "nda status": "NDA Status",
    "drug test results": "Drug Test Results",
    "background check report results": "Background Check Report Results",
    "drug test document": "Drug Test Document",
    "hr representative": "HR Representative",
}


def _find_layout_markup(api_base, session):
    """
    Locate the HR & Manager layout BY LABEL and return its MDL page_markup
    text. Returns (markup_text, how_found) or (None, reason).

    Path 1: VQL census -> Pagelayout row labeled 'HR and Manager Layout'
            -> MDL-get by that row's real API name.
    Path 2: census unavailable/empty -> try the standard API name directly.
    """
    # --- Path 1: resolve by label from the component census ---
    try:
        layouts = vc.vql(api_base, session,
                         "SELECT component_name__v, component_type__v, label__v "
                         "FROM vault_component__v "
                         "WHERE component_type__v = 'Pagelayout'")
    except RuntimeError:
        layouts = []

    hit = next((l for l in layouts
                if vc.norm(l.get("label__v")) == "hr and manager layout"), None)
    if hit:
        mdl = vc.mdl_get(api_base, session, f"Pagelayout.{hit['component_name__v']}")
        if mdl.strip():
            return mdl, f"by label ({hit['component_name__v']})"

    # --- Path 2: fall back to the standard auto-generated name ---
    mdl = vc.mdl_get(api_base, session, "Pagelayout.hr_and_manager_layout__c")
    if mdl.strip():
        return mdl, "by standard name (hr_and_manager_layout__c)"

    return None, "layout not found by label or standard name"


def check_vault(api_base, session):
    """Run the two Lesson 4 checks in one vault; return {key: (STATUS, info)}."""
    res = {}

    # ---- CHECK 1: five Contractor object fields, matched by label --------
    # The whole object definition (all fields) comes back in one MDL get.
    obj_mdl = vc.mdl_get(api_base, session, "Object.contractor__c")
    if not obj_mdl.strip():
        res["1_object_fields"] = ("REVIEW", "could not retrieve Object.contractor__c "
                                             "MDL - check the 5 fields manually")
    else:
        low = obj_mdl.lower()
        # Each field appears in the MDL as: label('NDA Status'), etc. We look
        # for the exact label('...') token to avoid matching the word inside
        # some unrelated string.
        present, missing = [], []
        for lbl in REQUIRED_FIELD_LABELS:
            token = f"label('{lbl}')"
            if token in low:
                present.append(FIELD_DISPLAY[lbl])
            else:
                missing.append(FIELD_DISPLAY[lbl])
        if not missing:
            res["1_object_fields"] = ("PASS", "all 5 fields present: "
                                              + ", ".join(present))
        elif present:
            res["1_object_fields"] = ("REVIEW", f"{len(present)}/5 present "
                                                f"({', '.join(present)}); MISSING: "
                                                f"{', '.join(missing)}")
        else:
            res["1_object_fields"] = ("FAIL", "none of the 5 required fields found "
                                              "on the Contractor object")

    # ---- CHECK 2: HR & Manager layout relabel + Onboarding Details -------
    markup, how = _find_layout_markup(api_base, session)
    if markup is None:
        res["2_layout"] = ("REVIEW", f"{how} - verify the layout manually")
    else:
        low = markup.lower()
        markers = []
        # The relabeled page. Course starts it as "Contract Information";
        # student relabels to "Contract and Onboarding Information".
        if "contract and onboarding information" in low:
            markers.append("page relabeled 'Contract and Onboarding Information'")
        # The new section - match by its title/name either way.
        if "onboarding details" in low or "onboarding_details" in low:
            markers.append("'Onboarding Details' section present")

        if len(markers) == 2:
            res["2_layout"] = ("PASS", f"{'; '.join(markers)} ({how})")
        elif len(markers) == 1:
            res["2_layout"] = ("REVIEW", f"only found {markers[0]} - verify the "
                                         f"other requirement manually ({how})")
        else:
            res["2_layout"] = ("FAIL", "layout found but neither the relabeled "
                                       "page nor the Onboarding Details section "
                                       f"is present ({how})")
    return res


if __name__ == "__main__":
    vc.run_lesson("lesson4", CHECK_LABELS, check_vault)
