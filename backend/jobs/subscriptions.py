"""Check subscribed topics and write notifications with durable checkpoints."""

from datetime import UTC, datetime, timedelta
from threading import Lock

import sqlalchemy as sa

from backend.clients.arxiv import SCAN_PAGE_SIZE, ArxivError, paper_identity
from backend.persistence.database import as_utc, insert, store_paper
from backend.persistence.schema import notifications, seen_papers, subscriptions, topics

LOOKBACK = timedelta(days=3)
DAILY = timedelta(days=1)
RETRY_DELAY = timedelta(minutes=5)
MINUTE = timedelta(minutes=1)
MAX_WINDOW_RESULTS = 3000
MAX_TOPICS_PER_RUN = 8


class SubscriptionChecks:
    def __init__(self, database, discovery, logger):
        self.database = database
        self.discovery = discovery
        self.logger = logger
        self._lock = Lock()

    def loop(self, stop, poll_seconds):
        while not stop.is_set():
            try:
                self.run_due(stop=stop)
            except sa.exc.SQLAlchemyError as exc:
                self.logger.error("Could not run subscription checks: %s", type(exc).__name__)
            stop.wait(poll_seconds)

    def run_due(self, now=None, *, stop=None):
        """Run one sweep, with at most one check in progress in this process."""
        if not self._lock.acquire(blocking=False):
            return
        try:
            now = now or datetime.now(UTC)
            with self.database.engine.connect() as connection:
                due = connection.execute(
                    sa.select(topics)
                    .where(topics.c.next_check_at <= now, self._has_subscribers())
                    .order_by(topics.c.next_check_at, topics.c.id)
                    .limit(MAX_TOPICS_PER_RUN)
                ).all()
            for topic in due:
                if stop is not None and stop.is_set():
                    return
                self._run_topic(topic, now, stop)
        finally:
            self._lock.release()

    @staticmethod
    def _has_subscribers():
        return sa.exists().where(
            subscriptions.c.topic_id == topics.c.id, subscriptions.c.enabled.is_(True)
        )

    def _run_topic(self, topic, now, stop):
        current_minute = now.replace(second=0, microsecond=0)
        checkpoint = as_utc(topic.checkpoint_at) if topic.checkpoint_at is not None else None
        end = min(current_minute, checkpoint + DAILY) if checkpoint else current_minute
        start = (checkpoint or end) - LOOKBACK
        topic_row = topics.update().where(
            topics.c.id == topic.id, topics.c.next_check_at == topic.next_check_at
        )
        try:
            candidates = {}
            for paper in self._scan(topic, start, end, stop):
                paper_id, version = paper_identity(paper["id"])
                submitted_at = as_utc(datetime.fromisoformat(paper["submitted_at"]))
                if paper_id not in candidates or version > candidates[paper_id][2]:
                    candidates[paper_id] = (paper, submitted_at, version)
            next_run = now + (MINUTE if end < current_minute else DAILY)
            with self.database.engine.begin() as connection:
                # Reserve the topic row before applying the scan and advancing its checkpoint.
                if connection.execute(
                    topic_row.values(checkpoint_at=end, next_check_at=next_run)
                ).rowcount:
                    self._record(connection, topic.id, candidates, checkpoint, now, end)
        except (ArxivError, ValueError, sa.exc.SQLAlchemyError) as exc:
            retry_seconds = getattr(exc, "retry_after", None) or 0
            retry_at = now + max(RETRY_DELAY, timedelta(seconds=retry_seconds))
            with self.database.engine.begin() as connection:
                connection.execute(topic_row.values(next_check_at=retry_at))
            self.logger.warning(
                "Subscription topic %s will retry after %s (%s).",
                topic.id,
                retry_at.isoformat(),
                type(exc).__name__,
            )
        except InterruptedError:
            return

    def _scan(self, topic, start, end, stop):
        if stop is not None and stop.is_set():
            raise InterruptedError
        total, papers, snapshot = self.discovery.subscription_page(
            topic.query, topic.category, start, end, 1
        )
        if total > MAX_WINDOW_RESULTS:
            minutes = (end - start) // MINUTE
            if minutes == 0:
                raise ArxivError("The subscription query returned too many papers in one minute.")
            middle = start + MINUTE * (minutes // 2)
            yield from self._scan(topic, start, middle, stop)
            yield from self._scan(topic, middle + MINUTE, end, stop)
            return
        seen_ids = {paper["id"] for paper in papers}
        if len(papers) != min(total, SCAN_PAGE_SIZE) or len(seen_ids) != len(papers):
            raise ArxivError("The subscription feed returned an incomplete page.")
        yield from papers
        for offset in range(SCAN_PAGE_SIZE, total, SCAN_PAGE_SIZE):
            if stop is not None and stop.is_set():
                raise InterruptedError
            count, papers, version = self.discovery.subscription_page(
                topic.query, topic.category, start, end, offset // SCAN_PAGE_SIZE + 1
            )
            page_ids = {paper["id"] for paper in papers}
            if (
                count != total
                or version != snapshot
                or len(papers) != min(total - offset, SCAN_PAGE_SIZE)
                or len(page_ids) != len(papers)
                or seen_ids.intersection(page_ids)
            ):
                raise ArxivError("The subscription feed changed during pagination.")
            seen_ids.update(page_ids)
            yield from papers

    @staticmethod
    def _record(connection, topic_id, candidates, checkpoint, now, end):
        subscribers = connection.execute(
            sa.select(subscriptions.c.uid, subscriptions.c.enabled_at).where(
                subscriptions.c.topic_id == topic_id,
                subscriptions.c.enabled.is_(True),
                subscriptions.c.enabled_at <= now,
            )
        ).all()
        previously_seen = set(
            connection.execute(
                sa.select(seen_papers.c.paper_id).where(seen_papers.c.topic_id == topic_id)
            ).scalars()
        )
        for paper_id in sorted(candidates.keys() - previously_seen):
            paper, submitted_at, _ = candidates[paper_id]
            connection.execute(
                seen_papers.insert().values(
                    topic_id=topic_id, paper_id=paper_id, submitted_at=submitted_at
                )
            )
            if checkpoint is None:
                continue
            recipients = [
                sub.uid
                for sub in subscribers
                if as_utc(sub.enabled_at) <= checkpoint or submitted_at >= as_utc(sub.enabled_at)
            ]
            if recipients:
                store_paper(connection, paper)
                statement = insert(connection, notifications).on_conflict_do_nothing(
                    index_elements=[notifications.c.uid, notifications.c.paper_id]
                )
                connection.execute(
                    statement,
                    [{"uid": uid, "paper_id": paper_id, "created_at": now} for uid in recipients],
                )
        connection.execute(
            seen_papers.delete().where(
                seen_papers.c.topic_id == topic_id, seen_papers.c.submitted_at < end - LOOKBACK
            )
        )
