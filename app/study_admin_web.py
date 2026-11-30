"""Temporary, explicitly enabled, operator-only study enrollment page.

Keeps enrollment codes and admin credentials out of build logs and GitHub.
Disable AGENTSENTRY_STUDY_ADMIN_ENABLED after issuing codes.
"""

import csv
import hmac
import io
import os
import secrets

from flask import Blueprint, abort, make_response, render_template_string, request, session

from app.online_study import connect, hash_code

admin = Blueprint("study_admin_web", __name__, url_prefix="/study-admin")

PAGE = """
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AgentSentry | Private enrollment</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:650px;margin:3rem auto;padding:0 1rem}
input,button,select{font:inherit;padding:.5rem;margin:.25rem}
code{word-break:break-all} .note{background:#f2f4f7;padding:1rem}</style>
</head><body>
<h1>AgentSentry study enrollment</h1>
<p class="note">Operator only. Generated codes are displayed once. Never share
the admin token or publish a screenshot of this page. Disable this page after use.</p>
{% if codes %}
<h2>New one-time {{ condition }} codes</h2>
<p>Copy these to a private, access-controlled location now. They cannot be retrieved again.</p>
<ul>{% for code in codes %}<li><code>{{ code }}</code></li>{% endfor %}</ul>
<p><a href="{{ url_for('study_admin_web.index') }}">Return to enrollment</a></p>
{% else %}
<form method="post" action="{{ url_for('study_admin_web.issue') }}" autocomplete="off">
<input type="hidden" name="csrf" value="{{ csrf }}">
<p><label>Admin token<br><input type="password" name="admin_token" required
  autocomplete="off" style="width:95%"></label></p>
<p><label>Traffic group<br>
<select name="condition"><option value="human">Human</option>
<option value="scripted_bot">Scripted bot</option>
<option value="ai_agent">AI agent</option></select></label></p>
<p><label>Number of one-time codes (1–10)<br>
<input type="number" min="1" max="10" value="1" name="count" required></label></p>
<button>Create one-time codes</button>
</form>
<hr>
<h2>Human experiment pack</h2>
<p>Download 18 one-time codes for six participants, with all six task orders.
Save privately immediately; the codes cannot be retrieved again.</p>
<form method="post" action="{{ url_for('study_admin_web.human_pack') }}" autocomplete="off">
<input type="hidden" name="csrf" value="{{ csrf }}">
<p><label>Admin token<br><input type="password" name="admin_token" required
 autocomplete="off" style="width:95%"></label></p>
<button>Download human experiment pack (18 codes)</button>
</form>
<hr>
<h2>Study results</h2>
<form method="post" action="{{ url_for('study_admin_web.results') }}" autocomplete="off">
<input type="hidden" name="csrf" value="{{ csrf }}">
<p><label>Admin token<br><input type="password" name="admin_token" required
  autocomplete="off" style="width:95%"></label></p>
<button name="action" value="summary" type="submit">View trial summary</button>
<button name="action" value="csv" type="submit">Download results CSV</button>
</form>
{% endif %}
</body></html>
"""


def admin_ready():
    return (
        os.environ.get("AGENTSENTRY_STUDY_ADMIN_ENABLED") == "1"
        and bool(os.environ.get("DATABASE_URL"))
        and len(os.environ.get("AGENTSENTRY_SECRET_KEY", "")) >= 32
        and len(os.environ.get("AGENTSENTRY_STUDY_ADMIN_TOKEN", "")) >= 32
    )


def must_be_ready():
    if not admin_ready():
        abort(404)


def private_response(body):
    response = make_response(body)
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    return response


@admin.get("/")
def index():
    must_be_ready()
    csrf = secrets.token_urlsafe(24)
    session["admin_issue_csrf"] = csrf
    return private_response(render_template_string(PAGE, csrf=csrf, codes=None))


@admin.post("/issue")
def issue():
    must_be_ready()
    # A signed session CSRF token plus the administrator secret protects this action.
    csrf = session.get("admin_issue_csrf", "")
    submitted = request.form.get("csrf", "")
    if not csrf or not hmac.compare_digest(submitted, csrf):
        abort(403, description="Study admin diagnostic: SESSION_CSRF")
    supplied = request.form.get("admin_token", "")
    expected = os.environ["AGENTSENTRY_STUDY_ADMIN_TOKEN"]
    if not hmac.compare_digest(supplied, expected):
        abort(403, description="Study admin diagnostic: ADMIN_TOKEN")
    condition = request.form.get("condition")
    if condition not in {"human", "scripted_bot", "ai_agent"}:
        abort(400)
    try:
        count = int(request.form.get("count", ""))
    except ValueError:
        abort(400)
    if not 1 <= count <= 10:
        abort(400)
    codes = [secrets.token_urlsafe(24) for _ in range(count)]
    with connect() as db:
        for code in codes:
            db.execute(
                "INSERT INTO study_codes(code_hash, condition) VALUES (%s,%s)",
                (hash_code(code), condition),
            )
    session.pop("admin_issue_csrf", None)
    return private_response(render_template_string(PAGE, csrf=None, codes=codes, condition=condition))


