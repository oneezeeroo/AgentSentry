# AgentSentry

AgentSentry is an IS432 research prototype exploring whether browser interaction behavior can help distinguish human users, traditional automated bots, and autonomous AI agents.

## Current status

The first Flask prototype has a searchable product catalog. The sample task is to find the **Green Water Bottle** and open its detail page. This version does **not** collect mouse, typing, or session data. It does not perform classification yet.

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

## Run tests

```bash
python -m unittest discover -s tests -v
```

## Planned development

After the team checks the prototype locally, we will finalize the task instructions and privacy rules, add additional tasks, design anonymous session/event records, and test controlled human, scripted-bot, and AI-agent sessions. Findings will be based on collected evidence.

See [the project plan](docs/PROJECT_PLAN.md) and [AI assistance log](docs/AI_USE_LOG.md). This repository contains drafts and code that the team must verify before using in course submissions.
