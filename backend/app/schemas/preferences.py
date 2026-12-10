from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


ThemeMode = Literal["dark", "light"]
ResponseStyle = Literal["balanced", "concise", "detailed", "technical"]
VoiceName = Literal["alloy", "echo", "fable", "onyx", "nova", "shimmer"]


class UserPreferencesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    theme: ThemeMode
    default_model: str
    system_instructions: str
    temperature: float
    response_style: ResponseStyle
    voice_name: VoiceName
    auto_speak: bool


class UserPreferencesUpdate(BaseModel):
    theme: ThemeMode | None = None
    default_model: str | None = Field(default=None, min_length=1, max_length=64)
    system_instructions: str | None = Field(default=None, max_length=4000)
    temperature: float | None = Field(default=None, ge=0.0, le=1.0)
    response_style: ResponseStyle | None = None
    voice_name: VoiceName | None = None
    auto_speak: bool | None = None
