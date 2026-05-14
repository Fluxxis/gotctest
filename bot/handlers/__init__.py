from aiogram import Router

from . import admin, buy, common, deals, disputes


def build_router() -> Router:
    root = Router()
    root.include_router(common.router)
    root.include_router(buy.router)
    root.include_router(deals.router)
    root.include_router(disputes.router)
    root.include_router(admin.router)
    return root
