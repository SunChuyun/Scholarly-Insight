"""Verify public totals, idempotence, ownership and comment deletion."""
from backend.tests.test_workspace import BackendFixture


class EngagementTests(BackendFixture):
    def totals(self, user=None):
        result = self.request("GET", "/api/engagement?paper_id=2601.00000v2", user=user)
        self.assertEqual(result.status_code, 200)
        return result.json

    def test_public_counts_and_private_toggle_state(self):
        self.assertEqual(self.totals()["likes"], 0)
        self.assertEqual(self.request("PUT", "/api/likes", json=self.paper, user=None).status_code, 401)
        for _ in range(2):
            self.assertEqual(self.request("PUT", "/api/likes", json=self.paper).status_code, 200)
            self.request("PUT", "/api/favorites", json=self.paper)
        self.request("PUT", "/api/likes", json=self.paper, user="bob")
        public = self.totals()
        self.assertEqual((public["likes"], public["favorites"], public["comments"]), (2, 1, 0))
        self.assertFalse(public["liked"])
        self.assertFalse(public["saved"])
        self.assertTrue(self.totals("alice")["liked"])
        self.assertTrue(self.totals("alice")["saved"])
        self.assertFalse(self.totals("bob")["saved"])
        for _ in range(2):
            self.request("DELETE", "/api/likes?paper_id=2601.00000", user="bob")
        self.assertEqual(self.totals()["likes"], 1)
        self.assertTrue(self.totals("alice")["liked"])
        self.request("DELETE", "/api/favorites?paper_id=2601.00000")
        self.assertEqual(self.totals()["favorites"], 0)
        self.client = self.open_app().test_client()
        self.assertEqual(self.totals()["likes"], 1)

    def test_comment_totals_include_replies_and_exclude_deleted(self):
        parent = self.request("POST", "/api/comments", json=self.paper | {"body": "A thought"}).json
        self.request("POST", "/api/comments", json=self.paper | {"body": "A reply", "parent_id": parent["id"]}, user="bob")
        self.assertEqual(self.totals()["comments"], 2)
        self.request("DELETE", f'/api/comments/{parent["id"]}')
        self.assertEqual(self.totals()["comments"], 1)
