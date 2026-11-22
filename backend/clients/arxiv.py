"""Query arXiv and convert Atom feeds into JSON-ready paper metadata."""

import math
import re
import threading
import time
import xml.etree.ElementTree as ET
from contextlib import closing
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import requests
from urllib3.exceptions import ReadTimeoutError

API_URL = "https://export.arxiv.org/api/query"
PAGE_SIZE = 20
MAX_SEARCH_PAGES = 250
SCAN_PAGE_SIZE = 100
REQUEST_INTERVAL = 3.0
MAX_FEED_BYTES = 4 * 1024 * 1024
SEARCH_SORTS = {
    "relevance": "relevance",
    "submitted_desc": "submittedDate",
    "updated_desc": "lastUpdatedDate",
}
PAPER_ID = re.compile(
    r"(?P<base>[0-9]{4}\.[0-9]{4,5}|[a-zA-Z][a-zA-Z.-]{0,23}/[0-9]{7})"
    r"(?:v(?P<version>[1-9][0-9]{0,8}))?"
)
ARXIV_HOSTS = {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}
NAMESPACES = {
    "atom": "http://www.w3.org/2005/Atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}
_request_lock = threading.Lock()
_last_request_started = None
_retry_until = 0.0


class ArxivError(Exception):
    """An upstream failure that can be returned as an HTTP error."""

    def __init__(self, message, status_code=502, *, code="UPSTREAM_ERROR", retry_after=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.retry_after = retry_after


def paper_identity(paper_id):
    """Return the stable ID and numeric version after validating the identifier."""
    match = PAPER_ID.fullmatch(paper_id) if isinstance(paper_id, str) else None
    if match is None:
        raise ValueError("Invalid arXiv paper ID.")
    return match["base"], int(match["version"] or 0)


def _text(element, path):
    return " ".join(element.findtext(path, default="", namespaces=NAMESPACES).split())


def _quoted(term):
    escaped = term.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _query_terms(query, *, author=None, category=None, date_range=None):
    terms = [f"all:{_quoted(term)}" for term in query.split()]
    if author:
        terms.append(f"au:{_quoted(author)}")
    if category:
        terms.append(f"cat:{category}")
    if date_range:
        start, end = date_range
        terms.append(f"submittedDate:[{start:%Y%m%d%H%M} TO {end:%Y%m%d%H%M}]")
    return " AND ".join(terms)


def _retry_delay(response):
    value = response.headers.get("Retry-After")
    try:
        return min(31_536_000, max(3, int(value)))
    except (TypeError, ValueError):
        try:
            retry_at = parsedate_to_datetime(value)
            return max(3, math.ceil((retry_at - datetime.now(UTC)).total_seconds()))
        except (TypeError, ValueError, OverflowError):
            return 60


def _read_feed(params):
    global _last_request_started, _retry_until
    with _request_lock:
        if _last_request_started is not None:
            now = time.monotonic()
            if _retry_until > now:
                raise ArxivError(
                    "arXiv is limiting requests. Please try again later.",
                    503,
                    retry_after=math.ceil(_retry_until - now),
                )
            delay = REQUEST_INTERVAL - (now - _last_request_started)
            if delay > 0:
                time.sleep(delay)
        _last_request_started = time.monotonic()
        try:
            with closing(
                requests.get(
                    API_URL,
                    params=params,
                    headers={"User-Agent": "ScholarlyInsight/1.0"},
                    timeout=(4, 8),
                    allow_redirects=False,
                    stream=True,
                )
            ) as response:
                response.raise_for_status()
                if 300 <= response.status_code < 400:
                    raise ArxivError("arXiv returned an unexpected redirect.")
                content = bytearray()
                for chunk in response.iter_content(chunk_size=16 * 1024):
                    content.extend(chunk)
                    if len(content) > MAX_FEED_BYTES:
                        raise ArxivError("arXiv returned an oversized paper feed.")
                    if time.monotonic() - _last_request_started > 12:
                        raise requests.Timeout
                return content
        except requests.Timeout as exc:
            raise ArxivError("The request to arXiv timed out. Please try again.", 504) from exc
        except requests.RequestException as exc:
            if exc.args and isinstance(exc.args[0], ReadTimeoutError):
                raise ArxivError("The request to arXiv timed out. Please try again.", 504) from exc
            if getattr(exc.response, "status_code", None) in (429, 503):
                delay = _retry_delay(exc.response)
                _retry_until = time.monotonic() + delay
                raise ArxivError(
                    "arXiv is temporarily unavailable. Please try again later.",
                    503,
                    retry_after=delay,
                ) from exc
            raise ArxivError("arXiv is temporarily unavailable. Please try again later.") from exc


def _paper(entry):
    identifier = urlparse(_text(entry, "atom:id"))
    paper_id = identifier.path.removeprefix("/abs/")
    title = _text(entry, "atom:title")
    if (
        identifier.hostname not in ARXIV_HOSTS
        or not identifier.path.startswith("/abs/")
        or not title
    ):
        raise ValueError("Expected a paper entry.")
    paper_identity(paper_id)
    pdf_url = None
    for link in entry.findall("atom:link", NAMESPACES):
        if link.get("title") == "pdf":
            target = urlparse(link.get("href", ""))
            if (
                target.hostname in ARXIV_HOSTS
                and target.path.removesuffix(".pdf") == f"/pdf/{paper_id}"
            ):
                pdf_url = f"https://arxiv.org{target.path}"
                break
    return {
        "id": paper_id,
        "title": title,
        "authors": [
            _text(author, "atom:name") for author in entry.findall("atom:author", NAMESPACES)
        ],
        "abstract": _text(entry, "atom:summary"),
        "submitted_at": _text(entry, "atom:published"),
        "updated_at": _text(entry, "atom:updated"),
        "categories": [
            category.get("term")
            for category in entry.findall("atom:category", NAMESPACES)
            if category.get("term")
        ],
        "abstract_url": f"https://arxiv.org/abs/{paper_id}",
        "pdf_url": pdf_url,
    }


def _fetch(params):
    content = _read_feed(params)
    try:
        feed = ET.fromstring(content)
        if feed.tag != f"{{{NAMESPACES['atom']}}}feed":
            raise ValueError("Expected an Atom feed.")
        total = int(feed.findtext("opensearch:totalResults", namespaces=NAMESPACES))
        entries = feed.findall("atom:entry", NAMESPACES)
        if total < 0 or len(entries) > params["max_results"] or len(entries) > total:
            raise ValueError("Invalid result count.")
        return total, [_paper(entry) for entry in entries], _text(feed, "atom:updated")
    except (ET.ParseError, TypeError, ValueError) as exc:
        raise ArxivError("arXiv returned an invalid paper feed.") from exc


def search_papers(query, page, *, author=None, category=None, date_range=None, sort="relevance"):
    """Fetch one result page with all filters applied by arXiv."""
    total, items, _ = _fetch(
        {
            "search_query": _query_terms(
                query, author=author, category=category, date_range=date_range
            ),
            "start": (page - 1) * PAGE_SIZE,
            "max_results": PAGE_SIZE,
            "sortBy": SEARCH_SORTS[sort],
            "sortOrder": "descending",
        }
    )
    total_pages = min(MAX_SEARCH_PAGES, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    return {
        "query": query,
        "page": page,
        "page_size": PAGE_SIZE,
        "total": total,
        "total_pages": total_pages,
        "has_previous": page > 1,
        "has_next": page < total_pages,
        "items": items,
    }


def get_paper(paper_id):
    """Fetch a single paper by stable or versioned arXiv ID."""
    requested_id, requested_version = paper_identity(paper_id)
    total, items, _ = _fetch({"id_list": paper_id, "max_results": 1})
    if not items and total == 0:
        raise ArxivError("The requested paper was not found.", 404, code="PAPER_NOT_FOUND")
    if len(items) != 1 or total != 1:
        raise ArxivError("arXiv returned an invalid paper lookup response.")
    found_id, found_version = paper_identity(items[0]["id"])
    if found_id != requested_id or (requested_version and requested_version != found_version):
        raise ArxivError("arXiv returned a different paper.")
    return items[0]


def recent_papers(query, category, start, end, page):
    """Fetch a subscription page for a fixed UTC submission window."""
    return _fetch(
        {
            "search_query": _query_terms(query, category=category, date_range=(start, end)),
            "start": (page - 1) * SCAN_PAGE_SIZE,
            "max_results": SCAN_PAGE_SIZE,
            "sortBy": "submittedDate",
            "sortOrder": "ascending",
        }
    )
