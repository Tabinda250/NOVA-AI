from typing import Literal

from pydantic import BaseModel, Field

VoiceName = Literal["alloy", "echo", "fable", "onyx", "nova", "shimmer"]


class SynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4096)
    voice: VoiceName | None = None


class TranscribeResponse(BaseModel):
    text: str
