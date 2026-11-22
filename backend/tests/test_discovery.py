"""Exercise filtered queries, cache reuse, and bounded concurrent work."""

import logging
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from time import monotonic, sleep
from unittest.mock import Mock, patch

from backend import create_app
from backend.clients.arxiv import ArxivError
from backend.services.discovery import Discovery
from backend.tests.fixtures import arxiv_response, atom_feed


class SearchExtensionTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True})
        self.addCleanup(self.app.extensions["discovery"].close)
        self.client = self.app.test_client()

    def test_arxiv_filters_are_combined_before_pagination(self):
        with (
            patch("backend.clients.arxiv._last_request_started", None),
            patch(
                "backend.clients.arxiv.requests.get", return_value=arxiv_response(atom_feed())
            ) as upstream,
        ):
            result = self.client.get(
                "/api/search",
                query_string={
                    "category": "cs.AI",
                    "author": "Ana Example",
                    "from_date": "2025-01-01",
                    "to_date": "2026-01-01",
                    "sort": "submitted_desc",
                },
            )
            self.assertEqual(result.status_code, 200)
            query = upstream.call_args.kwargs["params"]
            self.assertEqual(
                query["search_query"],
                ('au:"Ana Example" AND cat:cs.AI AND submittedDate:[202501010000 TO 202601012359]'),
            )
            self.assertEqual(query["sortBy"], "submittedDate")
            paper_id = result.json["items"][0]["id"]
            self.assertEqual(self.client.get(f"/api/papers?id={paper_id}").json["id"], paper_id)
            upstream.assert_called_once()

    def test_invalid_filters_and_out_of_range_pages_do_not_fetch(self):
        invalid = {
            "page": "251",
            "category": "cs.AI OR cs.CL",
            "to_date": "2026-02-30",
            "sort": "random",
        }
        with patch("backend.api.routes.search_papers") as upstream:
            for field, value in invalid.items():
                with self.subTest(field=field):
                    result = self.client.get(
                        "/api/search", query_string={"q": "sample", field: value}
                    )
                    self.assertEqual(result.status_code, 400)
            upstream.assert_not_called()

    def test_detail_reports_missing_papers_and_rejects_invalid_ids(self):
        with (
            patch("backend.clients.arxiv._last_request_started", None),
            patch(
                "backend.clients.arxiv.requests.get",
                return_value=arxiv_response(atom_feed(total=0, count=0)),
            ) as upstream,
        ):
            result = self.client.get("/api/papers", query_string={"id": "hep-th/9901001v2"})
            self.assertEqual(result.status_code, 404)
            self.assertEqual(result.json["error"]["code"], "PAPER_NOT_FOUND")
            self.assertEqual(upstream.call_args.kwargs["params"]["id_list"], "hep-th/9901001v2")
            self.assertEqual(self.client.get("/api/papers?id=https://example.com").status_code, 400)
            upstream.assert_called_once()

    def test_ten_simultaneous_identical_searches_make_one_call(self):
        waiting = Barrier(10)
        fetching = Event()
        release = Event()
        service = self.app.extensions["discovery"]

        def load(query, page):
            fetching.set()
            if not release.wait(3):
                raise RuntimeError("The search was never released.")
            return {"query": query, "page": page, "items": []}

        def request_page():
            with self.app.test_client() as client:
                waiting.wait(timeout=3)
                return client.get("/api/search?q=shared")

        with (
            patch("backend.api.routes.search_papers", side_effect=load) as upstream,
            ThreadPoolExecutor(max_workers=10) as workers,
        ):
            requests = [workers.submit(request_page) for _ in range(10)]
            try:
                self.assertTrue(fetching.wait(2))
                deadline = monotonic() + 2
                while service._waiters != 10 and monotonic() < deadline:
                    sleep(0.005)
                self.assertEqual(service._waiters, 10)
            finally:
                release.set()
            self.assertTrue(all(request.result().status_code == 200 for request in requests))
            self.assertEqual(self.client.get("/api/search?q=shared").status_code, 200)
            upstream.assert_called_once_with("shared", 1)

    def test_full_queue_returns_retry_after_and_health_remains_responsive(self):
        app = create_app({"TESTING": True, "SEARCH_PENDING_LIMIT": 1})
        self.addCleanup(app.extensions["discovery"].close)
        fetching = Event()
        release = Event()

        def load(query, page):
            fetching.set()
            if not release.wait(3):
                raise RuntimeError("The search was never released.")
            return {"query": query, "page": page, "items": []}

        with (
            patch("backend.api.routes.search_papers", side_effect=load) as upstream,
            ThreadPoolExecutor(max_workers=1) as workers,
        ):
            request = workers.submit(lambda: app.test_client().get("/api/search?q=first"))
            try:
                self.assertTrue(fetching.wait(2))
                rejected = app.test_client().get("/api/search?q=busy")
                self.assertEqual(rejected.status_code, 503)
                self.assertEqual(rejected.json["error"]["code"], "SEARCH_BUSY")
                self.assertEqual(rejected.headers["Retry-After"], "3")
                self.assertEqual(app.test_client().get("/api/health").status_code, 200)
            finally:
                release.set()
            self.assertEqual(request.result().status_code, 200)
            upstream.assert_called_once()


class CacheTests(unittest.TestCase):
    def discovery(self, **settings):
        options = {
            "capacity": 2,
            "ttl": 3,
            "timeout": 1,
            "pending_limit": 2,
            "waiter_limit": 2,
            "logger": logging.getLogger(__name__),
        }
        discovery = Discovery(**(options | settings))
        self.addCleanup(discovery.close)
        return discovery

    def test_cache_is_bounded_and_expires(self):
        discovery = self.discovery()
        with patch("backend.services.discovery.monotonic", return_value=10) as clock:
            fetch = Mock(side_effect=[1, 2, 3, 4, 5])
            self.assertEqual(discovery.get(("paper", "a"), fetch), 1)
            self.assertEqual(discovery.get(("paper", "b"), fetch), 2)
            self.assertEqual(discovery.get(("paper", "a"), fetch), 1)
            self.assertEqual(discovery.get(("paper", "c"), fetch), 3)
            self.assertEqual(discovery.get(("paper", "b"), fetch), 4)
            clock.return_value = 14
            self.assertEqual(discovery.get(("paper", "b"), fetch), 5)

    def test_upstream_failure_can_be_retried(self):
        discovery = self.discovery()
        fetch = Mock(side_effect=[ArxivError("Upstream failed.", 502), {"id": "ok"}])
        with self.assertRaises(ArxivError):
            discovery.get(("paper", "a"), fetch)
        self.assertEqual(discovery.get(("paper", "a"), fetch), {"id": "ok"})

    def test_caller_deadline_covers_the_queue_and_expired_work_is_skipped(self):
        discovery = self.discovery(timeout=0.05)
        running = Event()
        release = Event()

        def slow():
            running.set()
            release.wait(3)

        queued = Mock()
        with ThreadPoolExecutor(max_workers=1) as pool:
            request = pool.submit(discovery.get, ("paper", "slow"), slow)
            try:
                self.assertTrue(running.wait(2))
                with self.assertRaises(ArxivError) as failure:
                    discovery.get(("paper", "queued"), queued)
                self.assertEqual(failure.exception.status_code, 504)
                with self.assertRaises(ArxivError):
                    request.result()
            finally:
                release.set()
        discovery.close()
        queued.assert_not_called()
