![Thoth Console · AI Dev Panorama](docs/assets/thoth-en.png)

[Website](https://thothai.net/index.en.html) · [Download the Windows preview](https://github.com/chenpeter1018-netizen/dev-panorama/releases/tag/D28.3) · [Product tour](#product-tour) · [Quick start](D28.md#english) · [简体中文](README.zh-CN.md)

**Free for personal and internal business use.** Build commercial products and deliver client projects. Resale, commercial distribution and paid hosting of Thoth Console require separate written permission. [License details](docs/licensing.md#english)

**First visit?** Extract the ZIP and open [START-HERE.html](START-HERE.html) in your browser. The sample runs offline without Python, Git or an AI key.

**Windows x64**　Extract the desktop ZIP and open `Dev Panorama.exe`. Python is included. From D28.3, use Data & upgrades to check for and install [Windows releases](https://github.com/chenpeter1018-netizen/dev-panorama/releases). [Startup and upgrade guide](D28.md#english)

<!-- dev-panorama:docs 0376b763cdd2b3b3fc52b727d6972d3e58323fa7d33c1b05fa1f7ca38de40769 -->
# Thoth Console

[简体中文](README.zh-CN.md)

Thoth Console keeps project history, source navigation and plans together so another AI tool can pick up the work. D28 is a local development preview. Project data stays on your machine.

[Architecture](ARCHITECTURE.md)

## Run locally

- Extract all files and open START-HERE.html for the offline tour. No Python required for the tour.
- On Windows x64, extract the desktop ZIP and open Dev Panorama.exe. The runtime is included. Use http://127.0.0.1:19453/ and right-click the tray icon for shortcuts, diagnostics or quit.
- For the source edition use Python 3.12 or later. On Windows run start-D28.cmd. On macOS or Linux run sh start-D28.sh from the extracted folder.
- For source builds open http://127.0.0.1:19452/ and start with an idea or a project folder. In AI planner, compare drafts, continue in another tool and export previews. Review tasks and acceptance criteria in Project plan. Use Suggest team in task details or open AI capabilities to choose roles and skills and verify usage.
- In Development workflow, confirm the stages and link or queue the current task. Check progress in Receipts. Select a task, client and session in AI handoff to check readiness. See Versions for changes, Architecture for technical evidence, and Client health for activity.
- Open AI relay lab with or without a project. Pick two tools and practice a handoff in an isolated case. Open View report to preview and export redacted Markdown or JSON. Open Task report in task details to trace handoffs and review decisions.
- Open Data & upgrades to back up projects, inspect previous installations or restore a copy. Keep private backups outside Git and save your source separately. See D28.md.

## Technology stack

| Area | Current evidence |
| --- | --- |
| Project type | Web app with server · Data access |
| Languages and markup | Python · JavaScript · CSS · HTML · C# · Shell |
| Interface | HTML / CSS / JavaScript |
| Server | Python HTTP |
| Database and cache | SQLite |

## Where to start

- `START-HERE.html` — Interactive Luma Booking tour with temporary in-page state.
- `panorama/desktop.py` — Check application files and local data before starting the Windows service, then stop on tray exit.
- `panorama/edition.py` — Select data paths, ports and project commands by runtime.
- `panorama/launch.py` — Check Python, SQLite and app files before serving the local dashboard.
- `panorama/backup.py` — Validate records and restore a detached project with history and no active grants.

## Verification

- Run python -B -m unittest discover -s tests in the app directory.
- With Playwright and Chrome installed, run python -B tests/browser_smoke.py.
- In an enabled project, run python -B .panorama/project.py doctor to check delivered events.

Based on local source and manifests. External services may be missing. Deployment and live connections require separate verification.
<!-- /dev-panorama:docs -->

[D28 user guide](D28.md) · [Source available license](LICENSE) · [Use and distribution](docs/licensing.md#english)

## Product tour

### Try the offline sample

In the D28 sample, try adding a calendar shortcut to Luma Booking. Queue the idea, review the handoff and decide whether to accept the revised work. No AI services or project files are involved.

[![Luma Booking · Simulated handoff between Codex and DeepSeek Harness](docs/assets/sample-en.png)](docs/assets/sample-en.png)

### Inside the full app

Luma Booking needs a bilingual confirmation page. These D24 screenshots show the running app at different stages of that task. The isolated example uses simulated activity without live AI clients. Select any image to view it at full size.

### Overview

See the current task, next action and latest delivery at a glance.

[![Overview · See the current task, next action and latest delivery at a glance.](docs/assets/overview-en.png)](docs/assets/overview-en.png)

### Tasks and ideas

Capture an idea now and decide later whether to queue it. Queueing does not start an agent.

[![Tasks and ideas · Capture an idea now and decide later whether to queue it. Queueing does not start an agent.](docs/assets/tasks-en.png)](docs/assets/tasks-en.png)

### AI handoff

Look back at the handoff from Codex to DeepSeek Harness. Check access and the checkpoint before copying the takeover prompt.

[![AI handoff · Look back at the handoff from Codex to DeepSeek Harness. Check access and the checkpoint before copying the takeover prompt.](docs/assets/handoff-en.png)](docs/assets/handoff-en.png)

### Task collaboration report

After three runs, two platform changes and one return, Claude Code has resubmitted the task for owner review.

[![Task collaboration report · After three runs, two platform changes and one return, Claude Code has resubmitted the task for owner review.](docs/assets/task-report-en.png)](docs/assets/task-report-en.png)
