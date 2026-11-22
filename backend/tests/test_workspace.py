"""Exercise private data, discussions, and scheduled alerts using an isolated database."""

import unittest
from datetime import UTC, datetime, timedelta
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import sqlalchemy as sa

from backend import create_app
from backend.api.errors import APIError
from backend.auth import Identity
from backend.clients.arxiv import ArxivError
from backend.persistence.schema import seen_papers, topics

PAPER = {
    "id": "2601.00000v1",
    "title": "A test paper",
    "authors": ["Ana Example"],
    "abstract": "A test abstract.",
    "submitted_at": "2026-01-01T12:00:00Z",
    "updated_at": "2026-01-02T12:00:00Z",
    "categories": ["cs.AI", "cs.CL"],
    "abstract_url": "https://arxiv.org/abs/2601.00000v1",
    "pdf_url": "https://arxiv.org/pdf/2601.00000v1",
}


class BackendFixture(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.url = f"sqlite:///{Path(temporary.name) / 'test.sqlite3'}"
        self.app = self.open_app()
        self.client = self.app.test_client()
        self.paper = {"paper_id": PAPER["id"]}
        patcher = patch(
            "backend.api.papers.get_paper", side_effect=lambda paper_id: {**PAPER, "id": paper_id}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def open_app(self):
        app = create_app(TEST_CONFIG | {"DATABASE_URL": self.url})
        database = app.extensions["database"]
        self.addCleanup(database.engine.dispose)
        self.addCleanup(app.extensions["discovery"].close)
        database.initialize()
        return app

    def request(self, method, path, *, user="alice", **kwargs):
        headers = {"Authorization": f"Bearer {user}"} if user else {}
        return self.client.open(path, method=method, headers=headers, **kwargs)


def verify(token):
    if token not in ("alice", "bob", "carol"):
        raise APIError("UNAUTHENTICATED", "Invalid token.", 401)
    return Identity(token, token.title(), f"{token}@example.test")


TEST_CONFIG = {"TESTING": True, "IDENTITY_VERIFIER": verify}


class WorkspaceTests(BackendFixture):
    def test_profile_and_cross_origin_token_use(self):
        missing = self.request("GET", "/api/me", user=None)
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(missing.headers["WWW-Authenticate"], "Bearer")
        self.assertEqual(self.request("GET", "/api/me", user="invalid").status_code, 401)
        profile = self.request("GET", "/api/me")
        self.assertEqual(profile.json["uid"], "alice")
        self.assertEqual(profile.headers["Cache-Control"], "no-store")
        changed = self.request("PATCH", "/api/me", json={"display_name": "  Alice   Author "})
        self.assertEqual(changed.json["display_name"], "Alice Author")
        bad = self.request("PATCH", "/api/me", json={"uid": "bob", "display_name": "Other"})
        self.assertEqual(bad.status_code, 400)
        bad_encoding = self.request("PATCH", "/api/me", json={"display_name": "\ud800"})
        self.assertEqual(bad_encoding.json["error"]["code"], "INVALID_DISPLAY_NAME")
        preflight = self.client.options(
            "/api/favorites",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        self.assertIn("authorization", preflight.headers["Access-Control-Allow-Headers"].lower())
        rejected = self.client.options(
            "/api/favorites",
            headers={
                "Origin": "https://unlisted.example",
                "Access-Control-Request-Method": "PUT",
            },
        )
        self.assertNotIn("Access-Control-Allow-Origin", rejected.headers)

    def test_emulator_cannot_be_enabled_for_public_or_production_hosts(self):
        with patch.dict(environ, {"FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099"}):
            with self.assertRaisesRegex(ValueError, "loopback development"):
                create_app({"SCHOLARLY_ENV": "production", "FIREBASE_PROJECT_ID": "real-example"})
            with self.assertRaisesRegex(ValueError, "loopback development"):
                create_app({"SCHOLARLY_ENV": "development", "HOST": "0.0.0.0"})

    def test_saved_paper_versions_and_repeat_writes_survive_restart(self):
        first = self.request("PUT", "/api/favorites", json=self.paper)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json["paper_id"], "2601.00000")
        second = self.request("PUT", "/api/favorites", json={"paper_id": "2601.00000v2"})
        self.assertEqual(first.json, second.json)
        self.assertEqual(
            self.request("GET", "/api/favorites?limit=1").json["items"][0]["paper"]["id"],
            "2601.00000v2",
        )
        self.request("PUT", "/api/favorites", json=self.paper)
        self.client = self.open_app().test_client()
        alice = self.request("GET", "/api/favorites")
        self.assertEqual([item["paper"]["id"] for item in alice.json["items"]], ["2601.00000v2"])
        self.assertEqual(self.request("GET", "/api/favorites", user="bob").json["items"], [])
        self.assertEqual(
            self.request(
                "DELETE", "/api/favorites", user="bob", query_string=self.paper
            ).status_code,
            204,
        )
        self.assertTrue(
            self.request("GET", "/api/favorites/status", query_string=self.paper).json["saved"]
        )
        self.assertEqual(
            self.request("DELETE", "/api/favorites", query_string=self.paper).status_code, 204
        )
        self.assertFalse(
            self.request("GET", "/api/favorites/status", query_string=self.paper).json["saved"]
        )

    def test_history_upserts_and_delete_operations_are_private(self):
        first = self.request("POST", "/api/history", json=self.paper).json
        second = self.request("POST", "/api/history", json=self.paper).json
        self.assertGreaterEqual(second["viewed_at"], first["viewed_at"])
        self.assertEqual(len(self.request("GET", "/api/history").json["items"]), 1)
        self.assertEqual(
            self.request("DELETE", "/api/history", query_string=self.paper).status_code, 204
        )
        self.assertEqual(self.request("GET", "/api/history").json["items"], [])
        self.request("POST", "/api/history", json=self.paper)
        self.request("POST", "/api/history", user="bob", json=self.paper)
        self.assertEqual(self.request("DELETE", "/api/history/all").status_code, 204)
        self.assertEqual(self.request("GET", "/api/history").json["items"], [])
        self.assertEqual(len(self.request("GET", "/api/history", user="bob").json["items"]), 1)

    def test_parallel_favorite_writes_leave_one_relation(self):
        from concurrent.futures import ThreadPoolExecutor

        def save(_):
            with self.app.test_client() as client:
                return client.put(
                    "/api/favorites", json=self.paper, headers={"Authorization": "Bearer alice"}
                )

        with ThreadPoolExecutor(max_workers=5) as workers:
            responses = list(workers.map(save, range(10)))
        self.assertTrue(all(response.status_code == 200 for response in responses))
        self.assertEqual(len({response.json["saved_at"] for response in responses}), 1)
        self.assertEqual(len(self.request("GET", "/api/favorites").json["items"]), 1)

    def test_discussion_ownership_reply_depth_and_deleted_parent(self):
        root = self.request("POST", "/api/comments", json=self.paper | {"body": "A root comment."})
        self.assertEqual(root.status_code, 201)
        comment_id = root.json["id"]
        reply = self.request(
            "POST",
            "/api/comments",
            user="bob",
            json=self.paper
            | {
                "body": "A response.",
                "parent_id": comment_id,
            },
        )
        deep = self.request(
            "POST",
            "/api/comments",
            json=self.paper
            | {
                "body": "A nested response.",
                "parent_id": reply.json["id"],
            },
        )
        self.assertEqual(deep.status_code, 400)
        unrelated = self.request(
            "POST",
            "/api/comments",
            json={
                "paper_id": "2601.12345v1",
                "body": "Another paper.",
                "parent_id": comment_id,
            },
        )
        self.assertEqual(unrelated.status_code, 404)
        public = self.request("GET", "/api/comments", user=None, query_string=self.paper).json[
            "items"
        ][0]
        self.assertEqual(public["author"], {"display_name": "Alice"})
        self.assertFalse(public["can_edit"])
        self.assertEqual(public["reply_count"], 1)
        route = f"/api/comments/{comment_id}"
        self.assertEqual(
            self.request("PATCH", route, user="bob", json={"body": "Wrong user"}).status_code, 403
        )
        self.assertEqual(
            self.request("PATCH", route, json={"body": "Edited text"}).json["body"], "Edited text"
        )
        self.assertEqual(self.request("DELETE", route).status_code, 204)
        self.assertEqual(self.request("DELETE", route).status_code, 204)
        self.assertEqual(self.request("PATCH", route, json={"body": "Restore"}).status_code, 409)
        deleted = self.request("GET", "/api/comments", query_string=self.paper).json["items"][0]
        self.assertTrue(deleted["deleted"])
        self.assertIsNone(deleted["body"])
        children = self.request(
            "GET",
            "/api/comments",
            query_string=self.paper
            | {
                "parent_id": comment_id,
            },
        ).json["items"]
        self.assertEqual([child["id"] for child in children], [reply.json["id"]])
        self.assertEqual(
            self.request(
                "POST",
                "/api/comments",
                json=self.paper
                | {
                    "body": "Late reply.",
                    "parent_id": comment_id,
                },
            ).status_code,
            409,
        )

    def test_health_is_independent_of_uninitialized_database(self):
        app = create_app(TEST_CONFIG | {"DATABASE_URL": "sqlite://"})
        self.addCleanup(app.extensions["database"].engine.dispose)
        client = app.test_client()
        self.assertEqual(client.get("/api/ready").json["error"]["code"], "DATABASE_UNAVAILABLE")
        self.assertEqual(client.get("/api/health").json, {"status": "ok"})


class SubscriptionTests(BackendFixture):
    def subscribe(self, user, **body):
        response = self.request("POST", "/api/subscriptions", user=user, json=body)
        self.assertEqual(response.status_code, 200)
        return response.json["id"]

    def checkpoint(self, topic_id):
        with self.app.extensions["database"].engine.connect() as connection:
            return connection.execute(
                sa.select(topics.c.checkpoint_at).where(topics.c.id == topic_id)
            ).scalar_one()

    def test_initial_baseline_shared_fetch_and_deduplicated_inbox(self):
        topic = self.subscribe("alice", category="cs.AI")
        self.assertEqual(self.subscribe("bob", category="cs.AI"), topic)
        self.subscribe("alice", category="cs.CL")
        paused = self.subscribe("carol", category="cs.AI")
        self.assertEqual(
            self.request(
                "PATCH", f"/api/subscriptions/{paused}", user="carol", json={"enabled": False}
            ).status_code,
            200,
        )
        run = self.app.extensions["subscription_checks"].run_due
        now = datetime.now(UTC) + timedelta(minutes=2)
        previous = {**PAPER, "submitted_at": (now - timedelta(hours=5)).isoformat()}
        # This paper was submitted before the baseline but only appears on the next day.
        delayed = {**previous, "id": "2601.00001v1"}
        with patch.object(self.app.extensions["discovery"], "subscription_page") as fetch:
            fetch.return_value = 1, [previous], "first"
            run(now)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(self.request("GET", "/api/notifications").json["items"], [])
            fetch.return_value = 2, [previous, delayed], "second"
            run(now + timedelta(days=1, minutes=1))
            self.assertEqual(fetch.call_count, 4)
            run(now + timedelta(days=2, minutes=2))
        alice = self.request("GET", "/api/notifications?unread=true").json
        self.assertEqual(alice["unread_count"], 1)
        self.assertEqual([item["paper_id"] for item in alice["items"]], ["2601.00001"])
        self.assertEqual(
            self.request("GET", "/api/notifications", user="bob").json["unread_count"], 1
        )
        self.assertEqual(
            self.request("GET", "/api/notifications", user="carol").json["unread_count"], 0
        )
        notification = f"/api/notifications/{alice['items'][0]['id']}"
        self.assertEqual(
            self.request("PATCH", notification, json={"read": True}, user="bob").status_code, 404
        )
        self.assertIsNotNone(
            self.request("PATCH", notification, json={"read": True}).json["read_at"]
        )
        self.assertEqual(self.request("GET", "/api/notifications?unread=true").json["items"], [])
        self.assertIsNone(self.request("PATCH", notification, json={"read": False}).json["read_at"])
        self.assertEqual(
            self.request("PATCH", "/api/notifications", json={"read": True}).json["updated"], 1
        )
        self.assertEqual(self.request("DELETE", f"/api/subscriptions/{topic}").status_code, 204)
        self.assertEqual(len(self.request("GET", "/api/subscriptions").json["items"]), 1)

    def test_failed_later_page_preserves_checkpoint_and_pending_notices(self):
        topic = self.subscribe("alice", query="graph learning")
        now = datetime.now(UTC) + timedelta(minutes=2)
        run = self.app.extensions["subscription_checks"].run_due
        discovery = self.app.extensions["discovery"]
        first = {**PAPER, "submitted_at": (now - timedelta(hours=4)).isoformat()}
        with patch.object(discovery, "subscription_page", return_value=(1, [first], "first")):
            run(now)
        baseline = self.checkpoint(topic)
        papers = [{**first, "id": f"2601.{number:05}v1"} for number in range(101)]
        failing_time = now + timedelta(days=1, minutes=1)
        with patch.object(
            discovery,
            "subscription_page",
            side_effect=[
                (101, papers[:100], "second"),
                ArxivError("Upstream failed.", 502),
            ],
        ):
            run(failing_time)
        self.assertEqual(self.checkpoint(topic), baseline)
        self.assertEqual(self.request("GET", "/api/notifications").json["unread_count"], 0)
        with self.app.extensions["database"].engine.connect() as connection:
            self.assertEqual(
                connection.execute(
                    sa.select(sa.func.count()).select_from(seen_papers)
                ).scalar_one(),
                1,
            )
        with patch.object(
            discovery,
            "subscription_page",
            side_effect=[
                (101, papers[:100], "third"),
                (101, papers[100:], "third"),
            ],
        ):
            run(failing_time + timedelta(minutes=6))
        self.assertGreater(self.checkpoint(topic), baseline)
        self.assertEqual(self.request("GET", "/api/notifications").json["unread_count"], 100)
