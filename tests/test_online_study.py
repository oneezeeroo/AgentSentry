"""Guardrail tests for the inactive-by-default online study."""

import os
import unittest
from unittest.mock import patch, MagicMock

from app.app import app
from app.online_study import valid_event, catalog_for, target_for, task_instruction


class OnlineStudyGuards(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_task_targets_exist_and_legacy_is_unchanged(self):
        self.assertEqual(len(catalog_for("legacy")), 4)
        self.assertEqual(target_for("legacy"), "a2")
        for task in ("easy", "medium", "hard"):
            self.assertEqual(sum(item[0] == target_for(task) for item in catalog_for(task)), 1)
            self.assertTrue(task_instruction(task))
        self.assertNotEqual(target_for("medium"), target_for("hard"))

    def test_detail_does_not_grade_and_confirm_records_final_answer(self):
        env = {
            "AGENTSENTRY_STUDY_ENABLED": "1",
            "DATABASE_URL": "postgresql://unused.invalid/db",
            "AGENTSENTRY_SECRET_KEY": "test-secret-" * 4,
            "AGENTSENTRY_STUDY_ADMIN_TOKEN": "a" * 40,
        }
        for item_id, correct in (("c3", True), ("c2", False)):
            with self.subTest(item=item_id), patch.dict(os.environ, env), patch("app.online_study.connect") as connect:
                db = connect.return_value.__enter__.return_value
                db.execute.return_value.rowcount = 1
                with self.client.session_transaction() as sess:
                    sess["study_trial_id"] = "test-id"
                    sess["study_task"] = "hard"
                    sess["study_csrf"] = "test-csrf"
                    sess["study_start_mono"] = 0
                page = self.client.get("/study/items/" + item_id)
                self.assertEqual(page.status_code, 200)
                self.assertIn(b"Confirm selection", page.data)
                self.assertIn(b"pointermove", page.data)
                self.assertNotIn(b"Correct selection.", page.data)
                connect.assert_not_called()
                self.assertEqual(self.client.post("/study/items/" + item_id + "/confirm", data={"csrf": "bad"}).status_code, 403)
                result = self.client.post("/study/items/" + item_id + "/confirm", data={"csrf": "test-csrf"})
                self.assertEqual(result.status_code, 200)
                self.assertIn(b"Correct selection." if correct else b"Incorrect selection.", result.data)
                self.assertEqual(db.execute.call_args.args[1][0], correct)
                self.assertEqual(self.client.post("/study/items/" + item_id + "/confirm", data={"csrf": "test-csrf"}).status_code, 403)

    def test_start_copies_enrollment_metadata_and_checks_task(self):
        env = {"AGENTSENTRY_STUDY_ENABLED": "1", "AGENTSENTRY_EXPANDED_TASKS": "1",
               "DATABASE_URL": "postgresql://unused.invalid/db",
               "AGENTSENTRY_SECRET_KEY": "test-secret", "AGENTSENTRY_STUDY_ADMIN_TOKEN": "a" * 40}
        with patch.dict(os.environ, env), patch("app.online_study.connect") as connect:
            db = connect.return_value.__enter__.return_value
            self.client.get("/study/")
            with self.client.session_transaction() as sess:
                csrf = sess["study_start_csrf"]
            form = {"code": "a" * 24, "consent": "yes", "csrf": csrf, "task": "easy"}
            db.execute.return_value.fetchone.return_value = None
            self.assertEqual(self.client.post("/study/start", data=form).status_code, 403)
            self.assertIn("assigned_task=%s", db.execute.call_args.args[0])
            self.assertEqual(db.execute.call_args.args[1][-1], "easy")
            db.execute.return_value.fetchone.return_value = ("human", "H01", 2, "medium", "final", "batch")
            form["task"] = "medium"
            self.assertEqual(self.client.post("/study/start", data=form).status_code, 303)
            self.assertEqual(db.execute.call_args.args[1][3:], ("medium", "confirm_v2", "H01", 2, "medium", "final", "batch"))

    def test_study_disabled_without_environment(self):
        with patch.dict(os.environ, {"AGENTSENTRY_STUDY_ENABLED": "0"}):
            self.assertEqual(self.client.get("/study/").status_code, 404)
            self.assertEqual(self.client.get("/study/export").status_code, 404)
            self.assertEqual(self.client.post("/study/event", json={"kind": "search", "value": ""}).status_code, 404)

    def test_event_schema_rejects_raw_text(self):
        self.assertIsNone(valid_event("key_interval", "secret typed text"))
        self.assertIsNone(valid_event("click", {"secret": "text"}))
        self.assertIsNone(valid_event(["click"], "a"))
        self.assertIsNone(valid_event("pointer_move", [22, "bad"]))
        self.assertIsNone(valid_event("search", "green water bottle"))

    def test_event_schema_accepts_safe_samples(self):
        self.assertEqual(valid_event("pointer_move", [25, 50]), "25,50")
        self.assertEqual(valid_event("key_interval", 100), "100")
        self.assertEqual(valid_event("search", ""), "")
        self.assertEqual(valid_event("click", "a"), "a")

    def test_start_requires_signed_session_csrf(self):
        with patch.dict(os.environ, {
            "AGENTSENTRY_STUDY_ENABLED": "1",
            "DATABASE_URL": "postgresql://unused.invalid/db",
            "AGENTSENTRY_SECRET_KEY": "test-secret-" * 4,
            "AGENTSENTRY_STUDY_ADMIN_TOKEN": "a" * 40
        }):
            self.assertEqual(self.client.post("/study/start", data={
                "code": "a" * 24, "consent": "yes"
            }).status_code, 403)
            self.client.get("/study/")
            self.assertEqual(self.client.post("/study/start", data={
                "code": "a" * 24, "consent": "yes", "csrf": "wrong"
            }).status_code, 403)

    def test_event_rejects_missing_session_even_if_study_is_enabled(self):
        with patch.dict(os.environ, {
            "AGENTSENTRY_STUDY_ENABLED": "1",
            "DATABASE_URL": "postgresql://unused.invalid/db",
            "AGENTSENTRY_SECRET_KEY": "test-secret-" * 4,
            "AGENTSENTRY_STUDY_ADMIN_TOKEN": "a" * 40
        }):
            self.assertEqual(self.client.post("/study/event", json={
                "kind": "click", "value": "a"
            }).status_code, 403)

    def test_export_without_admin_authorization(self):
        with patch.dict(os.environ, {
            "AGENTSENTRY_STUDY_ENABLED": "1",
            "DATABASE_URL": "postgresql://unused.invalid/db",
            "AGENTSENTRY_SECRET_KEY": "test-secret",
            "AGENTSENTRY_STUDY_ADMIN_TOKEN": "a" * 40
        }):
            self.assertEqual(self.client.get("/study/export").status_code, 403)
            self.assertEqual(self.client.get("/study/export", headers={
                "Authorization": "Bearer wrong"
            }).status_code, 403)


if __name__ == "__main__":
    unittest.main()
