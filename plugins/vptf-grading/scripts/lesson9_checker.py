"""
================================================================================
 lesson9_checker.py - Lesson 9 checks (uses vault_common.py for all plumbing)
================================================================================

THE TWO CHECKS (from the corrected checklist / project.txt):

  L9.1  The "Contractor Actions" permission set exists, AND the "Contractor
        External User" security profile exists.
        !! ATTACHMENT NOT VERIFIABLE: whether the permission set is ASSIGNED
        to the profile is NOT checkable from these objects. We inspected the
        MDL of both permission_set__sys and security_profile__sys - neither
        carries a field linking to the other, and no join object is exposed
        to VQL. So we grade EXISTENCE of both and, on PASS, append a note
        telling the grader to confirm the mapping manually.

  L9.2  The "Supporting R&D" group is added to the R&D doc type's
        CREATE DOCUMENT permission.
        Verified in the Doctype.rampampd__c MDL: the create_document_
        permissions(...) clause lists 'group:Group.supporting_rd__c'.
        NB: in MDL the group is referenced by its API NAME (supporting_rd__c),
        not its label "Supporting R&D" - MDL gives us the wiring, not the
        label - so here we match that group reference inside the specific
        create_document_permissions clause (NOT anywhere in the MDL, so a
        group that appears only in binder/role permissions won't false-PASS).

CORRECTIONS BAKED IN
--------------------
  - The group is "Supporting R&D" (API: supporting_rd__c), NOT "Supporting
    Products" (which is a Lesson-5 lifecycle state - the original checklist
    conflated them).
  - Expect real variance on L9.1: the earlier test vault LAB-2708 had NO
    "Contractor Actions" permission set at all.

RUN:  py lesson9_checker.py
================================================================================
"""

import re
import vault_common as vc

CHECK_LABELS = {
    "1_permission_set": "L9.1 Contractor Actions PermSet + Profile",
    "2_supporting_rd":  "L9.2 Supporting R&D on R&D Create Doc",
}

# The R&D doc type API name (ground truth). We also try to resolve it by
# label if this exact name isn't present in a given vault.
RD_DOCTYPE_NAME = "rampampd__c"


def check_vault(api_base, session):
    """Run the two Lesson 9 checks in one vault; return {key: (STATUS, info)}."""
    res = {}

    # ---- CHECK 1: Contractor Actions permission set + Contractor External
    #      User security profile (existence of both; attachment not checkable).
    # On these objects name__v holds the LABEL (verified in Toolbox), so we
    # match name__v.
    perm_sets = vc.vql(api_base, session,
                       "SELECT id, name__v FROM permission_set__sys")
    profiles = vc.vql(api_base, session,
                      "SELECT id, name__v FROM security_profile__sys")

    has_permset = any(vc.norm(p.get("name__v")) == "contractor actions"
                      for p in perm_sets)
    has_profile = any(vc.norm(p.get("name__v")) == "contractor external user"
                      for p in profiles)

    if has_permset and has_profile:
        res["1_permission_set"] = ("PASS", "'Contractor Actions' permission set "
                                           "and 'Contractor External User' profile "
                                           "both exist - NOTE: manually confirm the "
                                           "permission set is mapped to the profile")
    else:
        missing = []
        if not has_permset:
            missing.append("'Contractor Actions' permission set")
        if not has_profile:
            missing.append("'Contractor External User' security profile")
        res["1_permission_set"] = ("FAIL", "missing: " + "; ".join(missing))

    # ---- CHECK 2: Supporting R&D group on R&D doc type's Create Document perm
    mdl = vc.mdl_get(api_base, session, f"Doctype.{RD_DOCTYPE_NAME}")
    if not mdl.strip():
        # Fallback: resolve the R&D doc type by label from the census, in case
        # this vault named it differently than rampampd__c.
        doctypes = []
        try:
            doctypes = vc.vql(api_base, session,
                              "SELECT component_name__v, component_type__v, label__v "
                              "FROM vault_component__v "
                              "WHERE component_type__v = 'Doctype'")
        except RuntimeError:
            pass
        rd = next((d for d in doctypes
                   if vc.norm(d.get("label__v")) == "r&d"), None)
        if rd:
            mdl = vc.mdl_get(api_base, session, f"Doctype.{rd['component_name__v']}")

    if not mdl.strip():
        res["2_supporting_rd"] = ("REVIEW", "could not retrieve the R&D doc type "
                                            "MDL - check the Create Document "
                                            "permission manually")
        return res

    # Isolate ONLY the create_document_permissions(...) clause so a group
    # appearing in some other permission can't false-PASS this check.
    m = re.search(r"create_document_permissions\((.*?)\)", mdl,
                  flags=re.DOTALL | re.IGNORECASE)
    if not m:
        res["2_supporting_rd"] = ("REVIEW", "R&D doc type MDL retrieved but no "
                                            "create_document_permissions clause "
                                            "found - verify manually")
        return res

    clause = m.group(1).lower()
    # The Supporting R&D group is referenced as group:Group.supporting_rd__c.
    if "supporting_rd" in clause:
        res["2_supporting_rd"] = ("PASS", "Supporting R&D group is in R&D "
                                          "Create Document permission")
    else:
        res["2_supporting_rd"] = ("FAIL", "Supporting R&D group is NOT in the R&D "
                                          "Create Document permission")
    return res


if __name__ == "__main__":
    vc.run_lesson("lesson9", CHECK_LABELS, check_vault)
