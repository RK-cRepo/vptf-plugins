"""
================================================================================
 lesson1_checker.py - Lesson 1 checks (uses vault_common.py for all plumbing)
================================================================================

WHAT THIS FILE CONTAINS: only the Lesson 1 grading logic - the four checks.
Everything else (credentials, roster, per-vault login + verification, VQL,
MDL, templates, the main loop, the CSV) lives in vault_common.py and is
shared by every lesson checker. To build lesson2_checker.py later: copy this
file, replace the checks, done.

THE FOUR CHECKS (design + PASS rules proven by manual Toolbox testing and
three rounds of UI audits that caught real bugs):

  L1.1  Contractor NDA classification under Contractor Documents
        - fully LABEL-based at BOTH levels: a Doctype labeled
          "Contractor NDA" whose PARENT's label is "Contractor Documents".
          (Never match API names - one vault had contractor_document__c,
          singular, and a hardcoded parent name caused a false REVIEW.)
  L1.2  Effective Date field: a CUSTOM (__c) Docfield labeled
        "Effective Date" exists, AND its API name appears inside the NDA
        classification's MDL definition (proof of attachment). The __c
        requirement avoids false-passing Vault's standard effective_date__v.
  L1.3  Contractor NDA document template: from the templates endpoint,
        PASS if a template's label contains "contractor nda" OR the template
        is bound to the NDA classification. Near-misses (anything
        contractor/NDA-ish) -> REVIEW with the labels listed.
  L1.4  Field dependency targeting the NDA classification: dependencies
        have EMPTY labels, so we MDL-GET each one and PASS if its
        doctype(...) contains the classification's full name (which we
        resolved BY LABEL in L1.1) - naming-proof by construction.

RUN:  py lesson1_checker.py
      (credentials.json and students.json must sit in the same folder;
       "list_only": true in credentials.json = dry run.)
================================================================================
"""

import vault_common as vc

# Column headers for console + CSV, in display order.
CHECK_LABELS = {
    "1_nda_classification": "L1.1 NDA Classification",
    "2_effective_date":     "L1.2 Effective Date Field",
    "3_template":           "L1.3 Document Template",
    "4_dependency":         "L1.4 Field Dependency",
}


def check_vault(api_base, session):
    """Run the four Lesson 1 checks in one vault; return {key: (STATUS, info)}."""
    res = {}

    # One VQL pull feeds checks 1, 2 and 4. No name filter: VQL forbids
    # leading wildcards, doc type names start with the ROOT parent, and
    # student API names are unpredictable - we pull all Doctype/Docfield*
    # components and match LABELS in Python. ('Docfield%' also matches
    # 'Docfielddependency' - one query, three checks fed.)
    comps = vc.vql(api_base, session,
                   "SELECT component_name__v, component_type__v, label__v "
                   "FROM vault_component__v "
                   "WHERE component_type__v LIKE 'Doctype%' "
                   "OR component_type__v LIKE 'Docfield%'")
    doctypes = [c for c in comps if c["component_type__v"] == "Doctype"]
    docfields = [c for c in comps if c["component_type__v"] == "Docfield"]
    deps = [c for c in comps if c["component_type__v"] == "Docfielddependency"]

    # ---- CHECK 1: NDA classification, label-matched at BOTH levels --------
    nda = None
    nda_parent_label = None
    for d in doctypes:
        if vc.norm(d.get("label__v")) != "contractor nda":
            continue
        parts = d["component_name__v"].split(".")
        parent_name = ".".join(parts[:-1]) if len(parts) > 1 else None
        parent = next((p for p in doctypes
                       if p["component_name__v"] == parent_name), None)
        nda_parent_label = parent.get("label__v") if parent else None
        if parent and vc.norm(parent.get("label__v")) == "contractor documents":
            nda = d
            break
    if nda:
        res["1_nda_classification"] = ("PASS", nda["component_name__v"])
    else:
        stray = next((d for d in doctypes
                      if vc.norm(d.get("label__v")) == "contractor nda"), None)
        res["1_nda_classification"] = (
            ("REVIEW", f"labeled OK but parent is "
                       f"'{nda_parent_label or 'none/top level'}' not "
                       f"'Contractor Documents': {stray['component_name__v']}")
            if stray else ("FAIL", "no Doctype labeled 'Contractor NDA'"))

    # ---- CHECK 2: Effective Date field exists + attached ------------------
    eff = next((f for f in docfields
                if vc.norm(f.get("label__v")) == "effective date"
                and f["component_name__v"].endswith("__c")), None)
    if not eff:
        res["2_effective_date"] = ("FAIL", "no custom Docfield labeled 'Effective Date'")
    elif not nda:
        res["2_effective_date"] = ("REVIEW", f"field exists ({eff['component_name__v']}) "
                                             "but NDA classification missing - cannot verify attachment")
    else:
        mdl = vc.mdl_get(api_base, session, f"Doctype.{nda['component_name__v']}")
        attached = eff["component_name__v"] in mdl
        res["2_effective_date"] = (
            ("PASS", f"{eff['component_name__v']} attached to classification") if attached
            else ("REVIEW", f"field exists ({eff['component_name__v']}) but not found "
                            "in the classification's fields() - check attachment level"))

    # ---- CHECK 3: document template (objects endpoint, NOT metadata) ------
    templates = vc.get_templates(api_base, session)
    nda_leaf = nda["component_name__v"].split(".")[-1] if nda else None
    hit = None
    for t in templates:
        if "contractor nda" in vc.norm(t.get("label__v", "")):
            hit = t; break
        if nda_leaf and t.get("classification__v") == nda_leaf:
            hit = t; break
    if hit:
        res["3_template"] = ("PASS", f"{hit.get('label__v')} ({hit.get('name__v')})")
    else:
        near = [t.get("label__v") or t.get("name__v") for t in templates
                if any(k in vc.norm(str(t.get("label__v", "")) + " " + str(t.get("name__v", "")))
                       for k in ("contractor", "nda"))]
        if near:
            res["3_template"] = ("REVIEW", f"no exact match, but found similar template(s): "
                                           f"{', '.join(near[:5])} - verify manually")
        else:
            res["3_template"] = ("FAIL", f"no template labeled 'Contractor NDA' or bound to "
                                         f"the NDA classification ({len(templates)} templates "
                                         f"checked, none contractor/NDA-related)")

    # ---- CHECK 4: field dependency -> NDA classification (cross-reference) -
    if not deps:
        res["4_dependency"] = ("FAIL", "no Docfielddependency components exist")
    elif not nda:
        res["4_dependency"] = ("REVIEW", f"{len(deps)} dependencies exist but NDA "
                                         "classification missing - cannot match target")
    else:
        found = None
        for d in deps:
            mdl = vc.mdl_get(api_base, session, f"Docfielddependency.{d['component_name__v']}")
            if nda["component_name__v"] in mdl:
                found = d; break
        res["4_dependency"] = (("PASS", found["component_name__v"]) if found
                               else ("FAIL", f"none of {len(deps)} dependencies "
                                             "target the NDA classification"))
    return res


if __name__ == "__main__":
    vc.run_lesson("lesson1", CHECK_LABELS, check_vault)
