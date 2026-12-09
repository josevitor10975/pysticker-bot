import hashlib
import hmac
import logging
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse

from app.commands.parser import CommandParseError, HELP_TEXT, MakeCommand, parse_command
from app.config import settings
from app.integrations.whatsapp import WhatsAppClient
from app.services.media_pipeline import process_media
from app.services.storage_service import (
    cleanup_job_files, download_incoming_media,
    upload_generated_media, upload_incoming_media,
)

router = APIRouter()
logger = logging.getLogger(__name__)
PENDING_MEDIA: dict[str, tuple[str, str, str, str, float]] = {}
PENDING_TTL_SECONDS = 10 * 60

FEEDBACK_MESSAGES = {
    "received": "Mídia recebida. Vou preparar sua figurinha.",
    "processing": "Processando sua mídia. Isso pode levar alguns instantes.",
    "completed": "Figurinha criada e enviada com sucesso.",
    "failed": "Não foi possível processar sua mídia. Verifique o arquivo e tente novamente.",
}

def _valid_signature(raw_body: bytes, signature: str) -> bool:
    if not settings.whatsapp_app_secret:
        return True
    expected = "sha256=" + hmac.new(settings.whatsapp_app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")

def _remember_media(message_id: str, sender: str, media_type: str, object_path: str, job_id: str) -> None:
    now = time.monotonic()
    for key, value in list(PENDING_MEDIA.items()):
        if now - value[4] > PENDING_TTL_SECONDS:
            PENDING_MEDIA.pop(key, None)
    PENDING_MEDIA[message_id] = (sender, media_type, object_path, job_id, now)

async def _notify(client: WhatsAppClient, sender: str, status: str) -> None:
    try:
        await client.send_text(sender, FEEDBACK_MESSAGES[status])
    except Exception:
        logger.exception("Could not send processing feedback: %s", status)

async def _run_command(client: WhatsAppClient, sender: str, media_type: str, object_path: str, job_id: str, command: MakeCommand) -> None:
    await _notify(client, sender, "received")
    await _notify(client, sender, "processing")
    generated_paths: list[str] = []
    try:
        with tempfile.TemporaryDirectory(prefix=f"pysticker-{job_id[:8]}-") as temp_dir:
            source_path = Path(temp_dir) / "source.bin"
            await run_in_threadpool(download_incoming_media, object_path, source_path)
            result = await run_in_threadpool(process_media, source_path, media_type, silent=command.silent, clean=command.remove_background)
            sticker_object = await run_in_threadpool(upload_generated_media, result.sticker_path, job_id, "sticker")
            generated_paths.append(sticker_object)
            if result.audio_path:
                audio_object = await run_in_threadpool(upload_generated_media, result.audio_path, job_id, "audio")
                generated_paths.append(audio_object)
            await client.send_sticker(sender, result.sticker_path)
            if result.audio_path:
                await client.send_audio(sender, result.audio_path)
        await _notify(client, sender, "completed")
    except Exception:
        logger.exception("Could not create, store or send sticker")
        await _notify(client, sender, "failed")
    finally:
        try:
            await run_in_threadpool(cleanup_job_files, [object_path, *generated_paths])
        except Exception:
            logger.exception("Could not clean up Supabase objects for job %s", job_id)

@router.get("/webhook")
async def verify_webhook(request: Request):
    params = request.query_params
    if params.get("hub.mode") == "subscribe" and params.get("hub.verify_token") == settings.whatsapp_verify_token:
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
            for message in change.get("value", {}).get("messages", []):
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
            await client.send_text(sender, "Não encontrei a mídia respondida. Envie uma imagem ou vídeo e use o comando na legenda, ou responda à mídia em até 10 minutos.")
            return
        cached_sender, media_type, object_path, job_id, created_at = cached
        if cached_sender != sender or time.monotonic() - created_at > PENDING_TTL_SECONDS:
            PENDING_MEDIA.pop(context_id, None)
            await client.send_text(sender, "Essa mídia expirou. Envie-a novamente.")
            return
        PENDING_MEDIA.pop(context_id, None)
        await _run_command(client, sender, media_type, object_path, job_id, command)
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
    job_id = uuid4().hex
    message_id = message.get("id", media_id)
    with tempfile.TemporaryDirectory(prefix="pysticker-upload-") as temp_dir:
        local_source = Path(temp_dir) / "source.bin"
        local_source.write_bytes(source)
        object_path = await run_in_threadpool(upload_incoming_media, local_source, job_id, media_id, content_type=media.get("mime_type"))
    _remember_media(message_id, sender, message_type, object_path, job_id)
    try:
        command = parse_command(media.get("caption", ""))
    except CommandParseError as exc:
        await client.send_text(sender, str(exc))
        return
    if command == "help":
        await client.send_text(sender, HELP_TEXT)
    elif isinstance(command, MakeCommand):
        PENDING_MEDIA.pop(message_id, None)
        await _run_command(client, sender, message_type, object_path, job_id, command)
    else:
        await client.send_text(sender, "Mídia recebida. Responda a esta mensagem com .make, .make silent, .make sound ou .make clean (somente imagem).")
