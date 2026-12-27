from typing import Annotated

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Voice

router = APIRouter(prefix="/voice", tags=["voice"])


class CallOffer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sdp: Annotated[str, Field(min_length=1, max_length=100_000)]


class CallAnswer(BaseModel):
    sdp: str


@router.post("/calls", status_code=status.HTTP_201_CREATED)
async def start_call(offer: CallOffer, voice: Voice) -> CallAnswer:
    call = await voice.start_call(offer.sdp)
    return CallAnswer(sdp=call.answer_sdp)
