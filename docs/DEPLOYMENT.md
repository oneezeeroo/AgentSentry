# Deploying AgentSentry on Render

The first AgentSentry prototype is a public-facing Flask demonstration with a search task. It does **not** collect behavioral telemetry or store participant data.

## Deploy using the Blueprint

1. Sign in at https://dashboard.render.com and connect the GitHub account that can access the private `oneezeeroo/AgentSentry` repository.
2. Select **New > Blueprint** in Render.
3. Select `oneezeeroo/AgentSentry`, using the `main` branch and its root `render.yaml` file.
4. Review the proposed `agentsentry` web service. Confirm that the plan is **Free** before applying.
5. Wait for the deployment to complete, then open the assigned `onrender.com` URL.
6. Search for `Green Water Bottle`, open the item and confirm the completion message appears.

## Configuration

- Python service configuration: `render.yaml`
- Build: `pip install -r requirements.txt`
- Start: `gunicorn app.app:app --bind 0.0.0.0:$PORT`
- Health check: `/`
- Automatic deployment: on commit to the linked branch

Render's free web services may sleep when idle. Open the site before a live Expo demo and allow time for it to wake.

## Data and privacy

Do not use this public demo to collect research participant data until the team has approved consent, retention, collection scope and durable private storage. A free Render web service's local filesystem is ephemeral, so it is not an appropriate persistent source of research records.

Record the public demo URL and deployment verification date here after testing. Do not put access credentials into this file.
