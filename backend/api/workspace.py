"""Account, favorites, and reading-history endpoints."""

from datetime import UTC, datetime

import sqlalchemy as sa
from flask import Blueprint, current_app, jsonify, request

from backend.api.inputs import json_body, pagination, paper_id_value, text_value
from backend.api.papers import lookup_paper
from backend.auth import request_identity
from backend.clients.arxiv import paper_identity
from backend.persistence.database import (
    ensure_user,
    insert,
    iso_timestamp,
    page_of,
    store_paper,
)
from backend.persistence.schema import favorites, history, papers, users

workspace = Blueprint("workspace", __name__, url_prefix="/api")


@workspace.route("/me", methods=["GET", "PATCH"])
def profile():
    identity = request_identity()
    display_name = None
    if request.method == "PATCH":
        display_name = text_value(
            json_body("display_name").get("display_name"), 80, "INVALID_DISPLAY_NAME", required=True
        )
    database = current_app.extensions["database"]
    profile_query = sa.select(users).where(users.c.uid == identity.uid)
    with database.engine.begin() as connection:
        row = connection.execute(profile_query).one_or_none()
        if row is None:
            ensure_user(connection, identity, datetime.now(UTC))
        if display_name is not None:
            connection.execute(
                users.update().where(users.c.uid == identity.uid).values(display_name=display_name)
            )
        if row is None or display_name is not None:
            row = connection.execute(profile_query).one()
    return jsonify(
        uid=row.uid,
        display_name=row.display_name,
        email=identity.email,
        email_verified=identity.email_verified,
        created_at=iso_timestamp(row.created_at),
    )


def list_activity(table, timestamp, uid):
    page, limit = pagination()
    statement = (
        sa.select(table.c.paper_id, timestamp, papers.c.document)
        .join(papers, table.c.paper_id == papers.c.id)
        .where(table.c.uid == uid)
        .order_by(timestamp.desc(), table.c.paper_id)
    )
    with current_app.extensions["database"].engine.connect() as connection:
        return jsonify(
            page_of(
                connection,
                statement,
                lambda row: {
                    "paper_id": row["paper_id"],
                    timestamp.name: iso_timestamp(row[timestamp.name]),
                    "paper": row["document"],
                },
                page,
                limit,
            )
        )


def save_activity(table, timestamp, identity, *, refresh_time=False):
    paper_id = paper_id_value(json_body("paper_id").get("paper_id"))
    paper = lookup_paper(paper_id, prefer_stored=True)
    now = datetime.now(UTC)
    with current_app.extensions["database"].engine.begin() as connection:
        ensure_user(connection, identity, now)
        canonical_id = store_paper(connection, paper)
        statement = insert(connection, table).values(
            uid=identity.uid, paper_id=canonical_id, **{timestamp.name: now}
        )
        fields = [table.c.uid, table.c.paper_id]
        if refresh_time:
            statement = statement.on_conflict_do_update(
                index_elements=fields, set_={timestamp.name: now}, where=timestamp < now
            )
        else:
            statement = statement.on_conflict_do_nothing(index_elements=fields)
        connection.execute(statement)
        recorded = connection.execute(
            sa.select(timestamp).where(
                table.c.uid == identity.uid, table.c.paper_id == canonical_id
            )
        ).scalar_one()
    return jsonify({"paper_id": canonical_id, timestamp.name: iso_timestamp(recorded)})


def delete_activity(table, uid, paper_id=None):
    statement = table.delete().where(table.c.uid == uid)
    if paper_id is not None:
        statement = statement.where(table.c.paper_id == paper_id)
    with current_app.extensions["database"].engine.begin() as connection:
        connection.execute(statement)
    return "", 204


def activity_paper_id():
    return paper_identity(paper_id_value(request.args.get("paper_id")))[0]


@workspace.route("/favorites", methods=["GET", "PUT", "DELETE"])
def favorite_collection():
    identity = request_identity()
    if request.method == "PUT":
        return save_activity(favorites, favorites.c.saved_at, identity)
    if request.method == "DELETE":
        return delete_activity(favorites, identity.uid, activity_paper_id())
    return list_activity(favorites, favorites.c.saved_at, identity.uid)


@workspace.get("/favorites/status")
def favorite_status():
    identity = request_identity()
    paper_id = activity_paper_id()
    with current_app.extensions["database"].engine.connect() as connection:
        saved = connection.execute(
            sa.select(favorites.c.paper_id).where(
                favorites.c.uid == identity.uid, favorites.c.paper_id == paper_id
            )
        ).scalar_one_or_none()
    return jsonify(paper_id=paper_id, saved=saved is not None)


@workspace.route("/history", methods=["GET", "POST", "DELETE"])
def reading_history():
    identity = request_identity()
    if request.method == "POST":
        return save_activity(history, history.c.viewed_at, identity, refresh_time=True)
    if request.method == "DELETE":
        return delete_activity(history, identity.uid, activity_paper_id())
    return list_activity(history, history.c.viewed_at, identity.uid)


@workspace.delete("/history/all")
def clear_history():
    return delete_activity(history, request_identity().uid)
