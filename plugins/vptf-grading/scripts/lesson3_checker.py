"""
================================================================================
 lesson3_checker.py - Lesson 3 check (uses vault_common.py for all plumbing)
================================================================================

THE ONE CHECK (from the corrected checklist / project.txt):

  L3.1  The document "NDA-Charlie Contractor" exists in the Library and is
        in the SIGNED state.

WHY THIS IS A *DATA* CHECK, NOT A CONFIG CHECK
----------------------------------------------
Lessons 1-2 graded CONFIGURATION (doc types, fields, lifecycles...). Lesson 3
grades whether the student actually USED their configuration: they create the
NDA document for Charlie Contractor from their template and drive it through
their workflow until it reaches the Signed steady state. So we query the
`documents` VQL target - real records, not vault_component__v.

GROUND TRUTH (validated in Toolbox on a completed vault, LAB-2724):
    SELECT name__v, status__v, type__v FROM documents
    WHERE (name__v CONTAINS ('NDA-Charlie Contractor'))
    -> NDA-Charlie Contractor | Signed | Business Documents
Learnings baked in:
  - CONTAINS works on documents' name__v (unlike component_name__v, which
    forbids leading wildcards - documents are the friendlier query target).
  - status__v returns the state LABEL directly ("Signed").
  - document_number__v carries the auto number; the course's format is
    VBW-CTR-NDA-{####}, so Charlie's should read VBW-CTR-NDA-0001 - we
    report it as evidence but do NOT grade on it (checklist marks it bonus).

GRADING RULE
------------
  PASS    a Charlie NDA document exists AND status is Signed
  FAIL    document exists but in another state -> the message NAMES the
          state ("in 'Draft' - workflow not driven to Signed"), because the
          student built things but never finished testing them
  FAIL    no Charlie document at all -> Lesson 3 not attempted

RUN:  py lesson3_checker.py
================================================================================
"""

import vault_common as vc

CHECK_LABELS = {
    "1_charlie_signed": "L3.1 NDA-Charlie Contractor Signed",
}


def _query_charlie_docs(api_base, session):
    """
    Fetch candidate documents, most-informative query first, degrading
    gracefully. CRITICAL FIX: we fall through to the next query not only on
    an EXCEPTION but also when a query SUCCEEDS WITH ZERO ROWS - because an
    empty result is indistinguishable from "no Charlie doc" and must not be
    trusted while cheaper-but-broader options remain untried. (The bug this
    fixes: the CONTAINS filter returned 0 rows from the script - likely a
    value-encoding difference vs. Toolbox - and the old ladder, which only
    caught exceptions, never reached the unfiltered fallback that would have
    found the document.)

    Ladder:
      1. rich columns + CONTAINS 'NDA-Charlie Contractor'  (matches Toolbox)
      2. minimal columns + CONTAINS
      3. UNFILTERED pull of the whole library - the caller then matches
         names in Python, sidestepping CONTAINS entirely. In a training
         vault the Library is small (~114 docs), so this is cheap and is
         the query that ALWAYS returns the document if it exists.
    The final unfiltered query is returned even if a prior one was empty,
    guaranteeing Python-side matching gets its chance.
    """
    rich = ("SELECT id, name__v, status__v, type__v, document_number__v "
            "FROM documents "
            "WHERE (name__v CONTAINS ('NDA-Charlie Contractor'))")
    minimal = ("SELECT id, name__v, status__v "
               "FROM documents "
               "WHERE (name__v CONTAINS ('NDA-Charlie Contractor'))")
    everything = "SELECT id, name__v, status__v, type__v, document_number__v FROM documents"

    result = []
    for q in (rich, minimal, everything):
        try:
            rows = vc.vql(api_base, session, q)
        except RuntimeError:
            continue          # query rejected -> try the next one
        if rows:
            return rows       # got data -> use it
        result = rows         # empty but valid -> keep trying broader queries
    return result             # returns the unfiltered result (possibly []) 


def check_vault(api_base, session):
    """Run the Lesson 3 check in one vault; return {key: (STATUS, info)}."""
    res = {}

    docs = _query_charlie_docs(api_base, session)

    # Keep only documents that are plausibly Charlie's NDA. If the CONTAINS
    # filter already ran, this is a no-op; if we fell back to the whole
    # library, this is where the matching actually happens. "charlie" alone
    # is the anchor - the doc name comes from the record name via the
    # template's name format, so it always carries the contractor's name.
    charlies = [d for d in docs if "charlie" in vc.norm(d.get("name__v"))]

    if not charlies:
        res["1_charlie_signed"] = ("FAIL", "no document named like "
                                           "'NDA-Charlie Contractor' found in the "
                                           "Library - Lesson 3 not attempted")
        return res

    # If several versions/documents match, a Signed one anywhere = the
    # student got it done; otherwise report every state we saw.
    signed = next((d for d in charlies
                   if vc.norm(d.get("status__v")) == "signed"), None)
    if signed:
        num = signed.get("document_number__v")
        extra = f", doc number {num}" if num else ""
        res["1_charlie_signed"] = ("PASS", f"{signed.get('name__v')} is Signed"
                                           f"{extra}")
    else:
        states = ", ".join(f"{d.get('name__v')} in '{d.get('status__v')}'"
                           for d in charlies[:5])
        res["1_charlie_signed"] = ("FAIL", f"document found but not Signed: "
                                           f"{states} - workflow not driven to "
                                           "completion")
    return res


if __name__ == "__main__":
    vc.run_lesson("lesson3", CHECK_LABELS, check_vault)
