"""Create the baseline Scholarly Insight schema."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.create_table(
        "papers",
        sa.Column("id", sa.String(length=48), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("document", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_papers")),
    )
    op.create_table(
        "topics",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("query", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=27), nullable=False),
        sa.Column("next_check_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("checkpoint_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_topics")),
        sa.UniqueConstraint("query", "category", name=op.f("uq_topics_query")),
    )
    op.create_index(op.f("ix_topics_next_check_at"), "topics", ["next_check_at"], unique=False)
    op.create_table(
        "users",
        sa.Column("uid", sa.String(length=128), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("uid", name=op.f("pk_users")),
    )
    op.create_table(
        "comments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("paper_id", sa.String(length=48), nullable=False),
        sa.Column("uid", sa.String(length=128), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("body", sa.String(length=2000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["paper_id"], ["papers.id"], name=op.f("fk_comments_paper_id_papers")
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["comments.id"], name=op.f("fk_comments_parent_id_comments")
        ),
        sa.ForeignKeyConstraint(["uid"], ["users.uid"], name=op.f("fk_comments_uid_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_comments")),
    )
    op.create_index("ix_comments_thread", "comments", ["paper_id", "parent_id", "id"], unique=False)
    op.create_table(
        "favorites",
        sa.Column("uid", sa.String(length=128), nullable=False),
        sa.Column("paper_id", sa.String(length=48), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["paper_id"], ["papers.id"], name=op.f("fk_favorites_paper_id_papers")
        ),
        sa.ForeignKeyConstraint(
            ["uid"], ["users.uid"], name=op.f("fk_favorites_uid_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("uid", "paper_id", name=op.f("pk_favorites")),
    )
    op.create_index("ix_favorites_user_time", "favorites", ["uid", "saved_at"], unique=False)
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("uid", sa.String(length=128), nullable=False),
        sa.Column("paper_id", sa.String(length=48), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["paper_id"], ["papers.id"], name=op.f("fk_notifications_paper_id_papers")
        ),
        sa.ForeignKeyConstraint(
            ["uid"], ["users.uid"], name=op.f("fk_notifications_uid_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint("uid", "paper_id", name=op.f("uq_notifications_uid")),
    )
    op.create_index("ix_notifications_user_read", "notifications", ["uid", "read_at"], unique=False)
    op.create_index(
        "ix_notifications_user_time", "notifications", ["uid", "created_at"], unique=False
    )
    op.create_table(
        "reading_history",
        sa.Column("uid", sa.String(length=128), nullable=False),
        sa.Column("paper_id", sa.String(length=48), nullable=False),
        sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["paper_id"], ["papers.id"], name=op.f("fk_reading_history_paper_id_papers")
        ),
        sa.ForeignKeyConstraint(
            ["uid"], ["users.uid"], name=op.f("fk_reading_history_uid_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("uid", "paper_id", name=op.f("pk_reading_history")),
    )
    op.create_index(
        "ix_reading_history_user_time", "reading_history", ["uid", "viewed_at"], unique=False
    )
    op.create_table(
        "subscriptions",
        sa.Column("uid", sa.String(length=128), nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_subscriptions_topic_id_topics"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uid"], ["users.uid"], name=op.f("fk_subscriptions_uid_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("uid", "topic_id", name=op.f("pk_subscriptions")),
    )
    op.create_index(
        "ix_subscriptions_topic_enabled", "subscriptions", ["topic_id", "enabled"], unique=False
    )
    op.create_table(
        "topic_seen_papers",
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("paper_id", sa.String(length=48), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_topic_seen_papers_topic_id_topics"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("topic_id", "paper_id", name=op.f("pk_topic_seen_papers")),
    )


def downgrade():
    op.drop_table("topic_seen_papers")
    op.drop_index("ix_subscriptions_topic_enabled", table_name="subscriptions")
    op.drop_table("subscriptions")
    op.drop_index("ix_reading_history_user_time", table_name="reading_history")
    op.drop_table("reading_history")
    op.drop_index("ix_notifications_user_time", table_name="notifications")
    op.drop_index("ix_notifications_user_read", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_favorites_user_time", table_name="favorites")
    op.drop_table("favorites")
    op.drop_index("ix_comments_thread", table_name="comments")
    op.drop_table("comments")
    op.drop_table("users")
    op.drop_index(op.f("ix_topics_next_check_at"), table_name="topics")
    op.drop_table("topics")
    op.drop_table("papers")
