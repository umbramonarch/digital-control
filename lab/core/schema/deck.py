from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class SlideSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    title: str
    feature: str
    config: dict[str, Any] = Field(default_factory=dict)


class DeckModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int
    title: str
    theme: str
    slides: list[SlideSpec] = Field(min_length=1)
