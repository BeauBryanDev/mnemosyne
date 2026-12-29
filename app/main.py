
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import health, memories, notes, voice
from app.api.web import WEB_DIST, mount_web_app
from app.application.usecases.memory_usecases import MemoryUseCases
from app.application.usecases.note_usecases import NoteUseCases
from app.bootstrap import Core, build_core, build_voice
from app.core.config import get_settings
from app.domain.models.errors import (
    MemoryNotFoundError,
    NotesError,
    VoiceUnavailableError,
)
from app.domain.ports.voice_gateway import VoiceGateway

LOCAL_HOSTS = ["127.0.0.1", "localhost"]


def create_app(
    use_cases: MemoryUseCases | None = None,
    voice_gateway: VoiceGateway | None = None,
    web_dist: Path = WEB_DIST,
    note_use_cases: NoteUseCases | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if use_cases is None:
            settings = get_settings()
            core = build_core(settings)
            app.state.voice = build_voice(settings, core)
        else:
            core = Core(use_cases, note_use_cases)
            app.state.voice = voice_gateway
        app.state.use_cases = core.memories
        app.state.notes = core.notes
        yield
        if app.state.voice is not None:
            await app.state.voice.close()

    app = FastAPI(title="Mnemosyne", lifespan=lifespan)
    # There is no login, so requests that reach us through another domain name
    # (DNS rebinding) are rejected. CORS stays disabled for the same reason.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    app.include_router(health.router, prefix="/api")
    app.include_router(memories.router, prefix="/api")
    app.include_router(notes.router, prefix="/api")
    app.include_router(voice.router, prefix="/api")
    mount_web_app(app, web_dist)

    @app.middleware("http")
    async def protect_pages(request: Request, call_next):
        response = await call_next(request)
        # No other site may show Mnemosyne in a frame and steal a click on Delete.
        response.headers["X-Frame-Options"] = "DENY"
        # Always check for a newer build instead of reusing an old page.
        response.headers.setdefault("Cache-Control", "no-cache")
        return response

    @app.exception_handler(MemoryNotFoundError)
    async def memory_not_found(
        request: Request, 
        error: MemoryNotFoundError
    ) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(NotesError)
    async def notes_problem(request: Request, error: NotesError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=422)

    @app.exception_handler(VoiceUnavailableError)
    async def voice_unavailable(
        request: Request, error: VoiceUnavailableError
    ) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=503)

    return app


app = create_app()


if __name__ == "__main__":
    
    uvicorn.run(app, host="127.0.0.1", port=get_settings().web_port, access_log=False)
