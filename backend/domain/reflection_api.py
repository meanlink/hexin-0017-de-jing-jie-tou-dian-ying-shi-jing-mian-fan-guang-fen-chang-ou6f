from datetime import date

from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain.inputs import Take
from domain.reflections import day_takes, record

router = APIRouter(prefix="/reflection-takes", tags=["反光测次"])


@router.post("")
def add_take(body: Take, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return record(conn, body)


@router.get("")
def list_takes(day: date, limit: int = Query(24, ge=1, le=150), _user=Depends(allow())):
    with transaction() as conn:
        return {"day": day, "takes": day_takes(conn, day, limit=limit)}
