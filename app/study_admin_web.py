"""Temporary, explicitly enabled, operator-only study enrollment page.

Keeps enrollment codes and admin credentials out of build logs and GitHub.
Disable AGENTSENTRY_STUDY_ADMIN_ENABLED after issuing codes.
"""

import csv
import hmac
import io
import os
import secrets
from datetime import datetime, timedelta, timezone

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
<p>Phase: {{ phase }}; assigned task: {{ assigned_task or "unassigned" }}; batch: {{ batch }}</p>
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
<p><label>Study phase <select name="phase"><option value="pilot">Pilot / smoke test</option><option value="final">Final experiment (bot or agent)</option></select></label></p>
<p><label>Assigned task <select name="task"><option value="">Unassigned (pilot only)</option><option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option></select></label></p>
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
<h2>Automated experiment packs</h2>
<p>Each pack creates nine final experiment codes: three Easy, three Medium, three Hard.
Download once and store privately. These codes are not for pilot tests.</p>
<form method="post" action="{{ url_for('study_admin_web.automation_pack') }}" autocomplete="off">
<input type="hidden" name="csrf" value="{{ csrf }}">
<p><label>Admin token<br><input type="password" name="admin_token" required
 autocomplete="off" style="width:95%"></label></p>
<button name="condition" value="scripted_bot" type="submit">Download scripted bot pack (9 codes)</button>
<button name="condition" value="ai_agent" type="submit">Download AI agent pack (9 codes)</button>
</form>
<hr>
<h2>Study results</h2>
<form method="post" action="{{ url_for('study_admin_web.results') }}" autocomplete="off">
<input type="hidden" name="csrf" value="{{ csrf }}">
<p><label>Admin token<br><input type="password" name="admin_token" required
  autocomplete="off" style="width:95%"></label></p>
