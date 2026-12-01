"""Tests for the temporary, disabled-by-default enrollment interface."""

import csv
import io
import os
import unittest
from unittest.mock import patch

from app.app import app
from app.online_study import hash_code
from app.study_admin_web import results_query


class FakeDb:
    def __init__(self):
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, query, params):
        self.rows.append((query, params))


class StudyAdminTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.vars = {
            "AGENTSENTRY_STUDY_ADMIN_ENABLED": "1",
            "DATABASE_URL": "postgresql://example.invalid/study",
            "AGENTSENTRY_SECRET_KEY": "test-key-" * 6,
            "AGENTSENTRY_STUDY_ADMIN_TOKEN": "T" * 48,
            "AGENTSENTRY_STUDY_PUBLIC_ORIGIN": "https://agentsentry-study-staging.onrender.com",
        }

    def test_off_by_default(self):
        with patch.dict(os.environ, {"AGENTSENTRY_STUDY_ADMIN_ENABLED": "0"}):
            self.assertEqual(self.client.get("/study-admin/").status_code, 404)

    def test_missing_csrf_rejected(self):
        with patch.dict(os.environ, self.vars):
            self.assertEqual(self.client.post("/study-admin/issue", data={
                "admin_token": "T" * 48, "condition": "human", "count": "1",
            }).status_code, 403)

    def test_wrong_admin_token_rejected(self):
        with patch.dict(os.environ, self.vars):
            self.client.get("/study-admin/")
            with self.client.session_transaction() as sess:
                csrf = sess["admin_issue_csrf"]
            self.assertEqual(self.client.post("/study-admin/issue", data={
                "csrf": csrf, "admin_token": "incorrect",
                "condition": "human", "count": "1",
            }).status_code, 403)

    def test_issuance_writes_only_code_hashes(self):
        fake_db = FakeDb()
        with patch.dict(os.environ, self.vars), patch("app.study_admin_web.connect", return_value=fake_db):
            self.assertEqual(self.client.get("/study-admin/").status_code, 200)
            with self.client.session_transaction() as sess:
                csrf = sess["admin_issue_csrf"]
            response = self.client.post("/study-admin/issue", data={
                "csrf": csrf, "admin_token": "T" * 48,
                "condition": "scripted_bot", "count": "2",
            })
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"New one-time scripted_bot codes", response.data)
            self.assertEqual(len(fake_db.rows), 2)
            for query, params in fake_db.rows:
                self.assertEqual(len(params[0]), 64)
                self.assertEqual(params[1], "scripted_bot")
            self.assertEqual(response.headers["Cache-Control"], "no-store, private")
            self.assertNotIn("T" * 48, response.get_data(as_text=True))

    def test_render_https_origin_accepted_behind_proxy(self):
        fake_db = FakeDb()
        with patch.dict(os.environ, self.vars, clear=False), patch("app.study_admin_web.connect", return_value=fake_db):
            # Render terminates HTTPS upstream, so Flask may see HTTP internally.
            self.assertEqual(self.client.get("/study-admin/", base_url="http://agentsentry-study-staging.onrender.com").status_code, 200)
            with self.client.session_transaction(base_url="http://agentsentry-study-staging.onrender.com") as sess:
                csrf = sess["admin_issue_csrf"]
            response = self.client.post("/study-admin/issue", data={
                "csrf": csrf, "admin_token": "T" * 48,
                "condition": "human", "count": "1",
            }, base_url="http://agentsentry-study-staging.onrender.com",
                headers={"Origin": "https://agentsentry-study-staging.onrender.com"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(fake_db.rows), 1)

    def test_human_pack_balanced_and_private(self):
        fake_db = FakeDb()
        with patch.dict(os.environ, self.vars), patch("app.study_admin_web.connect", return_value=fake_db):
            self.assertIn(b"Download human experiment pack", self.client.get("/study-admin/").data)
            with self.client.session_transaction() as sess:
                csrf = sess["admin_issue_csrf"]
            self.assertEqual(self.client.post("/study-admin/human-pack", data={
                "csrf": csrf, "admin_token": "wrong"}).status_code, 403)
            self.assertEqual(len(fake_db.rows), 0)
            form = {"csrf": csrf, "admin_token": "T" * 48}
            response = self.client.post("/study-admin/human-pack", data=form)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store, private")
            self.assertIn("attachment", response.headers["Content-Disposition"])
            rows = list(csv.DictReader(io.StringIO(response.get_data(as_text=True))))
            self.assertEqual(len(rows), 18)
            self.assertEqual(len({row["one_time_code"] for row in rows}), 18)
            self.assertEqual(len(fake_db.rows), 18)
            orders = set()
            for number in range(1, 7):
                participant = [row for row in rows if row["participant"] == f"H{number:02d}"]
                self.assertEqual([row["task_order"] for row in participant], ["1", "2", "3"])
                order = tuple(row["assigned_task"] for row in participant)
                self.assertEqual(set(order), {"easy", "medium", "hard"})
                orders.add(order)
            self.assertEqual(len(orders), 6)
            for row, (_, params) in zip(rows, fake_db.rows):
                self.assertEqual(params, (hash_code(row["one_time_code"]), "human", row["participant"], int(row["task_order"]), row["assigned_task"], "final", row["batch_id"]))
            self.assertNotIn("T" * 48, response.get_data(as_text=True))
            self.assertEqual(self.client.post("/study-admin/human-pack", data=form).status_code, 403)

    def test_latest_filter_limits_trials_before_joining_events(self):
        with app.test_request_context():
            sql, params, fields, _, _, _ = results_query(
                {"phase": "final", "condition": "human", "latest": "5"}, "csv")
            self.assertEqual(params, ["final", "human", 5])
            self.assertIn("LIMIT %s) SELECT", sql)
            self.assertIn("LEFT JOIN study_events", sql)
            self.assertIn("participant_id", fields)
            self.assertIn("batch_id", fields)

    def test_summary_counts_and_all_history(self):
        with app.test_request_context():
            sql, params, fields, _, _, _ = results_query({"phase": "all"}, "trials")
            self.assertEqual(params, [])
            self.assertNotIn("WHERE study_phase", sql)
            self.assertIn("COUNT(*) FILTER", sql)
            self.assertIn("click_count", fields)

    def test_automation_packs(self):
        for condition in ("scripted_bot", "ai_agent"):
            with self.subTest(condition=condition):
                fake_db = FakeDb()
                with patch.dict(os.environ, self.vars), patch("app.study_admin_web.connect", return_value=fake_db):
                    self.assertIn(b"Download scripted bot pack", self.client.get("/study-admin/").data)
                    with self.client.session_transaction() as sess:
                        csrf = sess["admin_issue_csrf"]
                    form = {"csrf": csrf, "admin_token": "T" * 48, "condition": condition}
                    self.assertEqual(self.client.post("/study-admin/automation-pack", data={**form, "admin_token": "wrong"}).status_code, 403)
                    self.assertEqual(self.client.post("/study-admin/automation-pack", data={**form, "condition": "human"}).status_code, 400)
                    self.assertEqual(len(fake_db.rows), 0)
                    response = self.client.post("/study-admin/automation-pack", data=form)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["Cache-Control"], "no-store, private")
                    rows = list(csv.DictReader(io.StringIO(response.get_data(as_text=True))))
                    self.assertEqual(len(rows), 9)
                    self.assertEqual(len({r["one_time_code"] for r in rows}), 9)
                    self.assertEqual(len({r["batch_id"] for r in rows}), 1)
                    self.assertEqual(len(fake_db.rows), 9)
                    for task in ("easy", "medium", "hard"):
                        self.assertEqual([r["replicate"] for r in rows if r["assigned_task"] == task], ["1", "2", "3"])
                    for row, (_, params) in zip(rows, fake_db.rows):
                        self.assertEqual(row["condition"], condition)
                        self.assertEqual(row["study_phase"], "final")
                        self.assertEqual(params, (hash_code(row["one_time_code"]), condition, row["assigned_task"], "final", row["batch_id"]))
                    self.assertEqual(self.client.post("/study-admin/automation-pack", data=form).status_code, 403)

    def test_repeat_csrf_is_rejected(self):
        fake_db = FakeDb()
        with patch.dict(os.environ, self.vars), patch("app.study_admin_web.connect", return_value=fake_db):
            self.client.get("/study-admin/")
            with self.client.session_transaction() as sess:
                csrf = sess["admin_issue_csrf"]
            form = {"csrf": csrf, "admin_token": "T" * 48, "condition": "human", "count": "1"}
            self.assertEqual(self.client.post("/study-admin/issue", data=form).status_code, 200)
            self.assertEqual(self.client.post("/study-admin/issue", data=form).status_code, 403)

if __name__ == "__main__":
    unittest.main()
