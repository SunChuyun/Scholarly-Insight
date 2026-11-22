"""Share paper lookup between discovery and paper-related writes."""

from flask import current_app

from backend.clients.arxiv import get_paper


def lookup_paper(paper_id, *, prefer_stored=False):
    if prefer_stored:
        existing = current_app.extensions["database"].stored_paper(paper_id)
        if existing is not None:
            return existing
    return current_app.extensions["discovery"].get(("paper", paper_id), lambda: get_paper(paper_id))
