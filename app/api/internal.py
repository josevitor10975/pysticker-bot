import hmac
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.config import settings
from app.services.media_intake import MediaIntakeError, enqueue_media

router = APIRouter(prefix="/internal/v1", tags=["internal"])


def _authorize(authorization: str | None) -> None:
    configured_token = settings.internal_api_token
    if not configured_token:
        raise HTTPException(
            status_code=503,
            detail="Autenticação interna não está configurada.",
        )

    scheme, separator, supplied_token = (authorization or "").partition(" ")
    if (
        not separator
        or scheme.lower() != "bearer"
        or not supplied_token
        or not hmac.compare_digest(supplied_token, configured_token)
    ):
        raise HTTPException(status_code=401, detail="Credencial inválida.")


@router.post("/media", status_code=202)
async def receive_internal_media(
    file: UploadFile = File(...),
    chat_id: str = Form(..., min_length=1),
    sender_id: str = Form(..., min_length=1),
    message_id: str = Form(..., min_length=1),
    command: str = Form(default=".make"),
    authorization: str | None = Header(default=None),
):
    """Receive media from the WhatsApp gateway and enqueue it for processing."""
    _authorize(authorization)

    metadata = (chat_id, sender_id, message_id)
    if any(not value.strip() for value in metadata):
        raise HTTPException(status_code=400, detail="Os identificadores do chat, remetente e mensagem são obrigatórios.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    filename = file.filename or ""
    suffix = Path(filename).suffix.lower()

    try:
        with tempfile.TemporaryDirectory(prefix="pysticker-internal-upload-") as temp_dir:
            uploaded_path = Path(temp_dir) / f"source{suffix}"
            total = 0

            with uploaded_path.open("wb") as destination:
                while chunk := await file.read(1024 * 1024):
                    total += len(chunk)
                    if total > max_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=f"Arquivo excede o limite de {settings.max_upload_mb} MB.",
                        )
                    destination.write(chunk)

            if total == 0:
                raise HTTPException(status_code=400, detail="O arquivo enviado está vazio.")

            try:
                result = await run_in_threadpool(
                    enqueue_media,
                    uploaded_path,
                    filename,
                    file.content_type or "",
                    command,
                    {
                        "chat_id": chat_id,
                        "sender_id": sender_id,
                        "message_id": message_id,
                    },
                )
            except MediaIntakeError as exc:
                raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

            return {
                "status": result["status"],
                "job_id": result["job_id"],
                "media_type": result["media_type"],
                "command": result["command"],
            }
    finally:
        await file.close()
