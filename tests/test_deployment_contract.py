"""Guards the parts of the Vercel contract that are checkable locally.

Vercel resolves the application from `tool.vercel.entrypoint` in pyproject.toml.
That string and the module it names can drift apart with nothing failing — the
whole suite stays green while every deployed route 404s.
"""

import tomllib
import json
from importlib import import_module
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import app

ROOT = Path(__file__).resolve().parents[1]


def test_configured_entrypoint_resolves_to_the_application():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    module_path, _, attribute = config["tool"]["vercel"]["entrypoint"].partition(":")

    assert getattr(import_module(module_path), attribute) is app


def test_api_routes_are_not_swallowed_by_the_frontend_mount():
    # app.frontend() mounts at "/". If the API prefix or route ordering
    # regressed, this would return the SPA's HTML instead of JSON.
    response = TestClient(app).get("/api/health")

    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"status": "ok"}


def test_vercel_config_does_not_override_framework_entrypoint_as_file_function():
    config = json.loads((ROOT / "vercel.json").read_text())

    assert "functions" not in config
