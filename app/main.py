from fastapi import FastAPI
from app.api.whatsapp_webhook import router as whatsapp_router

app = FastAPI(title="PySticker Bot", version="0.2.0")
app.include_router(whatsapp_router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "pysticker-bot", "version": "0.2.0"}
