---
name: grade-vptf
description: >
  Grades a Vault Platform Technical Foundations (VPTF) capstone session. Pulls the class
  roster from the instructor's "VPTF Participant List" Google Sheet, logs into each
  student's training vault, runs all 9 capstone lessons (17 checks), and produces a
  colour-coded Excel + CSV report. Use when the instructor says things like "grade the
  VPTF session", "grade vptf", "run capstone grading", "check the capstone", or pastes a
  VPTF participant-list Google Sheet link and asks for grading. Specific to the VPTF course
  only (NDA/Contractor capstone) - not for any other Veeva course's participant list.
---

# Grade VPTF Capstone

You are helping a VPTF instructor (often non-technical) grade their cohort's capstone
project. The actual grading logic is a proven Python tool vendored into this plugin at
`${CLAUDE_PLUGIN_ROOT}/scripts/` - do not re-implement or second-guess its checks. Your job
is the orchestration around it: get the roster, get credentials sorted, run it, explain the
result in plain language.

## Prerequisites (one-time, per instructor)

This skill only works running as **Claude Code** - real local execution, a real
filesystem, and unrestricted outbound network are all required (it calls dozens of
`*.veevavault.com` addresses discovered only at runtime, and writes the report straight to
disk). Regular Claude Desktop/claude.ai chat cannot run it at all. Where Desktop's own
"Code" tab is disabled, use the **Claude Code extension in VS Code** instead.

The instructor also needs their own **Google Drive/Workspace connector already connected** in
their Claude account (Settings > Connectors) - that's what lets this skill read their roster
sheet. It is a per-person account link, not something this plugin installs. If no
Google Drive tool is available at all when this skill runs, stop immediately and tell the
instructor plainly: *"I can't see Google Drive - connect it first under Settings >
Connectors in Claude, then ask me to grade again."* Don't try to guess the roster another
way.

## 0. Where things live

- `DATA_DIR` = `${CLAUDE_PLUGIN_DATA}` - the ONLY place you read/write runtime state
  (credentials, the generated roster, results). This directory survives plugin updates;
  `${CLAUDE_PLUGIN_ROOT}` does not, so never write state there.
- `SCRIPTS` = `${CLAUDE_PLUGIN_ROOT}/scripts` - the vendored engine. Read-only.
- Make sure `DATA_DIR` exists before writing to it.

## 1. Find the right roster

If the instructor's message contains a Google Sheets link, use that file directly.

Otherwise, search their Google Drive for the roster:
```
title contains 'Vault Platform Technical Foundations' and title contains 'Participant List'
```
ordered by `modifiedTime desc`.
- Exactly one good match: say which one you're using (title + last-modified date) before
  going further.
- Several plausible matches: list up to 5 (title + last-modified date) and ask the
  instructor which one with AskUserQuestion.
- None found: ask the instructor to paste the sheet link.

Read the file's **Student List** tab. Confirm the sheet is actually for "Vault Platform
Technical Foundations" (not a different course's roster that happens to match loosely) -
if it isn't, stop and say so.

## 2. Build the roster

Locate columns **by header text**, not by fixed column letter (the sheet's layout has
shifted between cohorts before) - find the header row containing `Email`, `Vault Name`,
`First Name`, `Last Name`, `Reg Status` and read from there.

Include a student only if **Vault Name is non-empty AND Reg Status is "Confirmed"**.
For any row with a Vault Name but a different Reg Status (Cancelled, Waitlist, etc.), skip
it and note it in your final summary so the instructor knows who was left out and why.

Student name = `"First Name Last Name"` (trimmed). Preserve the sheet's row order - the
report reads in the same order as the roster.

Write `DATA_DIR/students.json`:
```json
{
  "LAB-8352": "Alex Example",
  "LAB-8325": "Sam Sample"
}
```

## 3. Credentials (one admin account, many vaults)

