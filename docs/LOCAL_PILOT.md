# Local pilot: recording browser interactions

This is **pilot instrumentation**, not validated experimental results or a bot detector.

## Safety and scope

- Recording is **off by default**.
- Pilot features only accept requests that reach Flask from loopback (127.0.0.1 or ::1). Do not expose the pilot through a public reverse proxy.
- The operator chooses the traffic label: human, scripted bot, or AI agent. Labels are **not independently verified**.
- Clicking **Start trial** requires consent/authorization. Do not use with real participants until the course team has approved consent language, data handling and retention.
- Captures coarse pointer positions (rounded to 25px), clicks by HTML tag, keyboard **intervals (not keys)**, coarse scroll offsets, and search submissions (not search terms).
- Automatically marks success only when the Green Water Bottle detail page is requested during an active trial.
- Local SQLite data is stored in \`instance/pilot.sqlite3\` (unless \`AGENTSENTRY_DB\` is set); treat it as private research data. Do not commit or upload the database or exported CSV.
- The session cookie is signed with a random secret on each server launch unless \`AGENTSENTRY_SECRET_KEY\` is configured; existing browser trials may stop working after a restart.
- No user identity is verified; attribution to each traffic type must be controlled by experiment protocol. Browser automation may generate different event patterns; do not claim identification based on this pilot.

## Run locally

On macOS/Linux:

\`\`\`bash
export AGENTSENTRY_PILOT=1
python -m flask --app app.app run --host 127.0.0.1
\`\`\`

On Windows PowerShell:

\`\`\`powershell
$env:AGENTSENTRY_PILOT = "1"
python -m flask --app app.app run --host 127.0.0.1
\`\`\`

Open http://127.0.0.1:5000. Choose the correct traffic label, check authorization, click **Start trial**, then complete the Green Water Bottle task. Download the CSV using the **Export pilot CSV** link.

After an unsuccessful/abandoned trial, click **Stop recording** and start a new trial. A successful trial stops automatically.

To disable logging, remove the environment variable or set \`AGENTSENTRY_PILOT=0\` and restart Flask.

Run tests:

\`\`\`bash
python -m unittest discover -s tests -v
\`\`\`

## Data dictionary

The export is **one row per event**, with trial columns repeated. A trial with zero recorded events has one row with blank event fields.

| Field | Definition |
| --- | --- |
| trial_id | Random anonymous UUID for the trial |
| condition | Operator-supplied traffic label |
| started_utc | Server-reported trial start timestamp in UTC |
| completed_utc | Server-reported success timestamp, blank when unfinished |
| duration_ms | Server elapsed time to successful detail-page load, blank when unfinished |
| success | 1 if correct detail page reached, otherwise 0 (including unfinished) |
| event_elapsed_ms | Server event arrival time since trial start |
| event_type | pointer_move, click, key_interval, scroll, search |
| event_value | Coarse location, element tag, timing/offset, or blank |

## Research cautions

Do **not** treat an unfinished trial as a confirmed task failure until the run has formally ended. Timer measures from clicking Start trial to detail page load, including reading time. Event POST requests can arrive after navigation; check event completeness during pilot testing. Avoid training and testing on events from the same trial. Keep analysis session-separated and report sample sizes, failure cases, and limitations.

**Before collecting real participant data:** review the institution's ethics/consent requirements, select a retention/deletion plan, choose secure storage, test scripted bot and agent instrumentation with authorized tools, and document the full procedures.
