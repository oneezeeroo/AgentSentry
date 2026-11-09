"""Tests for existing search behavior and opt-in pilot recording."""

import csv
import io
import tempfile
import unittest
from pathlib import Path

from app.app import app


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_home_loads(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Green Water Bottle", response.data)

    def test_search_filters_items(self):
        response = self.client.get("/?q=green")
        self.assertIn(b"Green Water Bottle", response.data)
        self.assertNotIn(b"Blue Notebook", response.data)

    def test_target_item_completion(self):
        response = self.client.get("/items/a2")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Search task completed", response.data)

    def test_unknown_item(self):
        self.assertEqual(self.client.get("/items/unknown").status_code, 404)


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_enabled = app.config["PILOT_ENABLED"]
        self.old_db = app.config["PILOT_DB"]
        app.config["PILOT_ENABLED"] = True
        app.config["PILOT_DB"] = str(Path(self.temp.name) / "trials.sqlite3")
        self.client = app.test_client()

    def tearDown(self):
        app.config["PILOT_ENABLED"] = self.old_enabled
        app.config["PILOT_DB"] = self.old_db
        self.temp.cleanup()

    def start(self, condition="human"):
        return self.client.post("/pilot/start", data={"condition": condition, "consent": "yes"})

    def test_requires_consent(self):
        response = self.client.post("/pilot/start", data={"condition": "human"})
        self.assertEqual(response.status_code, 400)

    def test_refuses_unrecognized_condition(self):
        response = self.start("unknown")
        self.assertEqual(response.status_code, 400)

    def test_refuses_telemetry_without_trial(self):
        response = self.client.post("/pilot/event", json={"type": "click", "value": "a"})
        self.assertEqual(response.status_code, 409)

    def test_records_success_and_export(self):
        self.assertEqual(self.start().status_code, 303)
        self.assertEqual(self.client.post("/pilot/event", json={"type": "click", "value": "a"}).status_code, 200)
        self.assertEqual(self.client.get("/items/a2").status_code, 200)
        rows = list(csv.DictReader(io.StringIO(self.client.get("/pilot/export").get_data(as_text=True))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["condition"], "human")
        self.assertEqual(rows[0]["success"], "1")
        self.assertEqual(rows[0]["event_type"], "click")
        self.assertGreaterEqual(int(rows[0]["duration_ms"]), 0)

    def test_only_target_completes(self):
        self.start()
        self.client.get("/items/a1")
        rows = list(csv.DictReader(io.StringIO(self.client.get("/pilot/export").get_data(as_text=True))))
        self.assertEqual(rows[0]["success"], "0")
        self.assertEqual(rows[0]["duration_ms"], "")

    def test_rejects_raw_typing_text(self):
        self.start()
        self.assertEqual(self.client.post("/pilot/event", json={"type": "key_interval", "value": "password"}).status_code, 400)

    def test_pilot_off(self):
        app.config["PILOT_ENABLED"] = False
        self.assertEqual(self.client.get("/pilot/export").status_code, 404)
        self.assertEqual(self.client.post("/pilot/start", data={"condition": "human", "consent": "yes"}).status_code, 404)
        self.assertIn(b"No interaction telemetry", self.client.get("/").data)

    def test_remote_access_denied(self):
        self.assertEqual(self.client.get("/pilot/export", environ_overrides={"REMOTE_ADDR": "192.0.2.8"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
