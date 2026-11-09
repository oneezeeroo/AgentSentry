# Render online study (draft; not enabled)

The existing public site at \`/\` stays unchanged. This feature adds a separate \`/study/\` workflow for **approved, supervised pilots**. No study collection takes place unless all required settings are configured and the feature switch is enabled.

## What is stored

The study uses a dedicated PostgreSQL database with random trial UUIDs, operator-assigned group labels (human, scripted_bot, ai_agent), UTC start/end timestamps, coarse mouse position (25-pixel bins), click tag (not element contents), keyboard **intervals** (never actual keys), coarse scrolling, search submission event, and task completion. The study does **not** intentionally store name, email, raw typed input, or IP address. Browser, Render, and database providers can still have ordinary operational logs. Codes are hashed at rest, one-time use, and distributed privately by the operator. A group label is **not** proof of actor identity.

## Before any real participant

- Obtain instructor/institutional approval for human subjects, consent wording, recruitment, retention, secure access, deletion, and data export.
- Decide whether the study should collect pointer and typing timings at all.
- Define standardized tasks and protocols for all three traffic types.
- Decide how long to retain data, how participants request deletion, who can use the admin export token, and where to store exported CSVs.
- Do not claim agent detection accuracy until sufficient held-out labeled sessions exist.

## Database setup

Create a **separate** Render PostgreSQL database in the same region as the web service. Do not use the Render web service filesystem: it is ephemeral. Render's Free Postgres plan currently expires 30 days after creation and offers no managed backups; export and securely back up pilot data as approved. The free plan is a pilot convenience, not archival research storage.

Install dependencies: \`python -m pip install -r requirements.txt\`.

Set \`DATABASE_URL\` in a **private operator terminal** to the database connection URL (prefer the internal URL from an authorized Render service, or use the external URL on your own secure device). NEVER add this value to GitHub. Then initialize:

\`\`\`bash
python -m app.study_admin init
python -m app.study_admin issue human 3
python -m app.study_admin issue scripted_bot 3
python -m app.study_admin issue ai_agent 3
\`\`\`

Give each generated one-time code privately to the correct tester. Codes are shown only once. The script hashes them for storage.

## Render environment settings

In your Render web service **Environment** section, configure:

| Name | Value |
| --- | --- |
| \`DATABASE_URL\` | Secure PostgreSQL connection URL, preferably the internal one |
| \`AGENTSENTRY_SECRET_KEY\` | Long cryptographically random secret, at least 32 bytes |
| \`AGENTSENTRY_STUDY_ADMIN_TOKEN\` | Different long random bearer token (at least 32 chars) |
| \`AGENTSENTRY_STUDY_ENABLED\` | \`0\` initially; set to \`1\` only after the above safeguards and testing |
| \`AGENTSENTRY_PILOT\` | Keep \`0\` (local-only pilot feature) |

Never paste secret values in GitHub, chat, screenshots, or Expo materials. A random secret can be generated locally with \`python -c "import secrets; print(secrets.token_urlsafe(48))"\`. Use **different** generated values for the two secrets.

## Deploy and test

1. Keep the pull request as **draft** until tests and consent review are complete. Prefer a separate staging Render service for testing; do not enable collection on the public demonstration site first.
2. Run \`python -m unittest discover -s tests -v\` and review failure details.
3. After the study tables are initialized and you approve a supervised pilot, set \`AGENTSENTRY_STUDY_ENABLED=1\`.
4. Open \`https://YOUR-RENDER-HOST/study/\`, enter one private code, read the approved consent information, start a trial, search for the Green Water Bottle, and open the detail page.
5. Export with an authenticated request using a private command-line client, not a browser URL with token parameters. For example, in a trusted private shell with \`STUDY_ADMIN_TOKEN\` set:
   \`curl -H "Authorization: Bearer $STUDY_ADMIN_TOKEN" https://YOUR-RENDER-HOST/study/export -o agentsentry-study.csv\`
   For PowerShell use \`Invoke-WebRequest -Headers @{Authorization="Bearer $env:STUDY_ADMIN_TOKEN"} -Uri "https://YOUR-RENDER-HOST/study/export" -OutFile agentsentry-study.csv\`.
6. Store exports privately and remove temporary copies. Deactivate study collection by setting \`AGENTSENTRY_STUDY_ENABLED=0\` when done.

## Interpretation and constraints

An incomplete row (success=FALSE, completed_at empty) can mean abandoned or stopped rather than a confirmed failure. The timestamp interval begins when a tester starts the trial and ends at the target detail page, including reading time. Browser event sending is best effort, so some last-second events can be dropped during navigation. Keep train/test sets separated by whole session. Do not interpret classification outputs as an independent verification that a session came from an agent.

**No results have been collected or validated by this pull request.**

## Fast enrollment from the Render staging browser

This branch includes a **temporary operator-only enrollment page** at \`/study-admin/\`.
It is disabled by default and is separate from \`/study/\`.

1. Ensure database schema initialization succeeded. In **staging** Environment, add
   \`AGENTSENTRY_STUDY_ADMIN_ENABLED=1\` and redeploy the latest branch commit.
   Keep \`AGENTSENTRY_STUDY_ENABLED=0\` for now.
2. Open \`https://agentsentry-study-staging.onrender.com/study-admin/\`.
3. Paste the already-configured admin token in the password field; do **not** paste it in chat.
4. Choose the traffic group, select a code count, and click **Create one-time codes**.
5. Store the displayed codes in a secure private location and distribute each code
   privately to a correctly labeled authorized tester.
6. After issuing codes, immediately set \`AGENTSENTRY_STUDY_ADMIN_ENABLED=0\`
   and redeploy staging. Never leave this administrative page enabled indefinitely.
7. Only after reviewed participant consent and protocols, set
   \`AGENTSENTRY_STUDY_ENABLED=1\` and test \`/study/\` with a single authorized pilot.

The page requires both an unguessable admin token and a CSRF token; it stores only
one-way hashes of generated enrollment codes. It serves \`Cache-Control: no-store\`.
Avoid screenshots of code output, and never copy the admin token into a URL.
