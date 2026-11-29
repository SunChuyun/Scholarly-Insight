"""Store one like per reader and paper."""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.create_table(
        "likes",
        sa.Column("uid", sa.String(128), sa.ForeignKey("users.uid", ondelete="CASCADE"), primary_key=True),
        sa.Column("paper_id", sa.String(48), sa.ForeignKey("papers.id"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_likes_paper_id", "likes", ["paper_id"])
    op.create_index("ix_favorites_paper_id", "favorites", ["paper_id"])


def downgrade():
    op.drop_index("ix_favorites_paper_id", table_name="favorites")
    op.drop_index("ix_likes_paper_id", table_name="likes")
    op.drop_table("likes")
