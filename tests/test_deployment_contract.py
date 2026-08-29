"""Guards the parts of the Vercel contract that are checkable locally."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.index import app as api_app
from app import app as vercel_app
from backend.app import app

ROOT = Path(__file__).resolve().parents[1]


def test_root_app_shim_resolves_to_the_application():
    assert vercel_app is app


def test_api_entrypoint_resolves_to_the_application():
    assert api_app is app


def test_api_routes_are_not_swallowed_by_the_frontend_mount():
    # app.frontend() mounts at "/". If the API prefix or route ordering
    # regressed, this would return the SPA's HTML instead of JSON.
    response = TestClient(app).get("/api/health")

    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"status": "ok"}


def test_vercel_config_does_not_override_framework_entrypoint_as_file_function():
    config = json.loads((ROOT / "vercel.json").read_text())

    assert "functions" not in config


def test_vercel_static_output_matches_the_react_build_directory():
    config = json.loads((ROOT / "vercel.json").read_text())

    assert config["outputDirectory"] == "web/dist"


def test_vercel_routes_nested_api_paths_to_python_before_spa_fallback():
    config = json.loads((ROOT / "vercel.json").read_text())

    assert config["rewrites"] == [
        {"source": "/api/:path*", "destination": "/api/index.py"},
        {"source": "/(.*)", "destination": "/index.html"},
    ]
