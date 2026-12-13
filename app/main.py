from fastapi import FastAPI

from app.api.whatsapp_webhook import router as whatsapp_router
from app.api.internal import router as internal_router
from app.config import settings


def create_app() -> FastAPI:
    application = FastAPI(title="PySticker Bot", version="0.2.0")
    application.include_router(whatsapp_router)
    application.include_router(internal_router)

    # Explicit opt-in: the development upload endpoint is absent by default
    # and must never be enabled in a production deployment.
    if settings.enable_dev_routes:
        from app.api.dev import router as dev_router

        application.include_router(dev_router)

    @application.get("/health")
    async def health():
        return {"status": "ok", "service": "pysticker-bot", "version": "0.2.0"}

    return application


app = create_app()
