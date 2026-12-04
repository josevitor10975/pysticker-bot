import hashlib
import hmac
import logging
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from app.config import settings
from app.services.image_processor import create_sticker
from app.services.audio_processor import normalize_audio
from app.services.background_remover import remove_background
from app.integrations.whatsapp import WhatsAppClient
from app.utils.storage import ensure_storage, safe_path

router = APIRouter()
logger = logging.getLogger(__name__)
ensure_storage()

def _valid_signature(raw_body: bytes, signature: str) -> bool:
    if not settings.whatsapp_app_secret:
        return True  # Configure APP_SECRET in production.
    expected = "sha256=" + hmac.new(
        settings.whatsapp_app_secret.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature or "")

@router.get("/webhook")
async def verify_webhook(request: Request):
    params = request.query_params
    if (params.get("hub.mode") == "subscribe"
        and params.get("hub.verify_token") == settings.whatsapp_verify_token):
        return PlainTextResponse(params.get("hub.challenge", ""))
    raise HTTPException(status_code=403, detail="Webhook verification failed")

@router.post("/webhook")
async def receive_webhook(request: Request):
    raw = await request.body()
    if not _valid_signature(raw, request.headers.get("X-Hub-Signature-256", "")):
        raise HTTPException(status_code=401, detail="Invalid signature")

    payload = await request.json()
    # Acknowledge quickly; for a production deployment, enqueue media jobs.
    try:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for message in value.get("messages", []):
                    await _handle_message(message)
    except Exception:
        logger.exception("Could not process WhatsApp webhook event")
    return {"status": "received"}

async def _handle_message(message: dict):
    sender = message.get("from")
    if not sender:
        return
    client = WhatsAppClient()

    if message.get("type") == "text":
        text = message.get("text", {}).get("body", "").strip().lower()
        if text in {"/start", "oi", "olá", "ola", "ajuda", "/help"}:
            await client.send_text(sender,
                "Envie uma imagem para criar uma figurinha. "
                "Envie a legenda 'sem fundo' para tentar remover o fundo. "
                "Áudio pode ser enviado separadamente e será normalizado.")
        else:
            await client.send_text(sender, "Envie uma imagem para criar sua figurinha.")
        return

    if message.get("type") == "image":
        media_id = message["image"]["id"]
        source = await client.download_media(media_id)
        input_path = safe_path("uploads", f"{media_id}.bin")
        input_path.write_bytes(source)

        caption = message["image"].get("caption", "").lower()
        processed_path = input_path
        if "sem fundo" in caption and settings.enable_background_removal:
            processed_path = remove_background(input_path)

        sticker_path = create_sticker(processed_path)
        await client.send_sticker(sender, sticker_path)
        return

    if message.get("type") == "audio":
        media_id = message["audio"]["id"]
        source = await client.download_media(media_id)
        input_path = safe_path("uploads", f"{media_id}.audio")
        input_path.write_bytes(source)
        output_path = normalize_audio(input_path)
        await client.send_audio(sender, output_path)
        await client.send_text(sender,
            "Áudio processado. A associação de áudio à figurinha ainda não está "
            "disponível pela API pública de stickers de terceiros.")
        return

    await client.send_text(sender, "Formato ainda não suportado. Envie uma imagem ou áudio.")
