from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, model_validator
from starlette.responses import JSONResponse

from core.access import allow
from core.db import transaction
from domain import joint_plans

router = APIRouter(prefix="/joint-plans", tags=["两队合排"])


class JointRequest(BaseModel):
    survey_id: int = Field(ge=1)
    units: list[str] = Field(min_length=2, max_length=2)
    cluster: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def usable_units(self):
        first, second = (unit.strip() for unit in self.units)
        if len(first) < 2 or len(second) < 2:
            raise ValueError("Unit names need at least two characters")
        if first == second:
            raise ValueError("Two distinct units are required")
        self.units = [first, second]
        return self


def _json(status, payload):
    # ``date`` values come straight from the database rows; reuse FastAPI's
    # encoder so both success and conflict bodies serialise the same way.
    return JSONResponse(status_code=status,
                        content=jsonable_encoder(payload))


@router.post("")
def plan(body: JointRequest, _user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return joint_plans.create(conn, body.survey_id, body.units, body.cluster)


@router.get("/{plan_id}")
def detail(plan_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return joint_plans.detail(conn, plan_id)


@router.post("/{plan_id}/confirm")
def confirm(plan_id: int, _body: dict | None = None, user=Depends(allow("admin"))):
    with transaction() as conn:
        status, payload = joint_plans.confirm(conn, plan_id, user["id"])
    return _json(status, payload)
