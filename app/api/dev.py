import logging
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.commands.parser import CommandParseError, MakeCommand, parse_command
from app.config import settings
from app.services.storage_service import cleanup_job_files, upload_incoming_media
from app.tasks.media import process_audio_task, process_image_task

router = APIRouter(prefix="/dev", tags=["development"])
logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
ALLOWED_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
ALLOWED_AUDIO_TYPES = {"audio/ogg"}
ALLOWED_AUDIO_SUFFIXES = {".ogg"}


@router.post("/test-media", status_code=202)
async def test_media(
    file: UploadFile = File(...),
    command: str = Form(default=".make"),
):
    """Validate and enqueue image or OGG audio; processing happens in Celery."""
    content_type = (file.content_type or "").lower()
    if content_type in ALLOWED_IMAGE_TYPES:
        media_type = "image"
        allowed_suffixes = ALLOWED_IMAGE_SUFFIXES
    elif content_type in ALLOWED_AUDIO_TYPES:
        media_type = "audio"
        allowed_suffixes = ALLOWED_AUDIO_SUFFIXES
    else:
        raise HTTPException(
            status_code=415,
            detail="Envie uma imagem JPEG, PNG, WebP ou GIF, ou um áudio OGG/Opus.",
        )

    try:
        parsed_command = parse_command(command)
    except CommandParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not isinstance(parsed_command, MakeCommand):
        raise HTTPException(status_code=400, detail="Use .make ou .make clean.")
    normalized_command = command.strip().lower()
    if normalized_command not in {".make", ".make clean"}:
        raise HTTPException(status_code=400, detail="Neste teste, use .make ou .make clean.")
    if media_type == "audio" and parsed_command.remove_background:
        raise HTTPException(
            status_code=400,
            detail=".make clean funciona somente com imagens; use .make para áudio OGG.",
        )

    fallback_name = "upload.ogg" if media_type == "audio" else "upload.png"
    original_name = Path(file.filename or fallback_name).name
    suffix = Path(original_name).suffix.lower()
    if suffix not in allowed_suffixes:
        raise HTTPException(
            status_code=415,
            detail="Extensão de arquivo incompatível com o tipo de mídia enviado.",
        )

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

        # Only identifiers and the Storage path travel through Redis; media bytes stay in Storage.
        task = process_audio_task if media_type == "audio" else process_image_task
        task_kwargs = {} if media_type == "audio" else {"clean": parsed_command.remove_background}
        async_result = await run_in_threadpool(
            task.delay,
            job_id,
            incoming_object,
            **task_kwargs,
        )

        return {
            "status": "queued",
            "message": "Media accepted for processing",
            "job_id": job_id,
            "task_id": async_result.id,
            "input_object": incoming_object,
            "media_type": media_type,
            "command": normalized_command,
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
            detail="Não foi possível enfileirar a mídia para processamento.",
        ) from exc
    finally:
        await file.close()
