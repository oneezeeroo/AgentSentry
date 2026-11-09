"""Opt-in remote study with controlled enrollment and durable PostgreSQL storage.

This module is inactive unless the study environment is explicitly configured.
No passwords, search strings, or raw keystrokes are collected.
"""

import csv
import hashlib
import hmac
import io
import os
import secrets
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

from flask import Blueprint, abort, current_app, jsonify, make_response, render_template_string, request, session

study = Blueprint("study", __name__, url_prefix="/study")

TYPES = {"pointer_move", "click", "key_interval", "scroll", "search"}
MAX_EVENTS = 2500
CATALOG = [
    ("a1", "Blue Notebook", "Office"),
    ("a2", "Green Water Bottle", "Travel"),
    ("a3", "Black Backpack", "Travel"),
    ("a4", "Red Pen", "Office"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS study_codes (
  code_hash TEXT PRIMARY KEY,
  condition TEXT NOT NULL CHECK (condition IN ('human', 'scripted_bot', 'ai_agent')),
  claimed_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS study_trials (
  id UUID PRIMARY KEY,
  condition TEXT NOT NULL,
  started_at TIMESTAMPTZ NOT NULL,
  completed_at TIMESTAMPTZ,
  duration_ms INTEGER,
  success BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE IF NOT EXISTS study_events (
  id BIGSERIAL PRIMARY KEY,
  trial_id UUID NOT NULL REFERENCES study_trials(id),
  elapsed_ms INTEGER NOT NULL,
  kind TEXT NOT NULL,
  value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS study_event_trial_idx ON study_events(trial_id);
"""


def enabled():
    return (
        os.environ.get("AGENTSENTRY_STUDY_ENABLED") == "1"
        and bool(os.environ.get("DATABASE_URL"))
        and bool(os.environ.get("AGENTSENTRY_SECRET_KEY"))
        and bool(os.environ.get("AGENTSENTRY_STUDY_ADMIN_TOKEN"))
        and len(os.environ.get("AGENTSENTRY_STUDY_ADMIN_TOKEN", "")) >= 32
    )


def require_enabled():
    if not enabled():
        abort(404)


def connect():
    import psycopg

    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5)


def hash_code(code):
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def check_origin():
    """Require an exact trusted public Origin, not Render's internal proxy hostname."""
    origin = request.headers.get("Origin")
    if not origin:
        return
    allowed = os.environ.get("AGENTSENTRY_STUDY_PUBLIC_ORIGIN", "").rstrip("/")
    if not allowed:
        # Only use request host for locally run development. Render must configure its public origin.
        allowed = f"{request.scheme}://{request.host}" if not request.host.endswith(".onrender.com") else ""
    if not allowed or not hmac.compare_digest(origin, allowed):
        abort(403)


def require_admin():
    expected = os.environ["AGENTSENTRY_STUDY_ADMIN_TOKEN"]
    supplied = request.headers.get("Authorization", "")
    if not supplied.startswith("Bearer ") or not hmac.compare_digest(supplied[7:], expected):
        abort(403)


def trial_id():
    return session.get("study_trial_id")


STUDY_PAGE = """
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AgentSentry | Approved research pilot</title>
<style>
body{font:16px/1.5 system-ui,sans-serif;max-width:740px;margin:3rem auto;padding:0 1rem}
input,button{font:inherit;padding:.5rem} li{margin:1rem 0}
.notice{background:#eef2f6;padding:1rem;border-radius:.5rem}
</style></head><body>
<h1>AgentSentry — Research pilot</h1>
{% if not active %}
<section class="notice">
<p>This is an experimental website. If you agree, the study records anonymous trial IDs,
task completion, approximate mouse positions, click element types, scrolling, typing
intervals (but not typed characters), and event timestamps.</p>
<p>No names, email addresses, or typed text are requested or stored in the study database.
Server providers may separately retain ordinary access logs. Participation is voluntary.
Ask the study organizer about retention, withdrawal, and how your data will be used.</p>
</section>
<form method="post" action="{{ url_for('study.start') }}">
  <p><label>One-time study code <input name="code" required autocomplete="off"></label></p>
  <p><label><input type="checkbox" name="consent" value="yes" required>
  I have read the study notice, was given the team's approved study information, and agree to this trial.</label></p>
  <button>Begin trial</button>
</form>
{% else %}
<p class="notice">Active anonymous trial. You may stop at any time.</p>
<form method="post" action="{{ url_for('study.stop') }}">
<input type="hidden" name="csrf" value="{{ csrf }}">
<button>Stop trial</button></form>
<h2>Find an item</h2>
<p>Task: find the <strong>Green Water Bottle</strong> and open its detail page.</p>
<form method="get" action="{{ url_for('study.index') }}" id="catalog-form">
<label for="q">Catalog search</label>
<input name="q" id="q" type="search" value="{{ query }}" placeholder="Search items">
<button>Search</button></form>
<ul>
{% for item in items %}
<li><a href="{{ url_for('study.item', item_id=item[0]) }}">{{ item[1] }}</a> ({{ item[2] }})</li>
{% else %}<li>No matching items.</li>{% endfor %}
</ul>
<script>
(() => {
  const csrf = {{ csrf | tojson }};
  const send = (kind, value = "") => {
    fetch({{ url_for('study.event') | tojson }}, {
      method:"POST", credentials:"same-origin", keepalive:true,
      headers:{"Content-Type":"application/json","X-Study-CSRF":csrf},
      body:JSON.stringify({kind,value})
    }).catch(() => {});
  };
  let moveAt=0, scrollAt=0, keyAt=null;
  document.addEventListener("pointermove",e=>{
    const now=performance.now();
    if(now-moveAt>=250){
      moveAt=now;
      send("pointer_move", [Math.max(0,Math.min(10000,Math.round(e.clientX/25)*25)),
                            Math.max(0,Math.min(10000,Math.round(e.clientY/25)*25))]);
    }
  },{passive:true});
  document.addEventListener("click",e=>{
    const el=e.target.closest("a,button,input");
    send("click",el?el.tagName.toLowerCase():"other");
  },{capture:true});
  document.addEventListener("keydown",()=>{
    const now=performance.now();
    if(keyAt!==null)send("key_interval",Math.min(10000,Math.round(now-keyAt)));
    keyAt=now;
  });
  document.addEventListener("scroll",()=>{
    const now=performance.now();
    if(now-scrollAt>=250){scrollAt=now;send("scroll",Math.round(window.scrollY/50)*50);}
  },{passive:true});
  document.getElementById("catalog-form").addEventListener("submit",()=>send("search"));
})();
</script>
{% endif %}</body></html>
"""

DETAIL_PAGE = """
<!doctype html><html lang="en"><head><meta charset="utf-8"><title>AgentSentry | Detail</title></head>
<body style="font:16px/1.5 system-ui,sans-serif;max-width:740px;margin:3rem auto;padding:0 1rem">
<a href="{{ url_for('study.index') }}">Return to study</a>
<h1>{{ name }}</h1><p>Category: {{ category }}</p>
{% if success %}<p><strong>Search task completed. Thank you.</strong></p>{% endif %}
</body></html>
"""


@study.get("/")
def index():
    require_enabled()
    active = bool(trial_id())
    query = request.args.get("q", "")[:100].strip()
    items = [x for x in CATALOG if query.casefold() in x[1].casefold()]
    return render_template_string(STUDY_PAGE, active=active, csrf=session.get("study_csrf"),
                                  query=query, items=items)


@study.post("/start")
def start():
    require_enabled()
    check_origin()
    if trial_id():
        abort(409)
    if request.form.get("consent") != "yes":
        abort(400)
    code = request.form.get("code", "")
    if not 16 <= len(code) <= 128:
        abort(400)
    now = datetime.now(timezone.utc)
    new_id = str(uuid.uuid4())
    with connect() as db:
        row = db.execute(
            """UPDATE study_codes SET claimed_at=%s
               WHERE code_hash=%s AND claimed_at IS NULL
               RETURNING condition""",
            (now, hash_code(code))
        ).fetchone()
        if row is None:
            abort(403, "Invalid or already used study code")
        db.execute(
            "INSERT INTO study_trials(id, condition, started_at) VALUES (%s,%s,%s)",
            (new_id, row[0], now)
        )
    session["study_trial_id"] = new_id
    session["study_start_mono"] = time.monotonic()
    session["study_csrf"] = secrets.token_urlsafe(24)
    return make_response("", 303, {"Location": "/study/"})


@study.post("/stop")
def stop():
    require_enabled()
    check_origin()
    if not trial_id() or not hmac.compare_digest(
        request.form.get("csrf", ""), session.get("study_csrf", "")
    ):
        abort(403)
    session.pop("study_trial_id", None)
    session.pop("study_start_mono", None)
    session.pop("study_csrf", None)
    return make_response("", 303, {"Location": "/study/"})


@study.get("/items/<item_id>")
def item(item_id):
    require_enabled()
    match = next((x for x in CATALOG if x[0] == item_id), None)
    if match is None:
        abort(404)
    if not trial_id():
        return make_response("", 303, {"Location": "/study/"})
    success = item_id == "a2"
    if success:
        with connect() as db:
            db.execute(
                """UPDATE study_trials SET success=TRUE, completed_at=%s,
                   duration_ms=%s WHERE id=%s AND success=FALSE""",
                (datetime.now(timezone.utc),
                 max(0, min(86400000, int((time.monotonic()-session["study_start_mono"])*1000))),
                 trial_id())
            )
        session.pop("study_trial_id", None)
        session.pop("study_start_mono", None)
        session.pop("study_csrf", None)
    return render_template_string(DETAIL_PAGE, name=match[1], category=match[2], success=success)


def valid_event(kind, value):
    if not isinstance(kind, str) or kind not in TYPES:
        return None
    if kind == "pointer_move":
        if (not isinstance(value, list) or len(value) != 2 or
            not all(type(v) is int and 0 <= v <= 10000 for v in value)):
            return None
        return f"{value[0]},{value[1]}"
    if kind in {"key_interval", "scroll"}:
        if type(value) is not int or not 0 <= value <= 100000:
            return None
        return str(value)
    if kind == "click":
        return value if isinstance(value, str) and value in {"a", "button", "input", "other"} else None
    return "" if value == "" else None


@study.post("/event")
def event():
    require_enabled()
    check_origin()
    if not trial_id() or not hmac.compare_digest(
        request.headers.get("X-Study-CSRF", ""), session.get("study_csrf", "")
    ):
        abort(403)
    if request.content_length is not None and request.content_length > 512:
        abort(413)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    kind = data.get("kind")
    value = valid_event(kind, data.get("value"))
    if value is None:
        abort(400)
    elapsed = max(0, min(86400000, int((time.monotonic()-session["study_start_mono"])*1000)))
    with connect() as db:
        row = db.execute("SELECT success FROM study_trials WHERE id=%s", (trial_id(),)).fetchone()
        if not row or row[0]:
            abort(409)
        count = db.execute("SELECT COUNT(*) FROM study_events WHERE trial_id=%s", (trial_id(),)).fetchone()[0]
        if count >= MAX_EVENTS:
            abort(429)
        db.execute("INSERT INTO study_events(trial_id, elapsed_ms, kind, value) VALUES (%s,%s,%s,%s)",
                   (trial_id(), elapsed, kind, value))
    return jsonify(ok=True)


@study.get("/export")
def export():
    require_enabled()
    require_admin()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["trial_id", "condition", "started_at", "completed_at", "duration_ms",
                     "success", "event_elapsed_ms", "event_type", "event_value"])
    with connect() as db:
        with db.cursor() as cur:
            cur.execute("""SELECT t.id, t.condition, t.started_at, t.completed_at,
                t.duration_ms, t.success, e.elapsed_ms, e.kind, e.value
                FROM study_trials t LEFT JOIN study_events e ON e.trial_id=t.id
                ORDER BY t.started_at, e.id""")
            for row in cur:
                writer.writerow(row)
    resp = make_response(out.getvalue())
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=agentsentry-study.csv"
    resp.headers["Cache-Control"] = "no-store"
    return resp
