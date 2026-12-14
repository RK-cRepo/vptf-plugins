# VPTF Tools (Claude Code plugin marketplace)

A Claude Code plugin marketplace for Vault Platform Technical Foundations (VPTF)
instructors. Currently contains one plugin:

## vptf-grading

Say **"grade the VPTF session"** and Claude pulls the class roster straight from your
VPTF Participant List Google Sheet, logs into every student's training vault, runs all 9
capstone lessons (17 checks), and hands you back a colour-coded Excel + CSV report - no
download, no zip, no double-clicking a launcher.

See `plugins/vptf-grading/skills/grade-vptf/SKILL.md` for exactly what it does.

**Prerequisites (per colleague, one-time):**
- **Claude Code**, not regular Claude Desktop/claude.ai chat - this skill needs real local
  execution (it calls dozens of training-lab addresses discovered at runtime, and writes
  the report straight to disk), which only Claude Code provides. If Desktop's own "Code"
  tab is disabled, use the **Claude Code extension in VS Code** instead.
- Their own **Google Drive/Workspace connector connected** in their Claude account
  (Settings > Connectors) - that's what lets the skill read the roster sheet. This is a
  per-person account link; installing the plugin does not set it up for them.
- Python 3 on their machine (same requirement as the standalone tool below).
- Their own Vault admin username/password for the training labs.

The grading logic itself is the same engine as the standalone
[VPTF-Grading](https://github.com/habitcoach/VPTF-Grading) tool, vendored in under
`plugins/vptf-grading/scripts/` - that tool still exists separately for colleagues who
prefer to run it manually without Claude.

## Installing (for colleagues)

No git or GitHub account needed. In **Claude Code** (CLI, or the Claude Code extension in
VS Code), type these two lines, one at a time:
```
/plugin marketplace add https://raw.githubusercontent.com/RK-cRepo/vptf-plugins/main/.claude-plugin/marketplace.json
/plugin install vptf-grading@vptf-tools
```
That's it - then just say **"grade the VPTF session"**.

**Getting updates:** when a new version is released, run:
```
/plugin marketplace update vptf-tools
```

Regular Claude Desktop/claude.ai chat (Customize > Plugins) is **not** a valid install
target for this plugin - see Prerequisites above for why.

## Releasing a new version (maintainer only)

1. Bump `"version"` in `plugins/vptf-grading/.claude-plugin/plugin.json`.
2. Run `powershell -ExecutionPolicy Bypass -File .\build-release.ps1`. This builds
   `dist\vptf-grading-<version>.zip` and points `.claude-plugin/marketplace.json` at it.
3. Commit and push.
4. On GitHub, create a release with tag `v<version>` (e.g. `v0.1.1`) and attach the zip
   from `dist\`.
