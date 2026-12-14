"""
================================================================================
 vault_common.py - SHARED PLUMBING for all lesson checkers
================================================================================

WHY THIS FILE EXISTS
--------------------
Every lesson checker (lesson1_checker.py, lesson2_checker.py, ...) needs the
same machinery: read credentials, read the student roster, log in per vault,
run VQL, fetch MDL definitions, list document templates, loop over the cohort,
and write a results CSV. If each lesson file carried its own copy, every bug
fix would need repeating in every file - and we have already fixed FIVE real
bugs in this plumbing. So it lives here ONCE, and lesson files import it:

    import vault_common as vc
    ...
    vc.run_lesson("lesson1", CHECK_LABELS, check_vault)

TWO WAYS TO RUN THE GRADING
    run_all.py            <- NORMAL USE. Every lesson, one login per vault,
                             one combined Excel + CSV report. Non-technical
                             users just double-click RUN_ME.bat.
    lessonN_checker.py    <- Re-check ONE lesson on its own (run_lesson below).

FILES THIS MODULE READS (same folder as the scripts):
    credentials.json  - username, password, auth_dns, list_only
    students.json     - {"LAB-2708": "Student Name", ...}  <- edit the roster
                        here, never inside any script.

HARD-WON RULES BAKED IN (each one is a real bug we hit):
  1. Session ID selects the vault, NOT the hostname. All lab DNS names hit
     the same server pod; reusing one session against different URLs silently
     serves the LOGIN vault's data (an empty vault once got 4/4 PASS with
     another student's components). Therefore: LOGIN PER VAULT, then VERIFY
     the authenticated vault id matches the intended one.
  2. VQL responseStatus can be "WARNING" (e.g. DUPLICATE query detection)
     while still carrying full data. WARNING = success.
  3. The auth response's vault urls end in "/api" with NO version; query and
     metadata endpoints need "/v25.1" inserted; MDL endpoints are versionless.
  4. Document templates are NOT components: /objects/documents/templates.
     (The near-identical /metadata/... URL returns FIELD DEFINITIONS - using
     it once caused a false FAIL.)
  5. Match by LABEL, never API name (students produce names like
     new_classification__c and capstone__c). Even PARENT doc types must be
     matched by label - a hardcoded parent API name once caused a false
     REVIEW when one vault had contractor_document__c (singular).
================================================================================
"""

import csv
import json
import os
import re
import sys
import time

try:
    import requests
except ImportError:
    sys.exit("Missing dependency. Run:  py -m pip install requests")

# ------------------------------------------------------------------ constants
HERE = os.path.dirname(os.path.abspath(__file__))
# Runtime state (credentials, roster, results) lives OUTSIDE the plugin's own
# install folder: ${CLAUDE_PLUGIN_ROOT} gets wiped and replaced on every
# plugin update, so anything written there would vanish. The grade-vptf skill
# always sets VPTF_GRADER_DATA_DIR to ${CLAUDE_PLUGIN_DATA} before running
# this; falling back to HERE keeps this script directly runnable on its own
# (same behaviour as the original standalone Grading tool).
DATA_DIR = os.environ.get("VPTF_GRADER_DATA_DIR", HERE)
os.makedirs(DATA_DIR, exist_ok=True)
CRED_FILE = os.path.join(DATA_DIR, "credentials.json")
STUDENTS_FILE = os.path.join(DATA_DIR, "students.json")
API_VERSION = "v25.1"
TIMEOUT = 60

CREDENTIALS_TEMPLATE = {
    "username": "your_admin_username_here",
    "password": "your_password_here",
    "auth_dns": "learnveeva-lab-2708.veevavault.com",
    "list_only": True,
}

STUDENTS_TEMPLATE = {
    "LAB-0000": "Example Student - replace with your roster",
}


def die(msg):
    """Print a FATAL message and stop the whole program."""
    sys.exit(f"\nFATAL: {msg}")


# ------------------------------------------------------------- config loading
def load_credentials():
    """
    Read credentials.json (create a template + exit on first ever run).
    Returns (username, password, auth_dns, list_only).
    list_only defaults to False if the key is absent, so older files work.
    """
    if not os.path.exists(CRED_FILE):
        with open(CRED_FILE, "w", encoding="utf-8") as f:
            json.dump(CREDENTIALS_TEMPLATE, f, indent=2)
        sys.exit(
            f"\nCreated {CRED_FILE}\n"
            "Open it, fill in your real username, password, and auth_dns, save, "
            "and run again.\n(list_only: true = dry run that only prints the "
            "matched vault list; false = run real checks.)"
        )
    with open(CRED_FILE, encoding="utf-8") as f:
        c = json.load(f)
    missing = [k for k in ("username", "password", "auth_dns")
               if not c.get(k) or "here" in str(c.get(k))]
    if missing:
        sys.exit(f"credentials.json still has placeholder values for: "
                 f"{', '.join(missing)} - edit the file and rerun.")
    return c["username"], c["password"], c["auth_dns"], bool(c.get("list_only", False))


