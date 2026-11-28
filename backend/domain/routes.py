from fastapi import APIRouter

from domain import call_api, joint_api, location_api, reflection_api, survey_api

router = APIRouter()
for module in (location_api, reflection_api, survey_api, call_api, joint_api):
    router.include_router(module.router)
