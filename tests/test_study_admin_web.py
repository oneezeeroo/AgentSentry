"""Tests for the temporary, disabled-by-default enrollment interface."""

import os
import unittest
from unittest.mock import patch

from app.app import app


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