def load_students():
    """
    Read students.json: {"LAB-2708": "Alex Example", ...}
    This is THE roster. Add/remove students by editing that file only.
    Creates a template + exits if the file is missing or still the example.
    """
    if not os.path.exists(STUDENTS_FILE):
        with open(STUDENTS_FILE, "w", encoding="utf-8") as f:
            json.dump(STUDENTS_TEMPLATE, f, indent=2)
        sys.exit(
            f"\nCreated {STUDENTS_FILE}\n"
            "Open it and enter your roster as \"VAULT-NAME\": \"Student Name\" "
            "pairs, save, and run again."
        )
    with open(STUDENTS_FILE, encoding="utf-8") as f:
        s = json.load(f)
    if not s or "LAB-0000" in s:
        sys.exit(f"{STUDENTS_FILE} still contains the example entry - "
                 "replace it with your real roster and rerun.")
    return s


# Loaded once at import time; every lesson file gets these for free.
USERNAME, PASSWORD, AUTH_DNS, LIST_ONLY = load_credentials()
STUDENTS = load_students()


# ---------------------------------------------------------------- vault calls
def auth(dns):
    """
    LOG IN TO ONE SPECIFIC VAULT (by its DNS name).

    THE RULE (from the false-PASS incident): the session ID is what selects
    the vault - hostnames all reach the same pod. One login per vault, and
    the caller must verify the returned vaultId matches the intended vault.

        POST https://{dns}/api/v25.1/auth   body: username, password
        -> { "sessionId": "...", "vaultId": 4321,
             "vaultIds": [ {"id":..,"name":"LAB-2708","url":".../api"}, ...] }

    Returns (sessionId, authenticated_vault_id, list_of_all_vaults).
    """
    url = f"https://{dns}/api/{API_VERSION}/auth"
    r = requests.post(url, data={"username": USERNAME, "password": PASSWORD},
                      timeout=TIMEOUT)
    j = r.json()
    if j.get("responseStatus") != "SUCCESS":
        die(f"Login to {dns} failed: {j.get('errors') or j}")
    return j["sessionId"], j.get("vaultId"), j.get("vaultIds", [])


def vql(api_base, session, query):
    """
    Run a VQL query; returns ALL rows (follows pagination).

        POST {api_base}/v25.1/query    body: q=SELECT ...

    Handles: WARNING-with-data responses (= success), one retry after 3s on
    transient failures, loud errors with HTTP status + response body, and
    next_page pagination. See module docstring rules 2 and 3.
    """
    rows = []
    url = f"{api_base}/{API_VERSION}/query"
    payload = {"q": query}
    headers = {"Authorization": session, "Accept": "application/json"}
    while url:
        j = {}
        for attempt in (1, 2):
            r = requests.post(url, data=payload, headers=headers, timeout=TIMEOUT) if payload \
                else requests.get(url, headers=headers, timeout=TIMEOUT)
            try:
                j = r.json()
            except ValueError:
                j = {}
            if j.get("responseStatus") in ("SUCCESS", "WARNING"):
                break
            if attempt == 1:
                time.sleep(3)
            else:
                raise RuntimeError(f"VQL failed (HTTP {r.status_code}): "
                                   f"{j.get('errors') or r.text[:300]}")
        rows.extend(j.get("data", []))
        nxt = (j.get("responseDetails") or {}).get("next_page")
        if nxt:
            url, payload = api_base.split("/api/")[0] + nxt, None
        else:
            url = None
    return rows


def mdl_get(api_base, session, component_full_name):
    """
    GET one component's full definition as MDL text ('' on failure).

        GET {api_base}/mdl/components/Doctype.a__c.b__c.c__c   (VERSIONLESS!)

    The response is a RECREATE script; callers usually just check whether it
    CONTAINS a name (e.g. is effective_date__c inside the doc type's fields).
    """
    url = f"{api_base}/mdl/components/{component_full_name}"
    r = requests.get(url, headers={"Authorization": session}, timeout=TIMEOUT)
    try:
        j = r.json()
        if isinstance(j, dict):
            if j.get("responseStatus") == "FAILURE":
                return ""
            return j.get("script", "") or str(j)
    except ValueError:
        pass
    return r.text or ""


def get_templates(api_base, session):
    """
    List actual document templates.

        GET {api_base}/v25.1/objects/documents/templates

    NOT the /metadata/... URL - that returns the ~14 FIELD DEFINITIONS of a
    template record and once caused a false FAIL (module rule 4).
    """
    url = f"{api_base}/{API_VERSION}/objects/documents/templates"
    r = requests.get(url, headers={"Authorization": session,
                                   "Accept": "application/json"},
                     timeout=TIMEOUT)
    j = r.json()
    if j.get("responseStatus") != "SUCCESS":
        return []
    return j.get("data", [])


def norm(s):
    """Label normalizer: None-safe, squashes whitespace, lowercases."""
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


