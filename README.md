# AgentSentry

AgentSentry is an IS432 research prototype exploring whether browser interaction behavior can help distinguish human users, traditional automated bots, and autonomous AI agents.

## Current status

The first Flask prototype has a searchable product catalog. The sample task is to find the **Green Water Bottle** and open its detail page. On the main branch, telemetry is disabled. The experimental local-only pilot branch adds opt-in event timing and trial recording; it does not perform classification.

## Run locally

Requires Python 3.10+.

```bash
python -m venv .venv
```

Activate the virtual environment:

- macOS/Linux: `source .venv/bin/activate`
- Windows PowerShell: `.venv\Scripts\Activate.ps1`

Then:

```bash
python -m pip install -r requirements.txt
python -m flask --app app.app run --debug
```

Open `http://127.0.0.1:5000`.

## Optional local pilot (feature branch)

See [local pilot instructions](docs/LOCAL_PILOT.md) for enabling anonymous, opt-in tracking on localhost and exporting trial data. The public deployment remains telemetry-off by default.

## Experimental Render study (separate from public catalog)

The access-controlled, PostgreSQL-backed online study is disabled by default. See [Render study setup and privacy review](docs/RENDER_STUDY.md). Do not enable participant collection before research consent and retention review.

## Run tests

```bash
python -m unittest discover -s tests -v
```

## Planned development

After the team checks the prototype locally, we will finalize the task instructions and privacy rules, add additional tasks, design anonymous session/event records, and test controlled human, scripted-bot, and AI-agent sessions. Findings will be based on collected evidence.

See [the project plan](docs/PROJECT_PLAN.md) and [AI assistance log](docs/AI_USE_LOG.md). This repository contains drafts and code that the team must verify before using in course submissions.
