"""AgentSentry search task and opt-in, local-only pilot telemetry."""

import csv
import io
import os
import secrets
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, abort, jsonify, make_response, render_template_string, request, session

app = Flask(__name__)
app.secret_key = os.environ.get("AGENTSENTRY_SECRET_KEY") or secrets.token_hex(32)
app.config["PILOT_ENABLED"] = os.environ.get("AGENTSENTRY_PILOT", "0") == "1"
app.config["PILOT_DB"] = os.environ.get(
    "AGENTSENTRY_DB", str(Path(app.instance_path) / "pilot.sqlite3")
)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

CATALOG = [
    {"id": "a1", "name": "Blue Notebook", "category": "Office", "detail": "A lined notebook with a blue cover."},
    {"id": "a2", "name": "Green Water Bottle", "category": "Travel", "detail": "A reusable bottle with a green finish."},
    {"id": "a3", "name": "Black Backpack", "category": "Travel", "detail": "A backpack with two compartments."},
    {"id": "a4", "name": "Red Pen", "category": "Office", "detail": "A red-ink ballpoint pen."},
]
CONDITIONS = {"human", "scripted_bot", "ai_agent"}
EVENT_TYPES = {"pointer_move", "click", "key_interval", "scroll", "search"}
MAX_EVENTS_PER_TRIAL = 5000