# --------------------------------------------------- vault discovery + login
def discover_vaults(verbose=True):
    """
    STEP ONE OF EVERY RUN: find the cohort's vaults.

    Discovery login against AUTH_DNS -> the account's full vault list. That
    session is DELIBERATELY THROWN AWAY and never used for checks (module
    rule 1); all we keep is the vault directory (name, id, api url).

    Filters that directory down to the students.json roster (exact,
    case-insensitive name match) and stamps each entry with ["student"].

    Returns (selected_vaults, missing_roster_names, total_vaults_seen).
    Shared by run_lesson() (one lesson) and run_all.py (every lesson).
    """
    if verbose:
        print("Authenticating (discovery login)...")
    _, _, vaults = auth(AUTH_DNS)
    if not vaults:
        die("Login OK but no vaults returned - check the account's vault memberships.")

    wanted = {k.lower(): v for k, v in STUDENTS.items()}
    sel = []
    for v in vaults:
        name = (v.get("name") or "").strip()
        if name.lower() in wanted:
            v["student"] = wanted[name.lower()]
            sel.append(v)

    # Keep the roster's order so the console log and the report read in the
    # same sequence the trainer wrote the roster in.
    order = {k.lower(): i for i, k in enumerate(STUDENTS)}
    sel.sort(key=lambda v: order.get((v.get("name") or "").strip().lower(), 999))

    found = {(v.get("name") or "").strip().lower() for v in sel}
    missing = [k for k in STUDENTS if k.lower() not in found]
    return sel, missing, len(vaults)


def login_to_vault(v):
    """
    Log in to ONE student's vault and prove we landed in the right one.

    `v` is an entry from discover_vaults(). Returns the session id.
    Raises RuntimeError on a vault-id mismatch - the exact failure that once
    produced a false 4/4 PASS (module rule 1), so we refuse to grade rather
    than risk grading the wrong student's work.
    """
    api_base = v.get("url")
    dns = api_base.replace("https://", "").split("/")[0]
    session, authed_id, _ = auth(dns)
    expected_id = v.get("id")
    if expected_id is not None and authed_id is not None \
       and str(authed_id) != str(expected_id):
        raise RuntimeError(
            f"VAULT MISMATCH: authenticated into vault id {authed_id}, "
            f"expected {expected_id} ({v.get('name')}). Refusing to grade.")
    return session


# ------------------------------------------------------------ the run harness
def run_lesson(lesson_name, check_labels, check_fn):
    """
    THE SINGLE-LESSON MAIN LOOP (py lesson4_checker.py).

    For the whole capstone in one pass - one login per vault, one combined
    report - use run_all.py instead. This entry point is kept so any single
    lesson can still be re-checked on its own.

    Arguments:
      lesson_name : e.g. "lesson1" -> writes lesson1_results.csv
      check_labels: ordered dict {check_key: "L1.1 Nice Column Name", ...}
      check_fn    : function(api_base, session) -> {check_key: (STATUS, info)}
                    This is the ONLY thing a lesson file has to write.

    What it does:
      1-2. discover_vaults() - discovery login + roster filter.
      3.   list_only (credentials.json) -> print matched vaults and stop.
      4.   Per vault: login_to_vault() (fresh login + id verification), run
           check_fn, print PASS/FAIL/REVIEW lines. Any per-vault exception
           -> ERROR row; the run continues.
      5.   Write {lesson_name}_results.csv.
    """
    sel, missing, total = discover_vaults()

    print(f"\nDiscovered {total} vault(s); matched {len(sel)} of "
          f"{len(STUDENTS)} cohort vaults:")
    for v in sel:
        print(f"   - {v.get('name')} ({v['student']})  ->  {v.get('url')}")
    if missing:
        print(f"\nWARNING - roster vaults NOT found in your account: {', '.join(missing)}")
    if LIST_ONLY:
        print("\nlist_only is true in credentials.json - no checks run. Review the "
              "list above, then set \"list_only\": false and run again.")
        return
    if not sel:
        die("No vaults selected - check the roster in students.json.")

    checks = list(check_labels.keys())
    out_rows = []
    for v in sel:
        name, api_base = f"{v.get('name')} - {v['student']}", v.get("url")
        print(f"\n=== {name} ===")
        try:
            session = login_to_vault(v)
            res = check_fn(api_base, session)
        except Exception as e:
            print(f"   ERROR: {e}")
            out_rows.append({"vault": name,
                             **{check_labels[c]: "ERROR" for c in checks},
                             "details": str(e)})
            continue

        row, details = {"vault": name}, []
        for c in checks:
            status, info = res[c]
            row[check_labels[c]] = status
            details.append(f"{check_labels[c]}: {info}")
            print(f"   {status:<7} {check_labels[c]}  ({info})")
        row["details"] = " | ".join(details)
        out_rows.append(row)

    out_file = os.path.join(DATA_DIR, f"{lesson_name}_results.csv")
    fields = ["vault"] + [check_labels[c] for c in checks] + ["details"]
    with open(out_file, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(out_rows)
    print(f"\nSaved: {out_file}")
    print("Statuses: PASS = verified | FAIL = not found | REVIEW = exists but "
          "needs your eyes before grading | ERROR = vault unreachable/check failed")
