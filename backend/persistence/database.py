"""Database initialization and shared persistence operations."""

from datetime import UTC
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool

from backend.clients.arxiv import paper_identity
from backend.persistence.schema import papers, users


class Database:
    def __init__(self, url):
        url = make_url(url)
        if url.drivername in {"postgres", "postgresql"}:
            url = url.set(drivername="postgresql+psycopg")
        backend = url.get_backend_name()
        if backend not in {"sqlite", "postgresql"}:
            raise ValueError("DATABASE_URL must select SQLite or PostgreSQL.")
        self.sqlite_path = None
        options = {"pool_pre_ping": True}
        if backend == "sqlite":
            options["connect_args"] = {"timeout": 5}
            if url.database in (None, "", ":memory:"):
                options["poolclass"] = StaticPool
                options["connect_args"]["check_same_thread"] = False
            else:
                self.sqlite_path = Path(url.database)
        else:
            options["connect_args"] = {"connect_timeout": 5}
            options["pool_timeout"] = 5
        self.engine = sa.create_engine(url, **options)
        if backend == "sqlite":
            sa.event.listen(self.engine, "connect", _sqlite_foreign_keys)

    def initialize(self):
        if self.sqlite_path is not None:
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            with self.engine.connect() as connection:
                connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        config = Config()
        config.set_main_option("script_location", str(Path(__file__).with_name("migrations")))
        with self.engine.begin() as connection:
            if connection.dialect.name == "sqlite":
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

    def stored_paper(self, requested_id):
        paper_id, version = paper_identity(requested_id)
        with self.engine.connect() as connection:
            row = connection.execute(
                sa.select(papers.c.document, papers.c.version).where(papers.c.id == paper_id)
            ).one_or_none()
        if row and (version == 0 or row.version == version):
            return row.document
        return None


def _sqlite_foreign_keys(connection, _):
    connection.execute("PRAGMA foreign_keys=ON")


def insert(connection, table):
    if connection.dialect.name == "sqlite":
        return sqlite_insert(table)
    return postgres_insert(table)


def ensure_user(connection, identity, now):
    connection.execute(
        insert(connection, users)
        .values(uid=identity.uid, display_name=identity.display_name, created_at=now)
        .on_conflict_do_nothing(index_elements=[users.c.uid])
    )


def store_paper(connection, paper):
    paper_id, version = paper_identity(paper["id"])
    statement = insert(connection, papers).values(id=paper_id, version=version, document=paper)
    connection.execute(
        statement.on_conflict_do_update(
            index_elements=[papers.c.id],
            set_={"version": version, "document": paper},
            where=papers.c.version <= version,
        )
    )
    return paper_id


def as_utc(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def iso_timestamp(value):
    return as_utc(value).isoformat().replace("+00:00", "Z") if value is not None else None


def page_of(connection, statement, serialize, page, limit):
    rows = (
        connection.execute(statement.limit(limit + 1).offset((page - 1) * limit)).mappings().all()
    )
    return {
        "items": [serialize(row) for row in rows[:limit]],
        "page": page,
        "limit": limit,
        "has_next": len(rows) > limit,
    }
