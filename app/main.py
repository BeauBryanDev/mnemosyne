
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import health, memories
from app.application.usecases.memory_usecases import MemoryUseCases
from app.bootstrap import build_use_cases
from app.core.config import get_settings
from app.domain.models.errors import MemoryNotFoundError

LOCAL_HOSTS = ["127.0.0.1", "localhost"]


def create_app(use_cases: MemoryUseCases | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.use_cases = use_cases or build_use_cases(get_settings())
        yield

    app = FastAPI(title="Mnemosyne", lifespan=lifespan)
    # There is no login, so requests that reach us through another domain name
    # (DNS rebinding) are rejected. CORS stays disabled for the same reason.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    app.include_router(health.router, prefix="/api")
    app.include_router(memories.router, prefix="/api")

    @app.exception_handler(MemoryNotFoundError)
    async def memory_not_found(
        request: Request, error: MemoryNotFoundError
    ) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404)

    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=get_settings().web_port, access_log=False)
