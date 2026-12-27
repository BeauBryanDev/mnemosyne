import pytest
from fastapi.testclient import TestClient

from app.application.usecases.memory_usecases import MemoryUseCases
from app.main import create_app


def make_client(dist):
    app = create_app(MemoryUseCases(None, None), web_dist=dist)
    return TestClient(app, base_url="http://127.0.0.1:8000")


@pytest.fixture
def dist(tmp_path):
    (tmp_path / "index.html").write_text("<title>Mnemosyne</title>")
    return tmp_path


def test_serves_web_app_and_api_from_one_process(dist):
    with make_client(dist) as client:
        page = client.get("/")
        assert "Mnemosyne" in page.text
        assert page.headers["x-frame-options"] == "DENY"
        assert client.get("/api/health").json() == {"status": "ok"}
        assert client.get("/docs").status_code == 200


def test_never_serves_files_outside_the_build(dist):
    (dist.parent / "secret.txt").write_text("private")
    with make_client(dist) as client:
        assert client.get("/%2e%2e/secret.txt").status_code == 404
        assert client.get("/.env").status_code == 404


def test_missing_build_explains_what_to_run(tmp_path):
    with make_client(tmp_path) as client:
        page = client.get("/")
        assert page.status_code == 503
        assert "npm run build" in page.text
        assert client.get("/api/health").status_code == 200
