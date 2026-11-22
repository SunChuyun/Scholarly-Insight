"""Public paper discussions and authenticated comment management."""

from datetime import UTC, datetime

import sqlalchemy as sa
from flask import Blueprint, current_app, jsonify, request

from backend.api.errors import APIError
from backend.api.inputs import (
    integer,
    json_body,
    pagination,
    paper_id_value,
    text_value,
)
from backend.api.papers import lookup_paper
from backend.auth import request_identity
from backend.clients.arxiv import paper_identity
from backend.persistence.database import (
    ensure_user,
    iso_timestamp,
    page_of,
    store_paper,
)
from backend.persistence.schema import comments, users

discussions = Blueprint("discussions", __name__, url_prefix="/api")
MAX_COMMENT_ID = 2**31 - 1


def comment_query():
    replies = comments.alias("replies")
    count = (
        sa.select(sa.func.count())
        .select_from(replies)
        .where(replies.c.parent_id == comments.c.id)
        .correlate(comments)
        .scalar_subquery()
    )
    return sa.select(comments, users.c.display_name, count.label("reply_count")).join(users)


def serialize_comment(row, identity):
    deleted = row["deleted_at"] is not None
    return {
        "id": row["id"],
        "paper_id": row["paper_id"],
        "parent_id": row["parent_id"],
        "body": row["body"],
        "author": None if deleted else {"display_name": row["display_name"]},
        "created_at": iso_timestamp(row["created_at"]),
        "updated_at": iso_timestamp(row["updated_at"]),
        "deleted": deleted,
        "can_edit": bool(not deleted and identity and identity.uid == row["uid"]),
        "reply_count": row["reply_count"],
    }


def check_parent(connection, paper_id, parent_id, *, writing=False):
    statement = sa.select(comments).where(
        comments.c.id == parent_id, comments.c.paper_id == paper_id
    )
    if writing:
        statement = statement.with_for_update()
    parent = connection.execute(statement).one_or_none()
    if parent is None:
        raise APIError("COMMENT_NOT_FOUND", "The parent comment was not found on this paper.", 404)
    if parent.parent_id is not None:
        raise APIError("INVALID_PARENT", "Replies can only be attached to a top-level comment.")
    if writing and parent.deleted_at is not None:
        raise APIError("COMMENT_DELETED", "The parent comment was deleted.", 409)


@discussions.get("/comments")
def list_comments():
    identity = request_identity(optional=True)
    paper_id = paper_identity(paper_id_value(request.args.get("paper_id")))[0]
    page, limit = pagination()
    parent = request.args.get("parent_id")
    if parent is not None:
        parent = integer(parent, MAX_COMMENT_ID, "INVALID_PARENT", "parent_id")
    with current_app.extensions["database"].engine.connect() as connection:
        if parent is not None:
            check_parent(connection, paper_id, parent)
        statement = (
            comment_query()
            .where(comments.c.paper_id == paper_id, comments.c.parent_id == parent)
            .order_by(comments.c.id)
        )
        return jsonify(
            page_of(
                connection, statement, lambda row: serialize_comment(row, identity), page, limit
            )
        )


@discussions.post("/comments")
def create_comment():
    identity = request_identity()
    payload = json_body("paper_id", "body", "parent_id")
    paper_id = paper_id_value(payload.get("paper_id"))
    body = text_value(payload.get("body"), 2000, "INVALID_COMMENT", required=True, multiline=True)
    parent = payload.get("parent_id")
    if parent is not None and (type(parent) is not int or not 1 <= parent <= MAX_COMMENT_ID):
        raise APIError("INVALID_PARENT", "parent_id must be a positive comment ID.")
    paper = lookup_paper(paper_id, prefer_stored=True)
    now = datetime.now(UTC)
    with current_app.extensions["database"].engine.begin() as connection:
        ensure_user(connection, identity, now)
        canonical_id = store_paper(connection, paper)
        if parent is not None:
            check_parent(connection, canonical_id, parent, writing=True)
        comment_id = connection.execute(
            comments.insert()
            .values(
                paper_id=canonical_id,
                uid=identity.uid,
                parent_id=parent,
                body=body,
                created_at=now,
                updated_at=now,
            )
            .returning(comments.c.id)
        ).scalar_one()
        row = (
            connection.execute(comment_query().where(comments.c.id == comment_id)).mappings().one()
        )
        return jsonify(serialize_comment(row, identity)), 201


@discussions.route("/comments/<int:comment_id>", methods=["PATCH", "DELETE"])
def change_comment(comment_id):
    identity = request_identity()
    if comment_id > MAX_COMMENT_ID:
        raise APIError("COMMENT_NOT_FOUND", "The comment was not found.", 404)
    body = None
    if request.method == "PATCH":
        body = text_value(
            json_body("body").get("body"), 2000, "INVALID_COMMENT", required=True, multiline=True
        )
    now = datetime.now(UTC)
    with current_app.extensions["database"].engine.begin() as connection:
        statement = (
            comments.update()
            .where(
                comments.c.id == comment_id,
                comments.c.uid == identity.uid,
                comments.c.deleted_at.is_(None),
            )
            .values(
                body=body, updated_at=now, deleted_at=now if request.method == "DELETE" else None
            )
        )
        if connection.execute(statement).rowcount == 0:
            row = connection.execute(
                sa.select(comments.c.uid).where(comments.c.id == comment_id)
            ).one_or_none()
            if row is None:
                raise APIError("COMMENT_NOT_FOUND", "The comment was not found.", 404)
            if row.uid != identity.uid:
                raise APIError("FORBIDDEN", "Only the author can change this comment.", 403)
            if request.method == "PATCH":
                raise APIError("COMMENT_DELETED", "The comment was deleted.", 409)
        if request.method == "DELETE":
            return "", 204
        row = (
            connection.execute(comment_query().where(comments.c.id == comment_id)).mappings().one()
        )
        return jsonify(serialize_comment(row, identity))
