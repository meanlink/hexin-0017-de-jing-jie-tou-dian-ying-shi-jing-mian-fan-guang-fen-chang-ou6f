from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.call_input import Sheet
from domain.call_sheets import get_sheet, sign, cancel

router = APIRouter(prefix="/call-sheets", tags=["外景通告"])


@router.post("")
def sign_sheet(body: Sheet, user=Depends(allow("admin"))):
    with transaction() as conn:
        return sign(conn, body, user["id"])


@router.get("/{sheet_id}")
def detail(sheet_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return get_sheet(conn, sheet_id)


@router.post("/{sheet_id}/cancel")
def cancel_sheet(sheet_id: int, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return cancel(conn, sheet_id)


@router.get("/{sheet_id}/dispatch")
def dispatch(sheet_id: int, _user=Depends(allow())):
    with transaction() as conn:
        result = get_sheet(conn, sheet_id)
        if result["sheet"]["cancelled_at"] is not None:
            raise DomainError(409, "A revoked call sheet cannot be dispatched")
        return result
