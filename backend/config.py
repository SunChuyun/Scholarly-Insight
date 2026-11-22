"""Environment settings shared by development and hosted deployments."""

from os import environ
from pathlib import Path


def configure(app, overrides):
    mode = environ.get("SCHOLARLY_ENV", "development")
    emulator = environ.get("FIREBASE_AUTH_EMULATOR_HOST")
    database_path = Path(app.instance_path) / "scholarly.sqlite3"
    app.config.from_mapping(
        SCHOLARLY_ENV=mode,
        HOST=environ.get("SCHOLARLY_HOST", "0.0.0.0" if mode == "production" else "127.0.0.1"),
        PORT=int(environ.get("PORT", "8000")),
        DATABASE_URL=environ.get("DATABASE_URL") or f"sqlite:///{database_path}",
        FIREBASE_PROJECT_ID=environ.get("FIREBASE_PROJECT_ID")
        or ("demo-scholarly-insight" if emulator else None),
        FIREBASE_EMULATOR_HOST=emulator,
        CORS_ORIGINS=[
            origin.strip()
            for origin in environ.get(
                "SCHOLARLY_CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173" if mode == "development" else "",
            ).split(",")
            if origin.strip()
        ],
        CACHE_CAPACITY=512,
        CACHE_TTL=86400,
        SEARCH_TIMEOUT=12,
        SEARCH_PENDING_LIMIT=3,
        SEARCH_WAITER_LIMIT=12,
        SERVER_THREADS=16,
        SUBSCRIPTION_POLL_SECONDS=60,
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    if overrides:
        app.config.update(overrides)
    config = app.config
    if config["SCHOLARLY_ENV"] not in {"development", "production"}:
        raise ValueError("SCHOLARLY_ENV must be development or production.")
    project = config["FIREBASE_PROJECT_ID"]
    if config["FIREBASE_EMULATOR_HOST"] and (
        config["SCHOLARLY_ENV"] != "development"
        or config["HOST"] not in {"127.0.0.1", "localhost", "::1"}
        or not project
        or not project.startswith("demo-")
    ):
        raise ValueError(
            "The Firebase emulator requires a loopback development server and a demo project."
        )
    if config["SCHOLARLY_ENV"] == "production" and (not project or project.startswith("demo-")):
        raise ValueError("Set FIREBASE_PROJECT_ID to a real Firebase project for production.")
    if config["SERVER_THREADS"] <= config["SEARCH_WAITER_LIMIT"]:
        raise ValueError(
            "SERVER_THREADS must leave capacity for requests outside the search queue."
        )
    if any(
        config[name] <= 0
        for name in (
            "CACHE_CAPACITY",
            "CACHE_TTL",
            "SEARCH_TIMEOUT",
            "SEARCH_PENDING_LIMIT",
            "SEARCH_WAITER_LIMIT",
            "SUBSCRIPTION_POLL_SECONDS",
        )
    ):
        raise ValueError("Cache, search, and scheduler settings must be positive.")
