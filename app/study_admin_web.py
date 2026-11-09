"""Temporary, explicitly enabled, operator-only study enrollment page.

Keeps enrollment codes and admin credentials out of build logs and GitHub.
Disable AGENTSENTRY_STUDY_ADMIN_ENABLED after issuing codes.
"""

import hmac
import os
import secrets

from flask import Blueprint, abort, make_response, render_template_string, request, session

from urllib.parse import urlparse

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
    origin = request.headers.get("Origin", "")
    allowed = os.environ.get("AGENTSENTRY_STUDY_PUBLIC_ORIGIN", "").rstrip("/")
    if not allowed:
        allowed = f"{request.scheme}://{request.host}" if not request.host.endswith(".onrender.com") else ""
    if not origin or not allowed or not hmac.compare_digest(origin, allowed):
        abort(403, description="Study admin diagnostic: ORIGIN_CHECK")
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
