import hashlib
import hmac
import logging
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app.commands.parser import (
    CommandParseError, HELP_TEXT, MakeCommand, parse_command,
)
from app.config import settings
from app.integrations.whatsapp import WhatsAppClient
from app.services.media_pipeline import process_media
from app.utils.storage import ensure_storage, safe_path

router = APIRouter()
logger = logging.getLogger(__name__)
ensure_storage()

# Prototype cache for media replies. Use Redis/database in multi-worker deployments.
PENDING_MEDIA: dict[str, tuple[str, str, Path, float]] = {}
PENDING_TTL_SECONDS = 10 * 60

FEEDBACK_MESSAGES = {
    "received": "Mídia recebida. Vou preparar sua figurinha.",
    "processing": "Processando sua mídia. Isso pode levar alguns instantes.",
    "completed": "Figurinha criada e enviada com sucesso.",
    "failed": "Não foi possível processar sua mídia. Verifique o arquivo e tente novamente.",
}


def _valid_signature(raw_body: bytes, signature: str) -> bool:
    if not settings.whatsapp_app_secret:
        return True  # Configure APP_SECRET in production.
    expected = "sha256=" + hmac.new(
        settings.whatsapp_app_secret.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def _remember_media(message_id: str, sender: str, media_type: str, path: Path) -> None:
    now = time.monotonic()
    expired = [
        key for key, value in PENDING_MEDIA.items()
        if now - value[3] > PENDING_TTL_SECONDS
    ]
    for key in expired:
        PENDING_MEDIA.pop(key, None)
    PENDING_MEDIA[message_id] = (sender, media_type, path, now)


async def _notify(client: WhatsAppClient, sender: str, status: str) -> None:
    """Send user-facing progress without allowing a notification error to stop processing."""
    try:
        await client.send_text(sender, FEEDBACK_MESSAGES[status])
    except Exception:
        logger.exception("Could not send processing feedback: %s", status)


async def _run_command(client: WhatsAppClient, sender: str, media_type: str,
                       path: Path, command: MakeCommand) -> None:
    await _notify(client, sender, "received")
    await _notify(client, sender, "processing")
    try:
        result = process_media(
            path, media_type,
            silent=command.silent,
            clean=command.remove_background,
        )
        await client.send_sticker(sender, result.sticker_path)
        if result.audio_path:
            await client.send_audio(sender, result.audio_path)
    except Exception:
        logger.exception("Could not create or send sticker")
        await _notify(client, sender, "failed")
        return

    await _notify(client, sender, "completed")


@router.get("/webhook")
async def verify_webhook(request: Request):
    params = request.query_params
    if (
        params.get("hub.mode") == "subscribe"
        and params.get("hub.verify_token") == settings.whatsapp_verify_token
    ):
        return PlainTextResponse(params.get("hub.challenge", ""))
    raise HTTPException(status_code=403, detail="Webhook verification failed")


@router.post("/webhook")
async def receive_webhook(request: Request):
    raw = await request.body()
    if not _valid_signature(raw, request.headers.get("X-Hub-Signature-256", "")):
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON") from exc

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for message in value.get("messages", []):
                try:
                    await _handle_message(message)
                except Exception:
                    logger.exception("Could not process WhatsApp message")
    return {"status": "received"}


async def _handle_message(message: dict):
    sender = message.get("from")
    if not sender:
        return
    client = WhatsAppClient()
    message_type = message.get("type")

    if message_type == "text":
        body = message.get("text", {}).get("body", "")
        try:
            command = parse_command(body)
        except CommandParseError as exc:
            await client.send_text(sender, str(exc))
            return
        if command == "help":
            await client.send_text(sender, HELP_TEXT)
            return
        if not isinstance(command, MakeCommand):
            await client.send_text(sender, "Use .help para ver os comandos disponíveis.")
            return

        context_id = message.get("context", {}).get("id")
        cached = PENDING_MEDIA.get(context_id) if context_id else None
        if not cached:
            await client.send_text(
                sender,
                "Não encontrei a mídia respondida. Envie uma imagem ou vídeo e use o comando na legenda, ou responda à mídia em até 10 minutos.",
            )
            return
        cached_sender, media_type, path, created_at = cached
        if cached_sender != sender or time.monotonic() - created_at > PENDING_TTL_SECONDS or not path.exists():
            PENDING_MEDIA.pop(context_id, None)
            await client.send_text(sender, "Essa mídia expirou. Envie-a novamente.")
            return
        await _run_command(client, sender, media_type, path, command)
        return

    if message_type not in {"image", "video"}:
        await client.send_text(sender, "Formato não suportado. Envie uma imagem ou vídeo.")
        return

    media = message.get(message_type, {})
    media_id = media.get("id")
    if not media_id:
        return
    source = await client.download_media(media_id)
    if len(source) > settings.max_upload_mb * 1024 * 1024:
        await client.send_text(sender, f"Arquivo excede o limite de {settings.max_upload_mb} MB.")
        return

    input_path = safe_path("uploads", f"{media_id}.bin")
    input_path.write_bytes(source)
    _remember_media(message.get("id", media_id), sender, message_type, input_path)

    caption = media.get("caption", "")
    try:
        command = parse_command(caption)
    except CommandParseError as exc:
        await client.send_text(sender, str(exc))
        return
    if command == "help":
        await client.send_text(sender, HELP_TEXT)
    elif isinstance(command, MakeCommand):
        await _run_command(client, sender, message_type, input_path, command)
    else:
        await client.send_text(
            sender,
            "Mídia recebida. Responda a esta mensagem com .make, .make silent, .make sound ou .make clean (somente imagem).",
        )
