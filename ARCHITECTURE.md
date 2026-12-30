<!-- dev-panorama:docs 8b293567dffcd4fff4a290bb2e578c4cf3896b22a4a6a32741150f60fbe7234a -->
# Thoth Console · Architecture

[简体中文](ARCHITECTURE.zh-CN.md)

Thoth Console keeps project history, source navigation and plans together so another AI tool can pick up the work. D28 is a local development preview. Project data stays on your machine.

[README](README.md)

## System overview

| Area | Current evidence |
| --- | --- |
| Project type | Web app with server · Data access |
| Languages and markup | Python · JavaScript · CSS · HTML · C# · Shell |
| Interface | HTML / CSS / JavaScript |
| Server | Python HTTP |
| Database and cache | SQLite |

Reviewed 128 files including 26 related to tests. Skipped 0, incomplete parsing for 0.

Based on local source and manifests. External services may be missing. Deployment and live connections require separate verification.

## Runtime and data boundaries

- task_report.py reads one project task in a single transaction. It distinguishes claims, resumptions, handoffs, returns and owner decisions. Only the redacted report is exported.
- relay_report.py projects a single case onto a fixed, localized schema. Logs, cross-platform claims and verified handoffs are counted separately. Reports refresh before export. Examples use independent fixtures.
- relay.py isolates a booking button sample. The user grants each session separately. Three sessions report their platforms. Rule acknowledgments, summaries, markers and file snapshots provide evidence for human review.
- readiness.py checks project, session, rules, grant, workspace, checkpoint and receipts. Handoff rechecks before copying. Selecting a record cannot authenticate a client or grant work.
- workflow.py links the current confirmed stage to one task. It freezes the role, inputs, output, checks and handoff criteria. Task status drives progress, including pauses, requested changes, tool switches and owner review.
- team.py suggests duties from the task status, title and original criterion. It reads the latest saved milestone or architecture cache. Only an explicit rescan inspects current source. It separates client evidence and suggests manual alternatives. Project preferences change only on explicit save.
- catalog.py recommends roles and skills from the approved plan. capabilities.py reads project Skill headers and records preferences, installation reports and owner reviews as project events. CLI and MCP usage reports identify the worker and selection revision. The dashboard never executes external plugins.
- drafts.py stores local snapshots by workspace and mode. studio.js guides scope decisions, compares drafts and previews a single-method continuation prompt. Stale drafts are view-only and never enter project records automatically.
- progress.py answers questions from read-only snapshots. steward.py suggests records for individual user confirmation. Reports go to reports in the application data directory.
- records.py stores expenses and versioned copies of module notes. metrics.py measures active days, source size and reported usage by platform and actual model.
- advisor.py builds a draft from answers and selected excerpts. Review the prompt, import suggestions or explicitly send it to a local model. visuals.js renders screens and a proposed topology. The planner never creates projects or tasks on its own.
- revisions.py previews changes and checks both the plan version and project revision. Saving appends a snapshot and queued tasks, records events and updates the vision atomically. Earlier tasks retain their criteria. Managed documents sync separately where safe.

## Entry points and responsibilities

- `START-HERE.html` — Interactive Luma Booking tour with temporary in-page state.
- `panorama/desktop.py` — Check application files and local data before starting the Windows service, then stop on tray exit.
- `panorama/edition.py` — Select data paths, ports and project commands by runtime.
- `panorama/launch.py` — Check Python, SQLite and app files before serving the local dashboard.
- `panorama/backup.py` — Validate records and restore a detached project with history and no active grants.
- `panorama/storage.py` — Inspect local launchers and use native file selection for backup and migration previews.
- `panorama/__main__.py` — CLI dispatch for project commands, HTTP and MCP.
- `panorama/server.py` — Loopback HTTP adapter with origin and request token checks.
- `panorama/web/app.js` — Browser workspace, navigation, task actions and language selection.
- `panorama/store.py` — Project catalog, task state, agent identity, checkpoints and append-only activity.
- `panorama/bridge.py` — Local entry point for CLI and MCP over standard input and output.
- `panorama/architecture.py` — Static language, entry point and technology detection.
- `panorama/web/index.html`
- `skills/dev-panorama/SKILL.md`

## Technology evidence

