"""Small, side-effect-free environment parsing helpers used by settings."""

from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured


LOCAL_SECRET_KEY = "local-development-only-insecure-key"


def split_csv(value):
    """Return non-empty trimmed comma-separated values."""
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def debug_from_env(value):
    """Parse DJANGO_DEBUG without treating arbitrary strings as true."""
    if value is None:
        return False
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off", ""}:
        return False
    raise ImproperlyConfigured("DJANGO_DEBUG must be a boolean value.")


def secret_key_from_env(value, *, debug):
    """Require a real signing key in production; use a documented local key in dev."""
    if (
        value
        and value.strip()
        and value != "replace-with-a-local-development-secret"
        and (debug or value != LOCAL_SECRET_KEY)
    ):
        return value
    if debug:
        return LOCAL_SECRET_KEY
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is false.")


def allowed_hosts_from_env(value, *, debug):
    hosts = split_csv(value)
    if hosts:
        if "*" in hosts and not debug:
            raise ImproperlyConfigured("Wildcard DJANGO_ALLOWED_HOSTS is not allowed in production.")
        return hosts
    if debug:
        return ["localhost", "127.0.0.1"]
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must be set when DJANGO_DEBUG is false.")


def cors_origins_from_env(value, *, debug):
    origins = split_csv(value)
    if origins:
        if "*" in origins:
            raise ImproperlyConfigured("CORS_ALLOWED_ORIGINS must list explicit origins; wildcards are not allowed.")
        return origins
    if debug:
        return ["http://localhost:5173"]
    raise ImproperlyConfigured("CORS_ALLOWED_ORIGINS must be set when DJANGO_DEBUG is false.")


def database_from_env(database_url, *, debug, base_dir):
    """Use DATABASE_URL for PostgreSQL; allow SQLite only in development."""
    if not database_url or not database_url.strip():
        if debug:
            return {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": Path(base_dir) / "development.sqlite3",
            }
        raise ImproperlyConfigured("DATABASE_URL must be set when DJANGO_DEBUG is false.")

    try:
        config = dj_database_url.parse(
            database_url,
            conn_max_age=600,
            ssl_require=not debug,
        )
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured("DATABASE_URL is invalid.") from exc
    if config["ENGINE"] != "django.db.backends.postgresql" and not (
        debug and config["ENGINE"] == "django.db.backends.sqlite3"
    ):
        raise ImproperlyConfigured("DATABASE_URL must use PostgreSQL outside development.")
    return config
