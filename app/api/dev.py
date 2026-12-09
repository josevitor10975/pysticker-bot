import logging
import mimetypes
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.commands.parser import CommandParseError, MakeCommand, parse_command
from app.config import settings
from app.services.media_pipeline import process_media
from app.services.storage_service import (
    cleanup_job_files,
    download_incoming_media,
    upload_generated_media,
    upload_incoming_media,
)

router = APIRouter(prefix="/dev", tags=["development"])
logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
ALLOWED_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


@router.post("/test-media")
async def test_media(
    file: UploadFile = File(...),
    command: str = Form(default=".make"),
):
    """Development-only image pipeline check; successful objects remain in Storage."""
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Envie uma imagem JPEG, PNG, WebP ou GIF.")

    try:
        parsed_command = parse_command(command)
    except CommandParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not isinstance(parsed_command, MakeCommand):
        raise HTTPException(status_code=400, detail="Use .make ou .make clean.")
    if parsed_command.include_audio:
        # Images do not produce audio; accepting .make/.make clean is sufficient.
        pass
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
            temp_path = Path(temp_dir)
            uploaded_path = temp_path / f"source{suffix}"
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

            # Process the downloaded copy, not the original temporary upload:
            # this verifies both Storage upload and download in the same request.
            source_path = temp_path / f"source-from-storage{suffix}"
            await run_in_threadpool(download_incoming_media, incoming_object, source_path)
            result = await run_in_threadpool(
                process_media,
                source_path,
                "image",
                clean=parsed_command.remove_background,
            )

            sticker_object = await run_in_threadpool(
                upload_generated_media, result.sticker_path, job_id, "sticker"
            )
            object_paths.append(sticker_object)

            response = {
                "status": "processed",
                "job_id": job_id,
                "input_object": incoming_object,
                "output_object": sticker_object,
                "media_type": "image",
                "command": command.strip().lower(),
                "size_bytes": total,
                "storage_objects_preserved": True,
            }

        return response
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
        logger.exception("Development media test failed for job %s", job_id)
        raise HTTPException(status_code=500, detail="Falha ao processar a imagem de teste.") from exc
    finally:
        await file.close()
