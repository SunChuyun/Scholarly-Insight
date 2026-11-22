"""Read and validate shared API inputs."""

import re
from datetime import UTC, date, datetime, time

from flask import request

from backend.api.errors import APIError
from backend.clients.arxiv import paper_identity

CATEGORY = re.compile(r"[a-z][a-z-]{0,23}(?:\.[A-Z]{2})?")


def json_body(*allowed):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.keys() - set(allowed):
        raise APIError(
            "INVALID_BODY", f"Provide a JSON object using only {', '.join(allowed)}."
        )
    return body


def text_value(value, limit, code, *, required=False, multiline=False):
    if not isinstance(value, str):
        raise APIError(code, "Expected text.")
    value = value.strip() if multiline else " ".join(value.split())
    if (
        len(value) > limit
        or (required and not value)
        or "\x00" in value
        or any("\ud800" <= char <= "\udfff" for char in value)
    ):
        raise APIError(code, f"Expected {'1' if required else '0'} to {limit} characters.")
    return value


def flag(value, field):
    if not isinstance(value, bool):
        raise APIError("INVALID_BODY", f"{field} must be true or false.")
    return value


def category_value(value):
    if not isinstance(value, str):
        raise APIError("INVALID_CATEGORY", "Expected an arXiv category such as cs.AI.")
    value = value.strip()
    if value and not CATEGORY.fullmatch(value):
        raise APIError("INVALID_CATEGORY", "Expected an arXiv category such as cs.AI.")
    return value


def integer(value, limit, code, field):
    if (
        not isinstance(value, str)
        or len(value) > 12
        or not value.isascii()
        or not value.isdecimal()
    ):
        raise APIError(code, f"{field} must be an integer from 1 to {limit}.")
    result = int(value)
    if not 1 <= result <= limit:
        raise APIError(code, f"{field} must be an integer from 1 to {limit}.")
    return result


def pagination():
    page = integer(request.args.get("page", "1"), 1000, "INVALID_PAGE", "page")
    limit = integer(request.args.get("limit", "20"), 50, "INVALID_LIMIT", "limit")
    return page, limit


def paper_id_value(value):
    try:
        paper_identity(value)
    except ValueError as exc:
        raise APIError("INVALID_PAPER_ID", "Provide a valid arXiv paper ID.") from exc
    return value


def submitted_dates(from_date, to_date):
    try:
        start = _calendar_date(from_date) if from_date else date(1991, 1, 1)
        end = _calendar_date(to_date) if to_date else datetime.now(UTC).date()
        if start > end or start.year < 1991:
            raise ValueError
    except ValueError as exc:
        raise APIError(
            "INVALID_DATE_RANGE",
            "Use YYYY-MM-DD dates from 1991 onward, with from_date on or before to_date.",
        ) from exc
    return datetime.combine(start, time.min, UTC), datetime.combine(end, time(23, 59), UTC)


def _calendar_date(value):
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError
    return result
