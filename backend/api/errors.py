"""Consistent JSON errors for route validation and HTTP failures."""

from flask import jsonify


def error_response(code, message, status):
    return jsonify({"error": {"code": code, "message": message}}), status


class APIError(Exception):
    def __init__(self, code, message, status=400, *, headers=None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.headers = headers or {}


def handle_api_error(error):
    response, status = error_response(error.code, str(error), error.status)
    response.headers.update(error.headers)
    return response, status


def handle_arxiv_error(error):
    response, status = error_response(error.code, str(error), error.status_code)
    if error.retry_after is not None:
        response.headers["Retry-After"] = error.retry_after
    return response, status


def handle_http_error(error):
    response, status = error_response(
        error.name.upper().replace(" ", "_"), error.description, error.code
    )
    for name, value in error.get_headers():
        if name.lower() not in {"content-type", "content-length"}:
            response.headers.add(name, value)
    return response, status