<p><label>Study phase <select name="phase"><option value="final" selected>Final experiments only</option><option value="all">All results</option><option value="pilot">Pilot tests</option><option value="unclassified">Historical / unclassified</option></select></label></p>
<p><label>Traffic group <select name="condition"><option value="all">All groups</option><option value="human">Human</option><option value="scripted_bot">Scripted bot</option><option value="ai_agent">AI agent</option></select></label></p>
<p><label>Difficulty <select name="task"><option value="all">All difficulties</option><option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option><option value="legacy">Legacy</option></select></label></p>
<p><label>Start date (UTC, optional) <input type="date" name="from_date"></label>
<label>End date (UTC, inclusive) <input type="date" name="to_date"></label></p>
<p><label>Latest N trials (blank = all matching) <input type="number" min="1" max="10000" name="latest"></label></p>
<p><label>Batch ID (optional, exact match) <input name="batch" maxlength="16"></label></p>
<p>Filters apply together using trial start time. Incorrect and unfinished trials are included. Downloads never delete records.</p>
<button name="action" value="summary" type="submit">Preview matching trials</button>
<button name="action" value="csv" type="submit">Download raw events CSV</button>
<button name="action" value="trials" type="submit">Download trial summary CSV</button>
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
    phase = request.form.get("phase", "pilot")
    task = request.form.get("task", "") or None
    if phase not in {"pilot", "final"} or task not in {None, "easy", "medium", "hard"}:
        abort(400)
    if phase == "final" and (condition == "human" or task is None):
        abort(400, "Use the human pack for final human trials; assign a difficulty for final bot/agent codes.")
    batch = secrets.token_hex(8)
    codes = ["C" + secrets.token_urlsafe(24) for _ in range(count)]
    with connect() as db:
        for code in codes:
            db.execute(
                """INSERT INTO study_codes(code_hash, condition, assigned_task, study_phase, batch_id)
                   VALUES (%s,%s,%s,%s,%s)""",
                (hash_code(code), condition, task, phase, batch),
            )
    session.pop("admin_issue_csrf", None)
    return private_response(render_template_string(PAGE, csrf=None, codes=codes, condition=condition, phase=phase, assigned_task=task, batch=batch))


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
    batch = secrets.token_hex(8)
    writer.writerow(["participant", "task_order", "assigned_task", "one_time_code",
                     "started_at_utc", "notes", "study_phase", "batch_id"])
    with connect() as db:
        for number, tasks in enumerate(HUMAN_TASK_ORDERS, start=1):
            for order, task in enumerate(tasks, start=1):
                # A fixed alphanumeric prefix also avoids spreadsheet formula prefixes.
                code = "H" + secrets.token_urlsafe(24)
                db.execute(
                    """INSERT INTO study_codes(code_hash, condition, participant_id, trial_order,
                       assigned_task, study_phase, batch_id) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                    (hash_code(code), "human", f"H{number:02d}", order, task, "final", batch),
                )
                writer.writerow([f"H{number:02d}", order, task, code, "", "", "final", batch])
    session.pop("admin_issue_csrf", None)
    response = private_response(out.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = f"attachment; filename=agentsentry-human-experiment-pack-{batch}.csv"
    return response


@admin.post("/automation-pack")
def automation_pack():
    must_be_ready()
    csrf = session.get("admin_issue_csrf", "")
    if not csrf or not hmac.compare_digest(request.form.get("csrf", ""), csrf):
        abort(403, description="Study admin diagnostic: SESSION_CSRF")
    if not hmac.compare_digest(request.form.get("admin_token", ""),
                               os.environ["AGENTSENTRY_STUDY_ADMIN_TOKEN"]):
        abort(403, description="Study admin diagnostic: ADMIN_TOKEN")
    condition = request.form.get("condition")
    if condition not in {"scripted_bot", "ai_agent"}:
        abort(400)
    batch = secrets.token_hex(8)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["condition", "replicate", "assigned_task", "one_time_code",
                     "study_phase", "batch_id"])
    with connect() as db:
        for task in ("easy", "medium", "hard"):
            for replicate in range(1, 4):
                code = "C" + secrets.token_urlsafe(24)
                db.execute(
                    """INSERT INTO study_codes(code_hash, condition, assigned_task,
                       study_phase, batch_id) VALUES (%s,%s,%s,%s,%s)""",
                    (hash_code(code), condition, task, "final", batch),
                )
                writer.writerow([condition, replicate, task, code, "final", batch])
    session.pop("admin_issue_csrf", None)
    response = private_response(out.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = f"attachment; filename=agentsentry-{condition}-experiment-pack-{batch}.csv"
    return response


SUMMARY_PAGE = """
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AgentSentry | Results preview</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:.5rem;text-align:left}
.notice{background:#f2f4f7;padding:1rem}</style></head><body>
<h1>Matching experimental trials</h1>
<p class="notice">{{ filters }}. Snapshot at {{ exported_at }} UTC. Includes incorrect and unfinished trials.</p>
<p><strong>{{ rows|length }} matching trials</strong> — {{ completed }} confirmed, {{ correct }} correct, {{ completed - correct }} incorrect, {{ rows|length - completed }} unfinished.</p>
{% if rows %}<p>Newest start: {{ rows[0][2] }} | Oldest start: {{ rows[-1][2] }}</p>{% endif %}
<table><thead><tr><th>Start</th><th>Phase</th><th>Group</th><th>Participant</th><th>Task / order</th><th>Batch</th><th>Outcome</th><th>Trial ID</th></tr></thead><tbody>
{% for r in rows %}<tr><td>{{ r[2] }}</td><td>{{ r[11] }}</td><td>{{ r[1] }}</td><td>{{ r[8] or "—" }}</td><td>{{ r[6] }} / {{ r[9] or "—" }}</td><td>{{ r[12] or "—" }}</td><td>{{ "Unfinished" if r[3] is none else ("Correct" if r[5] else "Incorrect") }}</td><td>{{ r[0] }}</td></tr>{% endfor %}
</tbody></table>
<p><a href="{{ url_for('study_admin_web.index') }}">Back to admin tools</a></p>
</body></html>
"""

BASE_FIELDS = ["trial_id", "condition", "started_at", "completed_at", "duration_ms",
               "success", "task", "protocol", "participant_id", "trial_order",
               "assigned_task", "study_phase", "batch_id"]
BASE_SQL = """t.id, t.condition, t.started_at, t.completed_at, t.duration_ms,
    t.success, t.task, t.protocol, t.participant_id, t.trial_order,
    t.assigned_task, t.study_phase, t.batch_id"""
EVENT_FIELDS = ["event_elapsed_ms", "event_type", "event_value"]
COUNT_FIELDS = ["event_count", "pointer_move_count", "click_count", "key_interval_count",
                "scroll_count", "search_count"]


def selection(form):
    """Select whole trials, not individual event rows."""
    phase = form.get("phase", "final")
    group = form.get("condition", "all")
    task = form.get("task", "all")
    if phase not in {"all", "final", "pilot", "unclassified"} or group not in {
        "all", "human", "scripted_bot", "ai_agent"
    } or task not in {"all", "easy", "medium", "hard", "legacy"}:
        abort(400)
    clauses, params = [], []
    for field, value in (("study_phase", phase), ("condition", group), ("task", task)):
        if value != "all":
            clauses.append(field + "=%s")
            params.append(value)
    try:
        start = datetime.strptime(form["from_date"], "%Y-%m-%d").replace(tzinfo=timezone.utc) if form.get("from_date") else None
        end = datetime.strptime(form["to_date"], "%Y-%m-%d").replace(tzinfo=timezone.utc) + timedelta(days=1) if form.get("to_date") else None
        latest = int(form["latest"]) if form.get("latest") else None
    except (ValueError, OverflowError):
        abort(400)
    if (start and end and start >= end) or (latest is not None and not 1 <= latest <= 10000):
        abort(400)
    if start:
        clauses.append("started_at >= %s")
        params.append(start)
    if end:
        clauses.append("started_at < %s")
        params.append(end)
    batch = form.get("batch", "").strip()
    if batch:
        if len(batch) != 16 or any(c not in "0123456789abcdef" for c in batch):
            abort(400)
        clauses.append("batch_id=%s")
        params.append(batch)
    sql = "WITH selected AS (SELECT * FROM study_trials"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY started_at DESC, id DESC"
    if latest is not None:
        sql += " LIMIT %s"
        params.append(latest)
    sql += ") "
    description = f"Phase: {phase}; group: {group}; task: {task}; dates: {form.get('from_date') or 'any'} to {form.get('to_date') or 'any'}; latest: {latest or 'all'}; batch: {batch or 'all'}"
    return sql, params, description, phase, group


def results_query(form, action):
    sql, params, description, phase, group = selection(form)
    if action == "csv":
        sql += "SELECT " + BASE_SQL + ", e.elapsed_ms, e.kind, e.value FROM selected t LEFT JOIN study_events e ON e.trial_id=t.id ORDER BY t.started_at DESC, t.id DESC, e.id"
        fields = BASE_FIELDS + EVENT_FIELDS
    else:
        sql += "SELECT " + BASE_SQL + """, c.total, c.pointer, c.clicks, c.keys, c.scrolls, c.searches
            FROM selected t CROSS JOIN LATERAL (
              SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE kind='pointer_move') AS pointer,
              COUNT(*) FILTER (WHERE kind='click') AS clicks,
              COUNT(*) FILTER (WHERE kind='key_interval') AS keys,
              COUNT(*) FILTER (WHERE kind='scroll') AS scrolls,
              COUNT(*) FILTER (WHERE kind='search') AS searches
              FROM study_events WHERE trial_id=t.id
            ) c ORDER BY t.started_at DESC, t.id DESC"""
        fields = BASE_FIELDS + COUNT_FIELDS
    return sql, params, fields, description, phase, group


@admin.post("/results")
def results():
    must_be_ready()
    csrf = session.get("admin_issue_csrf", "")
    if not csrf or not hmac.compare_digest(request.form.get("csrf", ""), csrf):
        abort(403, description="Study admin diagnostic: SESSION_CSRF")
    if not hmac.compare_digest(request.form.get("admin_token", ""),
                               os.environ["AGENTSENTRY_STUDY_ADMIN_TOKEN"]):
        abort(403, description="Study admin diagnostic: ADMIN_TOKEN")
    action = request.form.get("action")
    if action not in {"summary", "csv", "trials"}:
        abort(400)
    sql, params, fields, description, phase, group = results_query(request.form, action)
    now = datetime.now(timezone.utc)
    with connect() as db:
        with db.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    if action == "summary":
        return private_response(render_template_string(
            SUMMARY_PAGE, rows=rows, filters=description,
            exported_at=now.strftime("%Y-%m-%d %H:%M:%S"),
            completed=sum(r[3] is not None for r in rows),
            correct=sum(r[3] is not None and bool(r[5]) for r in rows)))
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(fields)
    writer.writerows(rows)
    response = private_response(out.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    kind = "events" if action == "csv" else "trials"
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    response.headers["Content-Disposition"] = f"attachment; filename=agentsentry-{phase}-{group}-{kind}-{stamp}.csv"
    return response
