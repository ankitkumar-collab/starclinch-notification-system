from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase
from django.urls import reverse
from django.conf import settings

from config.environment import (
    allowed_hosts_from_env,
    cors_origins_from_env,
    database_from_env,
    debug_from_env,
    secret_key_from_env,
    split_csv,
)


class HealthEndpointTests(SimpleTestCase):
    def test_health_endpoint_returns_minimal_status(self):
        response = self.client.get(reverse("health-check"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertNotIn("secret", response.content.decode().lower())

    def test_health_endpoint_rejects_other_methods(self):
        response = self.client.post(reverse("health-check"))

        self.assertEqual(response.status_code, 405)


class EnvironmentConfigurationTests(SimpleTestCase):
    def test_boolean_parser_requires_known_values(self):
        self.assertTrue(debug_from_env(" YES "))
        self.assertFalse(debug_from_env("off"))
        with self.assertRaises(ImproperlyConfigured):
            debug_from_env("sometimes")

    def test_csv_parser_trims_and_skips_empty_values(self):
        self.assertEqual(split_csv(" https://app.example, ,http://localhost "), ["https://app.example", "http://localhost"])

    def test_development_defaults_are_local_and_safe(self):
        self.assertEqual(settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"], ["rest_framework.permissions.IsAuthenticated"])
        self.assertEqual(
            settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"],
            ["rest_framework.authentication.SessionAuthentication"],
        )
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertEqual(database_from_env("", debug=True, base_dir=Path("/tmp/project"))["ENGINE"], "django.db.backends.sqlite3")
        self.assertEqual(secret_key_from_env("", debug=True), "local-development-only-insecure-key")
        self.assertEqual(allowed_hosts_from_env("", debug=True), ["localhost", "127.0.0.1"])
        self.assertEqual(cors_origins_from_env("", debug=True), ["http://localhost:5173"])

    def test_production_requires_secret_database_hosts_and_cors(self):
        with self.assertRaises(ImproperlyConfigured):
            secret_key_from_env("", debug=False)
        with self.assertRaises(ImproperlyConfigured):
            secret_key_from_env("local-development-only-insecure-key", debug=False)
        with self.assertRaises(ImproperlyConfigured):
            database_from_env("", debug=False, base_dir=Path("/tmp/project"))
        with self.assertRaises(ImproperlyConfigured):
            allowed_hosts_from_env("", debug=False)
        with self.assertRaises(ImproperlyConfigured):
            cors_origins_from_env("", debug=False)

    def test_cors_requires_explicit_origins_without_wildcards(self):
        self.assertEqual(cors_origins_from_env("https://admin.example", debug=False), ["https://admin.example"])
        with self.assertRaises(ImproperlyConfigured):
            cors_origins_from_env("*", debug=False)

    def test_database_url_must_be_postgresql(self):
        with self.assertRaises(ImproperlyConfigured):
            database_from_env("sqlite:///db.sqlite3", debug=False, base_dir=Path("/tmp/project"))

    def test_development_accepts_an_explicit_temporary_sqlite_url(self):
        config = database_from_env("sqlite:////tmp/project.sqlite3", debug=True, base_dir=Path("/tmp/project"))
        self.assertEqual(config["ENGINE"], "django.db.backends.sqlite3")

    def test_production_postgresql_url_enables_ssl(self):
        config = database_from_env(
            "postgresql://user:password@db.example.test:5432/app",
            debug=False,
            base_dir=Path("/tmp/project"),
        )
        self.assertEqual(config["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(config["OPTIONS"]["sslmode"], "require")
