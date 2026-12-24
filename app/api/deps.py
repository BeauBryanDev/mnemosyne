from typing import Annotated

from fastapi import Depends, Request

from app.application.usecases.memory_usecases import MemoryUseCases


def get_use_cases(request: Request) -> MemoryUseCases:
    return request.app.state.use_cases


UseCases = Annotated[MemoryUseCases, Depends(get_use_cases)]
