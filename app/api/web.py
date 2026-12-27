"""Serves the compiled web app, so one process is enough to use Mnemosyne."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import PROJECT_ROOT

WEB_DIST = PROJECT_ROOT / "frontend" / "dist"

NOT_BUILT = """\
The web app is not built yet. From the repository root, run:

  cd frontend
  npm install
  npm run build

Then restart the server.
"""


def mount_web_app(app: FastAPI, dist: Path) -> None:
    """Call it after adding the API routes: this takes every remaining path."""
    if (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
        return

    @app.get("/", include_in_schema=False)
    def web_app_not_built() -> PlainTextResponse:
        return PlainTextResponse(NOT_BUILT, status_code=503)
