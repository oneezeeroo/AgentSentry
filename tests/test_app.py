"""Smoke tests for the first AgentSentry search task."""

import unittest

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


if __name__ == "__main__":
    unittest.main()
