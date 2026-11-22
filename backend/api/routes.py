"""Public search and health endpoints."""

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import select

from backend.api.errors import APIError
from backend.api.inputs import (
    category_value,
    integer,
    paper_id_value,
    submitted_dates,
    text_value,
)
from backend.api.papers import lookup_paper
from backend.clients.arxiv import MAX_SEARCH_PAGES, SEARCH_SORTS, search_papers
from backend.persistence.schema import users

api = Blueprint("api", __name__, url_prefix="/api")


@api.get("/health")
def health():
    """Report backend reachability without contacting external services."""
    return jsonify({"status": "ok"})


@api.get("/ready")
def ready():
    """Check that the configured application database can serve queries."""
    with current_app.extensions["database"].engine.connect() as connection:
        connection.execute(select(users.c.uid).limit(1))
    return jsonify({"status": "ready"})


@api.get("/search")
def search():
    """Return up to 20 matching papers for a keyword query and page number."""
    query = text_value(request.args.get("q", ""), 300, "INVALID_QUERY")
    page = integer(request.args.get("page", "1"), MAX_SEARCH_PAGES, "INVALID_PAGE", "page")
    author = text_value(request.args.get("author", ""), 120, "INVALID_AUTHOR")
    category = category_value(request.args.get("category", ""))
    filters = {}
    if author:
        filters["author"] = author
    if category:
        filters["category"] = category
    start, end = request.args.get("from_date"), request.args.get("to_date")
    if start is not None or end is not None:
        if start == "" or end == "":
            raise APIError("INVALID_DATE_RANGE", "Omit an unused date filter.")
        filters["date_range"] = submitted_dates(start, end)
    if not query and not filters:
        raise APIError("INVALID_QUERY", "Provide q, author, category, or a submission date.")
    sort = request.args.get("sort", "relevance")
    if sort not in SEARCH_SORTS:
        raise APIError("INVALID_SORT", "Use relevance, submitted_desc, or updated_desc.")
    if sort != "relevance":
        filters["sort"] = sort
    result = current_app.extensions["discovery"].get(
        ("search", query, page, tuple(filters.items())),
        lambda: search_papers(query, page, **filters),
    )
    return jsonify(result)


@api.get("/papers")
def detail():
    """Look up the full metadata for one arXiv paper."""
    paper_id = paper_id_value(request.args.get("id"))
    return jsonify(lookup_paper(paper_id))
