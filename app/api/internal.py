import hmac
import logging
import shutil
import tempfile
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from starlette.background import BackgroundTask
from fastapi.responses import FileResponse
from fastapi.concurrency import run_in_threadpool
from redis.exceptions import RedisError

from app.config import settings
from app.services.media_intake import MediaIntakeError, enqueue_media
from app.services.job_context_store import get_job_context
from app.services.storage_service import download_generated_media

logger = logging.getLogger(__name__)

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


def _public_outputs(job_id: str, output_objects: list[str] | None) -> list[dict]:
    """Expose output metadata without leaking private Storage object keys."""
    outputs = []
    mime_by_suffix = {
        ".webp": ("sticker", "image/webp"),
        ".ogg": ("audio", "audio/ogg"),
    }

    for object_key in output_objects or []:
        if not isinstance(object_key, str):
            raise ValueError("Invalid job output metadata.")

        parts = PurePosixPath(object_key).parts
        if (
            len(parts) != 3
            or parts[0] != "generated"
            or parts[1] != job_id
            or any(part in {"", ".", ".."} for part in parts)
            or "\\" in object_key
        ):
            raise ValueError("Invalid job output metadata.")

        filename = parts[2]
        suffix = PurePosixPath(filename).suffix.lower()
        kind, mime_type = mime_by_suffix.get(suffix, ("file", "application/octet-stream"))
        output_id = PurePosixPath(filename).stem
        outputs.append({
            "id": output_id,
            "kind": kind,
            "mime_type": mime_type,
            "filename": filename,
        })

    return outputs


@router.get("/jobs/{job_id}")
def get_internal_job(
    job_id: str,
    authorization: str | None = Header(default=None),
):
    """Return a sanitized snapshot of a job persisted by the Python backend."""
    _authorize(authorization)

    try:
        context = get_job_context(job_id)
    except (RedisError, ValueError):
        logger.exception("Could not read job context for %s", job_id)
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar o estado do processamento.",
        ) from None
    except Exception:
        logger.exception("Unexpected error while reading job context for %s", job_id)
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar o estado do processamento.",
        ) from None

    if context is None:
        raise HTTPException(status_code=404, detail="Job não encontrado ou expirado.")

    try:
        outputs = _public_outputs(job_id, context.get("output_objects", []))
    except (TypeError, ValueError):
        logger.exception("Invalid output metadata for job %s", job_id)
        raise HTTPException(
            status_code=503,
            detail="Os metadados do processamento estão indisponíveis.",
        ) from None

    return {
        "job_id": context["job_id"],
        "status": context["status"],
        "media_type": context["media_type"],
        "command": context["command"],
        "origin": {
            "chat_id": context["chat_id"],
            "sender_id": context["sender_id"],
            "message_id": context["message_id"],
        },
        "outputs": outputs,
    }


@router.get("/jobs/{job_id}/outputs/{output_id}")
def download_internal_job_output(
    job_id: str,
    output_id: str,
    authorization: str | None = Header(default=None),
):
    """Download one generated output after verifying it belongs to a completed job."""
    _authorize(authorization)

    try:
        context = get_job_context(job_id)
    except Exception:
        logger.exception("Could not read job context for output download %s", job_id)
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os metadados do processamento.",
        ) from None

    if context is None:
        raise HTTPException(status_code=404, detail="Job não encontrado ou expirado.")
    if context.get("status") != "completed":
        raise HTTPException(status_code=409, detail="O processamento ainda não foi concluído.")

    try:
        outputs = _public_outputs(job_id, context.get("output_objects", []))
    except (TypeError, ValueError):
        logger.exception("Invalid output metadata for job %s", job_id)
        raise HTTPException(status_code=503, detail="Os metadados da saída estão inválidos.") from None

    output = next((item for item in outputs if item["id"] == output_id), None)
    if output is None:
        raise HTTPException(status_code=404, detail="Saída não encontrada para este job.")

    temp_dir = tempfile.mkdtemp(prefix="pysticker-output-")
    destination = Path(temp_dir) / output["filename"]
    try:
        download_generated_media(job_id, output_id, destination)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        logger.exception("Could not download generated output %s for job %s", output_id, job_id)
        raise HTTPException(status_code=503, detail="Não foi possível recuperar a saída gerada.") from None

    return FileResponse(
        path=destination,
        media_type=output["mime_type"],
        filename=output["filename"],
        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
    )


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
