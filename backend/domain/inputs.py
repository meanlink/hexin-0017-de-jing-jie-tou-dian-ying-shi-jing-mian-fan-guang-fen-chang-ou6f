from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

Code = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{1,29}$")]
Axis = Literal["upstreet", "downstreet", "crossstreet"]
Normalized = Annotated[float, Field(ge=0, le=1)]


class Shot(BaseModel):
    code: Code
    shoot_day: date
    camera_axis: Axis
    description: str = Field(min_length=2, max_length=120)
    estimated_minutes: int = Field(ge=1, le=120)


class Window(BaseModel):
    earliest: int = Field(ge=0, le=1439)
    clear_by: int = Field(ge=1, le=1440)

    @model_validator(mode="after")
    def usable(self):
        if self.clear_by <= self.earliest:
            raise ValueError("Clear time must follow site access")
        return self


class Ground(Window):
    code: Code
    landmark: str = Field(min_length=2, max_length=120)


class Take(BaseModel):
    shot: Code
    ground: Code
    meter_tag: str = Field(min_length=2, max_length=40)
    pitch: float = Field(ge=0, le=90)
    highlight: Normalized
    ripple: Normalized
    warm_ratio: Normalized
