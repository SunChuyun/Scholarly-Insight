"""Verify Firebase identity and read it from the Authorization header."""

import os
from dataclasses import dataclass
from threading import Lock
from uuid import uuid4

import firebase_admin
from firebase_admin import auth
from firebase_admin.exceptions import FirebaseError
from flask import current_app, request
from google.auth.exceptions import GoogleAuthError

from backend.api.errors import APIError


@dataclass(frozen=True)
class Identity:
    uid: str
    display_name: str
    email: str | None = None
    email_verified: bool = False


class FirebaseVerifier:
    def __init__(self, project_id, emulator_host):
        self.project_id = project_id
        self.emulator_host = emulator_host
        self._app = None
        self._lock = Lock()

    def __call__(self, token):
        if not self.project_id:
            raise APIError("AUTH_UNAVAILABLE", "Account sign-in has not been configured.", 503)
        if os.environ.get("FIREBASE_AUTH_EMULATOR_HOST") != self.emulator_host:
            raise APIError("AUTH_UNAVAILABLE", "The authentication configuration changed.", 503)
        try:
            with self._lock:
                if self._app is None:
                    self._app = firebase_admin.initialize_app(
                        options={"projectId": self.project_id, "httpTimeout": 5},
                        name=f"scholarly-{uuid4().hex}",
                    )
                app = self._app
            claims = auth.verify_id_token(token, app=app, check_revoked=True)
        except (
            auth.InvalidIdTokenError,
            auth.UserDisabledError,
            auth.UserNotFoundError,
            ValueError,
        ):
            raise _unauthorized() from None
        except (FirebaseError, GoogleAuthError) as exc:
            current_app.logger.warning("Firebase verification unavailable: %s", type(exc).__name__)
            raise APIError(
                "AUTH_UNAVAILABLE", "Account sign-in is temporarily unavailable.", 503
            ) from exc
        display_name = " ".join(str(claims.get("name") or "").replace("\x00", "").split())[:80]
        return Identity(
            claims["uid"],
            display_name or "Reader",
            claims.get("email"),
            claims.get("email_verified") is True,
        )


def request_identity(*, optional=False):
    header = request.headers.get("Authorization")
    if header is None and optional:
        return None
    parts = header.split() if header and len(header) <= 8192 else []
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise _unauthorized()
    return current_app.extensions["identity_verifier"](parts[1])


def _unauthorized():
    return APIError(
        "UNAUTHENTICATED",
        "Provide a valid Firebase ID token.",
        401,
        headers={"WWW-Authenticate": "Bearer"},
    )
