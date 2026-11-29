"""Public aggregate counts and per-user paper likes."""

import sqlalchemy as sa
from flask import Blueprint, current_app, jsonify, request

from backend.auth import request_identity
from backend.api.workspace import activity_paper_id, delete_activity, save_activity
from backend.persistence.schema import comments, favorites, likes

engagement = Blueprint("engagement", __name__, url_prefix="/api")


@engagement.get("/engagement")
def paper_engagement():
    identity = request_identity(optional=True)
    paper_id = activity_paper_id()
    def count(table, *conditions):
        return sa.select(sa.func.count()).select_from(table).where(
            table.c.paper_id == paper_id, *conditions
        ).scalar_subquery()
    with current_app.extensions["database"].engine.connect() as connection:
        row = connection.execute(sa.select(
            count(likes).label("likes"),
            count(favorites).label("favorites"),
            count(comments, comments.c.deleted_at.is_(None)).label("comments"),
            count(likes, likes.c.uid == identity.uid).label("liked") if identity else sa.literal(0).label("liked"),
            count(favorites, favorites.c.uid == identity.uid).label("saved") if identity else sa.literal(0).label("saved"),
        )).mappings().one()
    return jsonify(paper_id=paper_id, likes=row["likes"], favorites=row["favorites"],
                   comments=row["comments"], liked=bool(row["liked"]), saved=bool(row["saved"]))


@engagement.route("/likes", methods=["PUT", "DELETE"])
def change_like():
    identity = request_identity()
    if request.method == "PUT":
        return save_activity(likes, likes.c.created_at, identity)
    return delete_activity(likes, identity.uid, activity_paper_id())
