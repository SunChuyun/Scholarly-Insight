"""Manage topic subscriptions and in-app notifications."""

from datetime import UTC, datetime

import sqlalchemy as sa
from flask import Blueprint, current_app, jsonify, request

from backend.api.errors import APIError
from backend.api.inputs import category_value, flag, json_body, pagination, text_value
from backend.auth import request_identity
from backend.persistence.database import ensure_user, insert, iso_timestamp, page_of
from backend.persistence.schema import (
    notifications,
    papers,
    subscriptions,
    topics,
    users,
)

alerts = Blueprint("alerts", __name__, url_prefix="/api")
MAX_SUBSCRIPTIONS = 20
MAX_RECORD_ID = 2**31 - 1


def subscription_query(uid):
    return (
        sa.select(
            topics.c.id,
            topics.c.query,
            topics.c.category,
            subscriptions.c.enabled,
            subscriptions.c.enabled_at,
        )
        .join(subscriptions)
        .where(subscriptions.c.uid == uid)
    )


def subscription_payload(row):
    return {
        "id": row["id"],
        "query": row["query"],
        "category": row["category"] or None,
        "enabled": row["enabled"],
        "enabled_at": iso_timestamp(row["enabled_at"]),
    }


@alerts.get("/subscriptions")
def list_subscriptions():
    identity = request_identity()
    with current_app.extensions["database"].engine.connect() as connection:
        rows = connection.execute(subscription_query(identity.uid).order_by(topics.c.id)).mappings()
        return jsonify(items=[subscription_payload(row) for row in rows])


@alerts.post("/subscriptions")
def subscribe():
    identity = request_identity()
    body = json_body("query", "category")
    query = text_value(body.get("query", ""), 160, "INVALID_QUERY")
    category = category_value(body.get("category", ""))
    if not query and not category:
        raise APIError(
            "INVALID_SUBSCRIPTION", "Provide a keyword query, an arXiv category, or both."
        )
    now = datetime.now(UTC)
    with current_app.extensions["database"].engine.begin() as connection:
        ensure_user(connection, identity, now)
        connection.execute(
            sa.select(users.c.uid).where(users.c.uid == identity.uid).with_for_update()
        )
        connection.execute(
            insert(connection, topics)
            .values(query=query, category=category, next_check_at=now)
            .on_conflict_do_nothing(index_elements=[topics.c.query, topics.c.category])
        )
        topic_id = connection.execute(
            sa.select(topics.c.id).where(topics.c.query == query, topics.c.category == category)
        ).scalar_one()
        statement = subscription_query(identity.uid).where(topics.c.id == topic_id)
        if connection.execute(statement).first() is None:
            count = connection.execute(
                sa.select(sa.func.count())
                .select_from(subscriptions)
                .where(subscriptions.c.uid == identity.uid)
            ).scalar_one()
            if count >= MAX_SUBSCRIPTIONS:
                raise APIError("SUBSCRIPTION_LIMIT", "You can save up to 20 subscriptions.", 409)
        connection.execute(
            insert(connection, subscriptions)
            .values(uid=identity.uid, topic_id=topic_id, enabled=True, enabled_at=now)
            .on_conflict_do_update(
                index_elements=[subscriptions.c.uid, subscriptions.c.topic_id],
                set_={"enabled": True, "enabled_at": now},
                where=subscriptions.c.enabled.is_(False),
            )
        )
        return jsonify(subscription_payload(connection.execute(statement).mappings().one()))


@alerts.route("/subscriptions/<int:topic_id>", methods=["PATCH", "DELETE"])
def change_subscription(topic_id):
    identity = request_identity()
    if topic_id > MAX_RECORD_ID:
        raise APIError("SUBSCRIPTION_NOT_FOUND", "The subscription was not found.", 404)
    condition = (subscriptions.c.uid == identity.uid, subscriptions.c.topic_id == topic_id)
    with current_app.extensions["database"].engine.begin() as connection:
        if request.method == "DELETE":
            connection.execute(subscriptions.delete().where(*condition))
            return "", 204
        enabled = flag(json_body("enabled").get("enabled"), "enabled")
        values = {"enabled": enabled}
        if enabled:
            values["enabled_at"] = datetime.now(UTC)
        connection.execute(
            subscriptions.update()
            .where(*condition, subscriptions.c.enabled != enabled)
            .values(**values)
        )
        row = (
            connection.execute(subscription_query(identity.uid).where(topics.c.id == topic_id))
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise APIError("SUBSCRIPTION_NOT_FOUND", "The subscription was not found.", 404)
        return jsonify(subscription_payload(row))


@alerts.get("/notifications")
def list_notifications():
    identity = request_identity()
    page, limit = pagination()
    unread_only = request.args.get("unread", "false")
    if unread_only not in {"true", "false"}:
        raise APIError("INVALID_UNREAD_FILTER", "unread must be true or false.")
    condition = notifications.c.uid == identity.uid
    unread = notifications.c.read_at.is_(None)
    statement = (
        sa.select(notifications, papers.c.document)
        .join(papers)
        .where(condition)
        .order_by(notifications.c.created_at.desc(), notifications.c.id.desc())
    )
    if unread_only == "true":
        statement = statement.where(unread)
    with current_app.extensions["database"].engine.connect() as connection:
        result = page_of(
            connection,
            statement,
            lambda row: {
                "id": row["id"],
                "paper_id": row["paper_id"],
                "paper": row["document"],
                "created_at": iso_timestamp(row["created_at"]),
                "read_at": iso_timestamp(row["read_at"]),
            },
            page,
            limit,
        )
        result["unread_count"] = connection.execute(
            sa.select(sa.func.count()).select_from(notifications).where(condition, unread)
        ).scalar_one()
    return jsonify(result)


@alerts.patch("/notifications/<int:notification_id>")
def change_notification(notification_id):
    identity = request_identity()
    if notification_id > MAX_RECORD_ID:
        raise APIError("NOTIFICATION_NOT_FOUND", "The notification was not found.", 404)
    read = flag(json_body("read").get("read"), "read")
    read_at = sa.func.coalesce(notifications.c.read_at, datetime.now(UTC)) if read else None
    with current_app.extensions["database"].engine.begin() as connection:
        row = connection.execute(
            notifications.update()
            .where(notifications.c.uid == identity.uid, notifications.c.id == notification_id)
            .values(read_at=read_at)
            .returning(notifications.c.read_at)
        ).one_or_none()
        if row is None:
            raise APIError("NOTIFICATION_NOT_FOUND", "The notification was not found.", 404)
    return jsonify(id=notification_id, read_at=iso_timestamp(row.read_at))


@alerts.patch("/notifications")
def read_all_notifications():
    identity = request_identity()
    if not flag(json_body("read").get("read"), "read"):
        raise APIError("INVALID_BODY", "Send read: true to mark all notifications as read.")
    with current_app.extensions["database"].engine.begin() as connection:
        changed = connection.execute(
            notifications.update()
            .where(notifications.c.uid == identity.uid, notifications.c.read_at.is_(None))
            .values(read_at=datetime.now(UTC))
        ).rowcount
    return jsonify(updated=changed)
