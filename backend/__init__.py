"""Create and configure the Scholarly Insight Flask application."""

import click
from flask import Flask, request
from flask_cors import CORS
from sqlalchemy.exc import OperationalError, TimeoutError
from werkzeug.exceptions import HTTPException

from backend.api.alerts import alerts
from backend.api.discussions import discussions
from backend.api.engagement import engagement
from backend.api.errors import (
    APIError,
    error_response,
    handle_api_error,
    handle_arxiv_error,
    handle_http_error,
)
from backend.api.routes import api as api_blueprint
from backend.api.workspace import workspace
from backend.auth import FirebaseVerifier
from backend.clients.arxiv import ArxivError
from backend.config import configure
from backend.jobs.subscriptions import SubscriptionChecks
from backend.persistence.database import Database
from backend.services.discovery import Discovery


def create_app(config=None):
    """Build the API and initialize shared dependencies without network requests."""
    app = Flask(__name__, static_folder=None)
    configure(app, config)
    app.json.sort_keys = False

    database = Database(app.config["DATABASE_URL"])
    discovery = Discovery(
        capacity=app.config["CACHE_CAPACITY"],
        ttl=app.config["CACHE_TTL"],
        timeout=app.config["SEARCH_TIMEOUT"],
        pending_limit=app.config["SEARCH_PENDING_LIMIT"],
        waiter_limit=app.config["SEARCH_WAITER_LIMIT"],
        logger=app.logger,
    )
    app.extensions.update(
        database=database,
        discovery=discovery,
        identity_verifier=app.config.get("IDENTITY_VERIFIER")
        or FirebaseVerifier(
            app.config["FIREBASE_PROJECT_ID"], app.config["FIREBASE_EMULATOR_HOST"]
        ),
        subscription_checks=SubscriptionChecks(database, discovery, app.logger),
    )

    CORS(
        app,
        resources={
            r"/api/.*": {
                "origins": app.config["CORS_ORIGINS"],
                "methods": ["GET", "HEAD", "PUT", "POST", "PATCH", "DELETE", "OPTIONS"],
                "allow_headers": ["Authorization", "Content-Type"],
                "expose_headers": ["Retry-After"],
            }
        },
    )
    for blueprint in (api_blueprint, workspace, alerts, discussions, engagement):
        app.register_blueprint(blueprint)
    app.register_error_handler(APIError, handle_api_error)
    app.register_error_handler(ArxivError, handle_arxiv_error)
    app.register_error_handler(HTTPException, handle_http_error)

    @app.errorhandler(OperationalError)
    @app.errorhandler(TimeoutError)
    def database_error(error):
        app.logger.warning("Database operation unavailable: %s", type(error).__name__)
        return error_response(
            "DATABASE_UNAVAILABLE", "The application database is unavailable.", 503
        )

    @app.after_request
    def protect_api_responses(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.cli.command("init-db")
    def init_database():
        """Apply any pending database migrations."""
        database.initialize()
        click.echo("Database schema is current.")

    return app
