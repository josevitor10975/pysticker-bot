import logging
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.commands.parser import CommandParseError, MakeCommand, parse_command
from app.config import settings
from app.services.storage_service import cleanup_job_files, upload_incoming_media
from app.tasks.media import process_image_task

router = APIRouter(prefix="/dev", tags=["development"])
logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
ALLOWED_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


@router.post("/test-media", status_code=202)
async def test_media(
    file: UploadFile = File(...),
    command: str = Form(default=".make"),
):
    """Validate and enqueue a development image job; processing happens in Celery."""
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Envie uma imagem JPEG, PNG, WebP ou GIF.")

    try:
        parsed_command = parse_command(command)
    except CommandParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not isinstance(parsed_command, MakeCommand):
        raise HTTPException(status_code=400, detail="Use .make ou .make clean.")
    if command.strip().lower() not in {".make", ".make clean"}:
        raise HTTPException(status_code=400, detail="Neste teste, use .make ou .make clean.")

    original_name = Path(file.filename or "upload.png").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_IMAGE_SUFFIXES:
        raise HTTPException(status_code=415, detail="Extensão de imagem não suportada.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    job_id = uuid4().hex
    media_id = uuid4().hex
    object_paths: list[str] = []

    try:
        with tempfile.TemporaryDirectory(prefix=f"pysticker-dev-{job_id[:8]}-") as temp_dir:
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

            incoming_object = await run_in_threadpool(
                upload_incoming_media,
                uploaded_path,
                job_id,
                media_id,
                content_type=content_type,
            )
            object_paths.append(incoming_object)

        # Publish only identifiers and the Storage path; media bytes never enter Redis.
        async_result = await run_in_threadpool(
            process_image_task.delay,
            job_id,
            incoming_object,
            clean=parsed_command.remove_background,
        )

        return {
            "status": "queued",
            "message": "Media accepted for processing",
            "job_id": job_id,
            "task_id": async_result.id,
            "input_object": incoming_object,
            "media_type": "image",
            "command": command.strip().lower(),
            "size_bytes": total,
            "storage_objects_preserved": True,
        }
    except HTTPException:
        if object_paths:
            try:
                await run_in_threadpool(cleanup_job_files, object_paths)
            except Exception:
                logger.exception("Could not clean up failed development job %s", job_id)
        raise
    except Exception as exc:
        if object_paths:
            try:
                await run_in_threadpool(cleanup_job_files, object_paths)
            except Exception:
                logger.exception("Could not clean up failed development job %s", job_id)
        logger.exception("Could not enqueue development media job %s", job_id)
        raise HTTPException(
            status_code=503,
            detail="Não foi possível enfileirar a imagem para processamento.",
        ) from exc
    finally:
        await file.close()