| Component | Evidence | Location |
| --- | --- | --- |
| SQLite | Connection call | `panorama/backup.py:81` |
| Python HTTP | Import | `panorama/server.py:8` |

## Modules and directories

| Module | Files | Representative files |
| --- | --- | --- |
| Project steward | 8 | `panorama/progress.py`, `panorama/steward.py`, `panorama/web/progress.js` |
| Project analytics | 3 | `panorama/metrics.py`, `panorama/web/metrics.js`, `tests/test_d28.py` |
| Module library and costs | 3 | `panorama/records.py`, `panorama/web/records.js`, `tests/test_d28.py` |
| Windows desktop | 9 | `panorama/desktop.py`, `panorama/edition.py`, `tools/Desktop.cs` |
| Project backup | 5 | `panorama/backup.py`, `panorama/storage.py`, `panorama/web/data.js` |
| First run | 3 | `panorama/launch.py`, `start-D28.sh`, `tests/test_d25.py` |
| Sample project | 4 | `panorama/web/tour.js`, `panorama/web/tour.css`, `START-HERE.html` |
| Task collaboration report | 4 | `panorama/task_report.py`, `panorama/web/task-report.js`, `panorama/web/task-report.css` |
| AI collaboration report | 4 | `panorama/relay_report.py`, `panorama/web/relay-report.js`, `panorama/web/relay-report.css` |
| AI relay lab | 4 | `panorama/relay.py`, `panorama/web/relay.js`, `panorama/web/relay.css` |
| Handoff checks | 4 | `panorama/readiness.py`, `panorama/web/readiness.js`, `panorama/web/readiness.css` |
| Development workflow | 4 | `panorama/workflow.py`, `panorama/web/workflow.js`, `panorama/web/workflow.css` |
| AI team suggestions | 5 | `panorama/team.py`, `panorama/web/recommend.js`, `panorama/web/recommend.css` |
| AI capabilities / Roles / Skills / Plugins | 5 | `panorama/capabilities.py`, `panorama/catalog.py`, `panorama/web/capabilities.js` |
| Planning memory / Guided planning | 5 | `panorama/drafts.py`, `panorama/web/studio.js`, `panorama/web/advisor.js` |
| AI planner | 5 | `panorama/advisor.py`, `panorama/web/advisor.js`, `panorama/web/advisor.css` |
| Plan revisions | 4 | `panorama/revisions.py`, `panorama/web/planning.js`, `panorama/web/planning.css` |
| Project planning | 4 | `panorama/planning.py`, `panorama/web/planning.js`, `panorama/web/planning.css` |
| Execution receipts | 5 | `panorama/receipts.py`, `panorama/rehearsal.py`, `panorama/web/receipts.js` |
| AI handoff center | 6 | `panorama/handoff.py`, `panorama/guide.py`, `panorama/web/handoff.js` |
| Version history and comparison | 4 | `panorama/versions.py`, `panorama/web/versions.js`, `panorama/web/versions.css` |
| Architecture and README | 4 | `panorama/architecture.py`, `panorama/documents.py`, `panorama/web/project.js` |
| Client health | 4 | `panorama/doctor.py`, `panorama/hooks.py`, `panorama/web/project.js` |
| Task handoff | 4 | `panorama/__main__.py`, `panorama/store.py`, `panorama/workspace.py` |

## Selected static dependencies

- `panorama/__main__.py` → `panorama/capabilities.py`
- `panorama/__main__.py` → `panorama/connect.py`
- `panorama/__main__.py` → `panorama/doctor.py`
- `panorama/__main__.py` → `panorama/documents.py`
- `panorama/__main__.py` → `panorama/edition.py`
- `panorama/__main__.py` → `panorama/enable.py`
- `panorama/__main__.py` → `panorama/guide.py`
- `panorama/__main__.py` → `panorama/handoff.py`
- `panorama/__main__.py` → `panorama/hooks.py`
- `panorama/__main__.py` → `panorama/mcp.py`
- `panorama/__main__.py` → `panorama/observe.py`
- `panorama/__main__.py` → `panorama/planning.py`

## How to verify

- Run python -B -m unittest discover -s tests in the app directory.
- With Playwright and Chrome installed, run python -B tests/browser_smoke.py.
- In an enabled project, run python -B .panorama/project.py doctor to check delivered events.
<!-- /dev-panorama:docs -->
