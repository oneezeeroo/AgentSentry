"""Small task website for the AgentSentry research prototype."""

from flask import Flask, render_template_string, request

app = Flask(__name__)

CATALOG = [
    {"id": "a1", "name": "Blue Notebook", "category": "Office", "detail": "A lined notebook with a blue cover."},
    {"id": "a2", "name": "Green Water Bottle", "category": "Travel", "detail": "A reusable bottle with a green finish."},
    {"id": "a3", "name": "Black Backpack", "category": "Travel", "detail": "A backpack with two compartments."},
    {"id": "a4", "name": "Red Pen", "category": "Office", "detail": "A red-ink ballpoint pen."},
]

PAGE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AgentSentry | Search task</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 740px; margin: 3rem auto; padding: 0 1rem; line-height: 1.5; }
    input, button { font: inherit; padding: .6rem; }
    input { max-width: 100%; width: 300px; }
    li { margin: 1rem 0; }
    .hint { color: #555; }
  </style>
</head>
<body>
  <h1>AgentSentry</h1>
  <p class="hint">Research prototype: search task. No interaction telemetry is collected in this version.</p>
  <h2>Find an item</h2>
  <p>Task: find the <strong>Green Water Bottle</strong> and open its detail page.</p>
  <form method="get" action="/">
    <label for="q">Catalog search</label><br>
    <input id="q" name="q" value="{{ query }}" placeholder="Search items" autocomplete="off">
    <button type="submit">Search</button>
  </form>
  <ul>
    {% for item in items %}
      <li><a href="{{ url_for('item_detail', item_id=item.id) }}">{{ item.name }}</a> <span class="hint">({{ item.category }})</span></li>
    {% else %}
      <li>No matching items.</li>
    {% endfor %}
  </ul>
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
</body></html>
"""


@app.get("/")
def index():
    query = request.args.get("q", "").strip()
    items = [item for item in CATALOG if query.lower() in item["name"].lower()]
    return render_template_string(PAGE, items=items, query=query)


@app.get("/items/<item_id>")
def item_detail(item_id):
    item = next((item for item in CATALOG if item["id"] == item_id), None)
    if item is None:
        return "Item not found", 404
    return render_template_string(DETAIL, item=item)


if __name__ == "__main__":
    app.run(debug=True)