HUMAN_TASK_ORDERS = (
    ("easy", "medium", "hard"),
    ("easy", "hard", "medium"),
    ("medium", "easy", "hard"),
    ("medium", "hard", "easy"),
    ("hard", "easy", "medium"),
    ("hard", "medium", "easy"),
)


@admin.post("/human-pack")
def human_pack():
    must_be_ready()
    csrf = session.get("admin_issue_csrf", "")
    if not csrf or not hmac.compare_digest(request.form.get("csrf", ""), csrf):
        abort(403, description="Study admin diagnostic: SESSION_CSRF")
    if not hmac.compare_digest(request.form.get("admin_token", ""),
                               os.environ["AGENTSENTRY_STUDY_ADMIN_TOKEN"]):
        abort(403, description="Study admin diagnostic: ADMIN_TOKEN")

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["participant", "task_order", "assigned_task", "one_time_code",
                     "started_at_utc", "notes"])
    with connect() as db:
        for number, tasks in enumerate(HUMAN_TASK_ORDERS, start=1):
            for order, task in enumerate(tasks, start=1):
                # A fixed alphanumeric prefix also avoids spreadsheet formula prefixes.
                code = "H" + secrets.token_urlsafe(24)
                db.execute(
                    "INSERT INTO study_codes(code_hash, condition) VALUES (%s,%s)",
                    (hash_code(code), "human"),
                )
                writer.writerow([f"H{number:02d}", order, task, code, "", ""])
    session.pop("admin_issue_csrf", None)
    response = private_response(out.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=agentsentry-human-experiment-pack.csv"
    return response


SUMMARY_PAGE = """
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AgentSentry | Pilot Results</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:760px;margin:2rem auto;padding:0 1rem}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:.6rem;text-align:left}
.notice{background:#f2f4f7;padding:1rem}</style></head><body>
<h1>AgentSentry pilot results</h1>
<p class="notice">These are observed trial records, not AI-agent classification accuracy.
Counts include correct and incorrect confirmed selections; unfinished trials should not automatically be treated as failures. Separate protocols and tasks using the CSV.</p>
<p><strong>Recorded trials:</strong> {{ total }} &nbsp;
<strong>Completed:</strong> {{ completed }} &nbsp;
<strong>Still incomplete:</strong> {{ total - completed }}</p>
<table><thead><tr><th>Group</th><th>Trials</th><th>Completed</th><th>Average completion (seconds)</th></tr></thead><tbody>
{% for row in groups %}
<tr><td>{{ row[0] }}</td><td>{{ row[1] }}</td><td>{{ row[2] }}</td>
<td>{{ "%.2f"|format(row[3] / 1000) if row[3] is not none else "—" }}</td></tr>
{% endfor %}
</tbody></table>
<p><a href="{{ url_for('study_admin_web.index') }}">Back to admin tools</a></p>
</body></html>
"""


@admin.post("/results")
def results():
    must_be_ready()
    csrf = session.get("admin_issue_csrf", "")
    supplied_csrf = request.form.get("csrf", "")
    if not csrf or not hmac.compare_digest(supplied_csrf, csrf):
        abort(403, description="Study admin diagnostic: SESSION_CSRF")
    supplied_token = request.form.get("admin_token", "")
    expected_token = os.environ["AGENTSENTRY_STUDY_ADMIN_TOKEN"]
    if not hmac.compare_digest(supplied_token, expected_token):
        abort(403, description="Study admin diagnostic: ADMIN_TOKEN")
    action = request.form.get("action")
    if action not in {"summary", "csv"}:
        abort(400)

    with connect() as db:
        if action == "summary":
            with db.cursor() as cur:
                cur.execute("""SELECT condition, COUNT(*), COUNT(*) FILTER (WHERE completed_at IS NOT NULL),
                       AVG(duration_ms) FILTER (WHERE completed_at IS NOT NULL)
                       FROM study_trials GROUP BY condition ORDER BY condition""")
                groups = cur.fetchall()
            total = sum(row[1] for row in groups)
            completed = sum(row[2] for row in groups)
            return private_response(render_template_string(
                SUMMARY_PAGE, total=total, completed=completed, groups=groups
            ))

        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["trial_id", "condition", "started_at", "completed_at",
                         "duration_ms", "success", "event_elapsed_ms",
                         "event_type", "event_value", "task", "protocol"])
        with db.cursor() as cur:
            cur.execute("""SELECT t.id, t.condition, t.started_at, t.completed_at,
                       t.duration_ms, t.success, e.elapsed_ms, e.kind, e.value, COALESCE(to_jsonb(t)->>'task', 'legacy'), COALESCE(to_jsonb(t)->>'protocol', 'open_v1')
                       FROM study_trials t LEFT JOIN study_events e ON e.trial_id=t.id
                       ORDER BY t.started_at, e.id""")
            for row in cur:
                writer.writerow(row)

    response = private_response(out.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=agentsentry-pilot-results.csv"
    return response
