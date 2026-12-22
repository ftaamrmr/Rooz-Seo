from fastapi import APIRouter

from app.api.routes import (
    accounts,
    items,
    login,
    platform_admin,
    private,
    salla_demo,
    users,
    utils,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(items.router)
api_router.include_router(accounts.router)
api_router.include_router(platform_admin.router)
api_router.include_router(salla_demo.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