PAGE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AgentSentry | Search task</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 740px; margin: 3rem auto; padding: 0 1rem; line-height: 1.5; }
    input, button, select { font: inherit; padding: .6rem; }
    input[type=search] { max-width: 100%; width: 300px; }
    li { margin: 1rem 0; }
    .hint { color: #555; }
    .pilot { background: #f2f4f7; padding: 1rem; margin: 1rem 0; }
  </style>
</head>
<body>
  <h1>AgentSentry</h1>
  {% if pilot_enabled %}
    <p class="hint">Local pilot mode: only opted-in trials are recorded. No text, IP address, or personal identifiers are intentionally saved.</p>
    <section class="pilot">
      {% if active_trial %}
        <p>Active trial: {{ active_trial }}</p>
        <form method="post" action="/pilot/stop"><button>Stop recording</button></form>
      {% else %}
        <form method="post" action="/pilot/start">
          <label for="condition">Traffic type (set by experiment operator)</label>
          <select id="condition" name="condition" required>
            <option value="human">Human</option>
            <option value="scripted_bot">Scripted bot</option>
            <option value="ai_agent">AI agent</option>
          </select>
          <p><label><input type="checkbox" name="consent" value="yes" required> I am authorized to run this pilot trial and agree to record non-text interaction timing and event types.</label></p>
          <button type="submit">Start trial</button>
        </form>
      {% endif %}
      <p><a href="/pilot/export">Export pilot CSV (local machine only)</a></p>
    </section>
  {% else %}
    <p class="hint">Research prototype: search task. No interaction telemetry is collected in this version.</p>
  {% endif %}
  <h2>Find an item</h2>
  <p>Task: find the <strong>Green Water Bottle</strong> and open its detail page.</p>
  <form method="get" action="/" id="catalog-form">
    <label for="q">Catalog search</label><br>
    <input id="q" type="search" name="q" value="{{ query }}" placeholder="Search items" autocomplete="off">
    <button type="submit">Search</button>
  </form>
  <ul>
    {% for item in items %}
      <li><a href="{{ url_for('item_detail', item_id=item.id) }}">{{ item.name }}</a> <span class="hint">({{ item.category }})</span></li>
    {% else %}
      <li>No matching items.</li>
    {% endfor %}
  </ul>
  {% if pilot_enabled and active_trial %}
  <script>
    (() => {
      const endpoint = "/pilot/event";
      const send = (type, value = null) => {
        const body = JSON.stringify({type, value});
        fetch(endpoint, {method:"POST", headers:{"Content-Type":"application/json"}, body, keepalive:true}).catch(() => {});
      };
      let lastMove = 0;
      document.addEventListener("pointermove", e => {
        const now = performance.now();
        if (now - lastMove >= 250) {
          lastMove = now;
          send("pointer_move", {x: Math.round(e.clientX / 25) * 25, y: Math.round(e.clientY / 25) * 25});
        }
      }, {passive:true});
      document.addEventListener("click", e => {
        const target = e.target.closest("button,a,input,select");
        send("click", target ? target.tagName.toLowerCase() : "other");
      }, {capture:true});
      let lastKey = null;
      document.addEventListener("keydown", e => {
        const now = performance.now();
        if (lastKey !== null) send("key_interval", Math.min(10000, Math.round(now - lastKey)));
        lastKey = now;
      });
      let lastScroll = 0;
      document.addEventListener("scroll", () => {
        const now = performance.now();
        if (now - lastScroll >= 250) {
          lastScroll = now;
          send("scroll", Math.round(window.scrollY / 50) * 50);
        }
      }, {passive:true});
      document.getElementById("catalog-form").addEventListener("submit", () => send("search"));
    })();
  </script>
  {% endif %}
</body>
</html>
"""

DETAIL = """
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>AgentSentry | Item detail</title></head>
<body style="font-family:system-ui,sans-serif;max-width:740px;margin:3rem auto;padding:0 1rem">
  <p><a href="{{ url_for('index') }}">Back to catalog</a></p>
  <h1>{{ item.name }}</h1>
  <p>{{ item.detail }}</p>
  {% if item.id == 'a2' %}<p id="task-success"><strong>Search task completed.</strong></p>{% endif %}
  {% if completed %}<p>Pilot trial recorded as successful.</p>{% endif %}
</body></html>
"""


def pilot_allowed():
    """Never permit recording or exporting on a remotely accessed deployment."""
    return app.config["PILOT_ENABLED"] and request.remote_addr in {"127.0.0.1", "::1"}


def require_pilot():
    if not pilot_allowed():
        abort(404)


def connect_db():
    db_path = Path(app.config["PILOT_DB"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("""CREATE TABLE IF NOT EXISTS trials (
        id TEXT PRIMARY KEY, condition TEXT NOT NULL, started_utc TEXT NOT NULL,
        started_mono REAL NOT NULL, completed_utc TEXT, duration_ms INTEGER,
        success INTEGER NOT NULL DEFAULT 0)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, trial_id TEXT NOT NULL,
        elapsed_ms INTEGER NOT NULL, type TEXT NOT NULL, value TEXT,
        FOREIGN KEY(trial_id) REFERENCES trials(id))""")
    return conn


def active_trial():
    return session.get("trial_id") if pilot_allowed() else None


@app.get("/")
def index():
    query = request.args.get("q", "").strip()
    items = [item for item in CATALOG if query.lower() in item["name"].lower()]
    return render_template_string(
        PAGE, items=items, query=query,
        pilot_enabled=pilot_allowed(), active_trial=active_trial()
    )


@app.get("/items/<item_id>")
def item_detail(item_id):
    item = next((item for item in CATALOG if item["id"] == item_id), None)
    if item is None:
        return "Item not found", 404
    completed = False
    trial_id = active_trial()
    if item_id == "a2" and trial_id:
        with connect_db() as db:
            row = db.execute("SELECT started_mono, success FROM trials WHERE id=?", (trial_id,)).fetchone()
            if row and not row[1]:
                db.execute(
                    "UPDATE trials SET success=1, completed_utc=?, duration_ms=? WHERE id=?",
                    (datetime.now(timezone.utc).isoformat(), max(0, int((time.monotonic()-row[0])*1000)), trial_id)
                )
                completed = True
        session.pop("trial_id", None)
    return render_template_string(DETAIL, item=item, completed=completed)


@app.post("/pilot/start")
def pilot_start():
    require_pilot()
    if request.form.get("consent") != "yes" or request.form.get("condition") not in CONDITIONS:
        abort(400)
    if session.get("trial_id"):
        abort(409, "Stop the existing trial first")
    trial_id = str(uuid.uuid4())
    with connect_db() as db:
        db.execute(
            "INSERT INTO trials (id, condition, started_utc, started_mono) VALUES (?, ?, ?, ?)",
            (trial_id, request.form["condition"], datetime.now(timezone.utc).isoformat(), time.monotonic())
        )
    session["trial_id"] = trial_id
    return make_response("", 303, {"Location": "/"})


@app.post("/pilot/stop")
def pilot_stop():
    require_pilot()
    session.pop("trial_id", None)
    return make_response("", 303, {"Location": "/"})


@app.post("/pilot/event")
def pilot_event():
    require_pilot()
    trial_id = session.get("trial_id")
    if not trial_id:
        abort(409)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("type") not in EVENT_TYPES:
        abort(400)
    value = data.get("value")
    if data["type"] == "pointer_move":
        if not isinstance(value, dict) or set(value) != {"x", "y"} or not all(type(value[k]) is int and 0 <= value[k] <= 10000 for k in ("x", "y")):
            abort(400)
        encoded = f'{value["x"]},{value["y"]}'
    elif data["type"] in {"key_interval", "scroll"}:
        if type(value) is not int or not 0 <= value <= 100000:
            abort(400)
        encoded = str(value)
    elif data["type"] == "click":
        if value not in {"a", "button", "input", "select", "other"}:
            abort(400)
        encoded = value
    else:
        encoded = ""
    with connect_db() as db:
        trial = db.execute("SELECT started_mono, success FROM trials WHERE id=?", (trial_id,)).fetchone()
        if not trial or trial[1]:
            abort(409)
        count = db.execute("SELECT COUNT(*) FROM events WHERE trial_id=?", (trial_id,)).fetchone()[0]
        if count >= MAX_EVENTS_PER_TRIAL:
            abort(429)
        db.execute("INSERT INTO events (trial_id, elapsed_ms, type, value) VALUES (?, ?, ?, ?)",
                   (trial_id, max(0, int((time.monotonic()-trial[0])*1000)), data["type"], encoded))
    return jsonify(ok=True)


@app.get("/pilot/export")
def pilot_export():
    require_pilot()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["trial_id", "condition", "started_utc", "completed_utc",
                     "duration_ms", "success", "event_elapsed_ms", "event_type", "event_value"])
    with connect_db() as db:
        for row in db.execute("""SELECT t.id, t.condition, t.started_utc, t.completed_utc,
            t.duration_ms, t.success, e.elapsed_ms, e.type, e.value
            FROM trials t LEFT JOIN events e ON e.trial_id=t.id ORDER BY t.started_utc, e.id"""):
            writer.writerow(row)
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=agentsentry-pilot.csv"
    response.headers["Cache-Control"] = "no-store"
    return response


# The online study remains disabled unless all required deployment settings are present.
from app.online_study import study
app.register_blueprint(study)
from app.study_admin_web import admin as study_admin_web
app.register_blueprint(study_admin_web)
app.config["SESSION_COOKIE_SECURE"] = bool(os.environ.get("RENDER")) or os.environ.get("AGENTSENTRY_SECURE_COOKIES") == "1"

if __name__ == "__main__":
    app.run(debug=True)
