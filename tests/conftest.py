"""A real database and the app, either on one computer without a login or with sign-in."""

import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture
def settings(monkeypatch, tmp_path):
    if not URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path / "uploads"))
    yield monkeypatch
    with connect() as db:
        db.execute("TRUNCATE business, person CASCADE")


@pytest.fixture
def client(settings):
    settings.setenv("LOCAL_MODE", "1")
    settings.setenv("RETELL_API_KEY", "test")
    from fastapi.testclient import TestClient
    from voice_api import app

    with TestClient(app, base_url="http://127.0.0.1:3000") as client:
        yield client


def connect():
    import voice_store

    return voice_store.connect()
