from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import grounds, shots
from domain.inputs import Ground, Shot, Window

router = APIRouter(tags=["场地和镜头"])


@router.post("/shots")
def add_shot(body: Shot, _user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return shots.add(conn, body)


@router.get("/shots/{code}")
def shot_detail(code: str, _user=Depends(allow())):
    with transaction() as conn:
        return shots.shot(conn, code)


@router.post("/grounds")
def add_ground(body: Ground, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return grounds.add(conn, body)


@router.get("/grounds/{code}")
def ground_detail(code: str, _user=Depends(allow())):
    with transaction() as conn:
        return grounds.ground(conn, code)


@router.patch("/grounds/{code}/access")
def update_access(code: str, body: Window, _user=Depends(allow("admin"))):
    with transaction() as conn:
        return grounds.move(conn, code, body)
