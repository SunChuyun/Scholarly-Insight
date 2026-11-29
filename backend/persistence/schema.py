"""Application tables for SQLite and PostgreSQL."""

import sqlalchemy as sa

metadata = sa.MetaData(
    naming_convention={
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)
timestamp = sa.DateTime(timezone=True)

users = sa.Table(
    "users",
    metadata,
    sa.Column("uid", sa.String(128), primary_key=True),
    sa.Column("display_name", sa.String(80), nullable=False),
    sa.Column("created_at", timestamp, nullable=False),
)

papers = sa.Table(
    "papers",
    metadata,
    sa.Column("id", sa.String(48), primary_key=True),
    sa.Column("version", sa.Integer, nullable=False),
    sa.Column("document", sa.JSON, nullable=False),
)

favorites = sa.Table(
    "favorites",
    metadata,
    sa.Column("uid", sa.ForeignKey("users.uid", ondelete="CASCADE"), primary_key=True),
    sa.Column("paper_id", sa.ForeignKey("papers.id"), primary_key=True),
    sa.Column("saved_at", timestamp, nullable=False),
)
sa.Index("ix_favorites_user_time", favorites.c.uid, favorites.c.saved_at)

history = sa.Table(
    "reading_history",
    metadata,
    sa.Column("uid", sa.ForeignKey("users.uid", ondelete="CASCADE"), primary_key=True),
    sa.Column("paper_id", sa.ForeignKey("papers.id"), primary_key=True),
    sa.Column("viewed_at", timestamp, nullable=False),
)
sa.Index("ix_reading_history_user_time", history.c.uid, history.c.viewed_at)

topics = sa.Table(
    "topics",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("query", sa.String(160), nullable=False),
    sa.Column("category", sa.String(27), nullable=False),
    sa.Column("next_check_at", timestamp, nullable=False, index=True),
    sa.Column("checkpoint_at", timestamp),
    sa.UniqueConstraint("query", "category"),
)

subscriptions = sa.Table(
    "subscriptions",
    metadata,
    sa.Column("uid", sa.ForeignKey("users.uid", ondelete="CASCADE"), primary_key=True),
    sa.Column("topic_id", sa.ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("enabled", sa.Boolean, nullable=False),
    sa.Column("enabled_at", timestamp, nullable=False),
)
sa.Index("ix_subscriptions_topic_enabled", subscriptions.c.topic_id, subscriptions.c.enabled)

seen_papers = sa.Table(
    "topic_seen_papers",
    metadata,
    sa.Column("topic_id", sa.ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
    sa.Column("paper_id", sa.String(48), primary_key=True),
    sa.Column("submitted_at", timestamp, nullable=False),
)

notifications = sa.Table(
    "notifications",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("uid", sa.ForeignKey("users.uid", ondelete="CASCADE"), nullable=False),
    sa.Column("paper_id", sa.ForeignKey("papers.id"), nullable=False),
    sa.Column("created_at", timestamp, nullable=False),
    sa.Column("read_at", timestamp),
    sa.UniqueConstraint("uid", "paper_id"),
)
sa.Index("ix_notifications_user_time", notifications.c.uid, notifications.c.created_at)
sa.Index("ix_notifications_user_read", notifications.c.uid, notifications.c.read_at)

comments = sa.Table(
    "comments",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("paper_id", sa.ForeignKey("papers.id"), nullable=False),
    sa.Column("uid", sa.ForeignKey("users.uid"), nullable=False),
    sa.Column("parent_id", sa.ForeignKey("comments.id")),
    sa.Column("body", sa.String(2000)),
    sa.Column("created_at", timestamp, nullable=False),
    sa.Column("updated_at", timestamp, nullable=False),
    sa.Column("deleted_at", timestamp),
)
sa.Index("ix_comments_thread", comments.c.paper_id, comments.c.parent_id, comments.c.id)


likes = sa.Table(
    "likes", metadata,
    sa.Column("uid", sa.ForeignKey("users.uid", ondelete="CASCADE"), primary_key=True),
    sa.Column("paper_id", sa.ForeignKey("papers.id"), primary_key=True),
    sa.Column("created_at", timestamp, nullable=False),
)
sa.Index("ix_likes_paper_id", likes.c.paper_id)
sa.Index("ix_favorites_paper_id", favorites.c.paper_id)
