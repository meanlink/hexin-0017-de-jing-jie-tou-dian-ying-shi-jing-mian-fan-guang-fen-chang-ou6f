from pydantic import BaseModel, Field


class Cue(BaseModel):
    take_id: int = Field(ge=1)
    start_minute: int = Field(ge=0, le=1439)


class Sheet(BaseModel):
    survey_id: int = Field(ge=1)
    cluster: int = Field(ge=1)
    unit: str = Field(min_length=2, max_length=80)
    cues: list[Cue] = Field(min_length=2, max_length=18)
