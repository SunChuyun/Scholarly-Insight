"""Cache paper lookups and bound the work waiting on arXiv."""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import monotonic

from backend.clients.arxiv import ArxivError, recent_papers


class Discovery:
    def __init__(self, *, capacity, ttl, timeout, pending_limit, waiter_limit, logger):
        self.capacity = capacity
        self.ttl = ttl
        self.timeout = timeout
        self.pending_limit = pending_limit
        self.waiter_limit = waiter_limit
        self.logger = logger
        self._cache = OrderedDict()
        self._pending = {}
        self._waiters = 0
        self._lock = Lock()
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="arxiv")

    def get(self, key, fetch, *, background=False):
        """Share successful results and any request already in progress for this key."""
        with self._lock:
            now = monotonic()
            entry = self._cache.get(key)
            if entry is not None:
                expires_at, result = entry
                if expires_at > now:
                    self._cache.move_to_end(key)
                    return result
                del self._cache[key]

            if not background and self._waiters >= self.waiter_limit:
                raise self._busy()
            future = self._pending.get(key)
            if future is None:
                # Give the scheduler one slot without letting it jump ahead of queued lookups.
                pending_limit = self.pending_limit + int(background)
                if len(self._pending) >= pending_limit:
                    raise self._busy()
                future = self._worker.submit(self._load, key, fetch, now + self.timeout)
                self._pending[key] = future
            if not background:
                self._waiters += 1

        try:
            return future.result(timeout=self.timeout)
        except TimeoutError as exc:
            raise self._timed_out() from exc
        finally:
            if not background:
                with self._lock:
                    self._waiters -= 1

    def _load(self, key, fetch, deadline):
        try:
            started = monotonic()
            if started >= deadline:
                raise self._timed_out()
            try:
                result = fetch()
            except ArxivError as exc:
                self.logger.info("arXiv %s lookup failed with status %s", key[0], exc.status_code)
                raise
            self.logger.info("arXiv %s lookup finished in %.2fs", key[0], monotonic() - started)
            with self._lock:
                if key[0] == "search":
                    for paper in result["items"]:
                        self._store(("paper", paper["id"]), paper)
                if key[0] != "subscription":
                    self._store(key, result)
            return result
        finally:
            with self._lock:
                del self._pending[key]

    def _store(self, key, result):
        self._cache[key] = (monotonic() + self.ttl, result)
        self._cache.move_to_end(key)
        if len(self._cache) > self.capacity:
            self._cache.popitem(last=False)

    def subscription_page(self, query, category, start, end, page):
        return self.get(
            ("subscription", query, category, start, end, page),
            lambda: recent_papers(query, category, start, end, page),
            background=True,
        )

    def close(self):
        self._worker.shutdown()

    @staticmethod
    def _busy():
        return ArxivError(
            "Paper lookup is busy. Please try again shortly.",
            503,
            code="SEARCH_BUSY",
            retry_after=3,
        )

    @staticmethod
    def _timed_out():
        return ArxivError("Paper lookup exceeded its time limit.", 504, code="SEARCH_TIMEOUT")
