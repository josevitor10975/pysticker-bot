import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.config import settings
from app.services.media_intake import MediaIntakeError, enqueue_media

router = APIRouter(prefix="/dev", tags=["development"])


@router.post("/test-media", status_code=202)
async def test_media(
    file: UploadFile = File(...),
    command: str = Form(default=".make"),
):
    """Accept a development upload and delegate intake/enqueueing to the shared service."""
    max_bytes = settings.max_upload_mb * 1024 * 1024
    suffix = Path(file.filename or "").suffix.lower()

    try:
        with tempfile.TemporaryDirectory(prefix="pysticker-dev-upload-") as temp_dir:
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
                return await run_in_threadpool(
                    enqueue_media,
                    uploaded_path,
                    file.filename or "",
                    file.content_type or "",
                    command,
                )
            except MediaIntakeError as exc:
                raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    finally:
        await file.close()