This grades by having ONE Vault admin account log into every student's vault in turn - it
is not a per-user SSO sign-in, so the `vault` CLI / `vault:login` skill does not apply here.
Never ask for a username or password in chat; the instructor edits a local file themselves.

Derive `auth_dns` from the **first** vault name in the roster:
`LAB-8352` -> `learnveeva-lab-8352.veevavault.com` (lowercase, keep the digits, this fixed
pattern).

- `DATA_DIR/credentials.json` **does not exist yet**: create it with that `auth_dns`,
  `"list_only": true`, `"username": "your_admin_username_here"` and
  `"password": "your_password_here"`. Use these exact placeholders: the engine only
  recognises an unfilled file by the word "here", and anything else gets sent to Vault as
  a real login attempt. Tell the instructor exactly
  this: *"First-time setup: open `<full path>` in Notepad, fill in your Vault admin
  username and password, save it, then ask me to grade again."* Stop here for this run.
- It **exists**: re-derive `auth_dns` the same way and overwrite ONLY that field, leaving
  `username`/`password`/`list_only` exactly as the instructor set them. This is the #1
  real-world failure mode (a stale address from the previous cohort) and this step removes
  it entirely. Mention it only if the value actually changed.
- `username`/`password` are still placeholders: stop, same message as first-time setup.

## 4. Run it

First find a working Python 3. Try `py -3 --version`, then `python3 --version`, then
`python --version`, and use the first one that actually prints `Python 3.x`. On Windows,
`python` is often just a Microsoft Store placeholder that prints an error instead of
running, so don't trust it blindly. If none works, stop and tell the instructor to install
Python 3 from python.org, ticking "Add python.exe to PATH" on the first installer screen.

Then make sure the engine's two libraries are present and run the grader. `DATA_DIR` is
passed through the environment variable the scripts expect (`<PY>` is whichever command
worked above):

```bash
<PY> -c "import requests, openpyxl" 2>/dev/null || <PY> -m pip install --quiet requests openpyxl
VPTF_GRADER_DATA_DIR="<DATA_DIR>" <PY> "${CLAUDE_PLUGIN_ROOT}/scripts/run_all.py"
```

- If `credentials.json` has `"list_only": true`, this prints the matched vault list and
  stops without grading (a dry run). Show the instructor that list. If it looks right, ask
  "grade for real now?" - on yes, flip `list_only` to `false` in `credentials.json` and run
  again. If a roster vault is missing from the list, say so (name typo in the roster, or the
  account lacks access to that vault) rather than silently proceeding.
- Real run: let it finish (budget roughly 30s/student). A `KeyboardInterrupt`-style partial
  stop is handled gracefully by the tool itself - no special handling needed on your end.

## 5. Report back

From the run's final summary, give the instructor:
- A short table: Student | Vault | Pass | Review | Fail | Score%.
- The full paths to the Excel and CSV reports it just wrote under `DATA_DIR/Results/`.
  That folder is inside the hidden `.claude` directory, which most instructors will never
  find on their own. Offer to open the Excel file for them (Windows: `start "" "<path>"`;
  Mac: `open "<path>"`).
- Call out anything that needs their attention: students with ERROR rows (a tool/connection
  problem, not a student problem - re-running fixes it), and the `REVIEW` count with a
  reminder to open the Details sheet and filter `Status = REVIEW`.
- Always remind them of the two things the tool can never verify by itself (same every run):
  the Lesson 2 workflow Start-step participant (should be the Contractor role), and whether
  the Lesson 9 "Contractor Actions" permission set is actually assigned to the "Contractor
  External User" security profile. `${CLAUDE_PLUGIN_ROOT}/reference/Capstone_Spot_Check_v2.xlsx`
  is the manual checklist for these and for judging any REVIEW item.

Keep the tone plain - most people running this are not technical, so explain PASS/REVIEW/
FAIL/ERROR in one line each the first time you report results to someone, same as above.
