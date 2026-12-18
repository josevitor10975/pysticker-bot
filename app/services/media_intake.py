import logging
from pathlib import Path
from uuid import uuid4

from app.commands.parser import CommandParseError, MakeCommand, parse_command
from app.config import settings
from app.services.storage_service import cleanup_job_files, upload_incoming_media
from app.tasks.media import process_image_task, process_video_task

logger = logging.getLogger(__name__)

ALLOWED_MEDIA = {
    "image/jpeg": ("image", {".jpg", ".jpeg"}),
    "image/png": ("image", {".png"}),
    "image/webp": ("image", {".webp"}),
    "image/gif": ("image", {".gif"}),
    "video/mp4": ("video", {".mp4"}),
}


class MediaIntakeError(Exception):
    """Expected validation or queueing error raised by the media intake service."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _validate_command_media(command: MakeCommand, media_type: str) -> None:
    if command.remove_background:
        if media_type != "image":
            raise MediaIntakeError(".make .clean funciona somente com imagens.", 400)
        return
    if command.silent:
        if media_type != "video":
            raise MediaIntakeError(".make .silent funciona somente com vídeos MP4.", 400)
        return
    if command.include_audio:
        if media_type != "video":
            raise MediaIntakeError(".make .sound funciona somente com vídeos MP4.", 400)
        return
    if media_type != "image":
        raise MediaIntakeError(
            ".make aceita somente imagens. Para vídeos, use .make .silent ou .make .sound.",
            400,
        )


def enqueue_media(
    local_path: str | Path,
    filename: str,
    content_type: str,
    command: str = ".make",
    origin_context: dict | None = None,
) -> dict:
    """Validate, store and enqueue media without depending on an HTTP transport."""
    source_path = Path(local_path)
    normalized_type = (content_type or "").split(";", 1)[0].strip().lower()
    media_definition = ALLOWED_MEDIA.get(normalized_type)
    if media_definition is None:
        raise MediaIntakeError(
            "Envie uma imagem JPEG, PNG, WebP ou GIF ou um vídeo MP4.",
            415,
        )

    media_type, allowed_suffixes = media_definition
    suffix = Path(filename or "").suffix.lower()
    if suffix not in allowed_suffixes:
        raise MediaIntakeError(
            "Extensão de arquivo incompatível com o tipo de mídia enviado.",
            415,
        )

    normalized_command = " ".join((command or "").strip().lower().split())
    try:
        parsed_command = parse_command(normalized_command)
    except CommandParseError as exc:
        raise MediaIntakeError(str(exc), 400) from exc

    if not isinstance(parsed_command, MakeCommand):
        raise MediaIntakeError(
            "Comando inválido. Use .make, .make .silent, .make .sound ou .make .clean.",
            400,
        )
    _validate_command_media(parsed_command, media_type)

    if not source_path.is_file() or source_path.stat().st_size == 0:
        raise MediaIntakeError("O arquivo enviado está vazio.", 400)

    size_bytes = source_path.stat().st_size
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise MediaIntakeError(
            f"Arquivo excede o limite de {settings.max_upload_mb} MB.", 413
        )

    job_id = uuid4().hex
    media_id = uuid4().hex
    uploaded_objects: list[str] = []
    context_saved = False

    try:
        incoming_object = upload_incoming_media(
            source_path, job_id, media_id, content_type=normalized_type
        )
        uploaded_objects.append(incoming_object)

        if origin_context is not None:
            from app.services.job_context_store import save_job_context

            save_job_context(
                job_id,
                {
                    **origin_context,
                    "media_type": media_type,
                    "command": normalized_command,
                },
            )
            context_saved = True

        if media_type == "image":
            async_result = process_image_task.delay(
                job_id,
                incoming_object,
                clean=parsed_command.remove_background,
            )
        else:
            async_result = process_video_task.delay(
                job_id,
                incoming_object,
                include_audio=parsed_command.include_audio,
            )

        return {
            "status": "queued",
            "message": "Media accepted for processing",
            "job_id": job_id,
            "task_id": async_result.id,
            "input_object": incoming_object,
            "media_type": media_type,
            "command": normalized_command,
            "size_bytes": size_bytes,
            "storage_objects_preserved": True,
        }
    except Exception as exc:
        if context_saved:
            try:
                from app.services.job_context_store import delete_job_context

                delete_job_context(job_id)
            except Exception:
                logger.exception("Could not remove job context for failed job %s", job_id)
        if uploaded_objects:
            try:
                cleanup_job_files(uploaded_objects)
            except Exception:
                logger.exception("Could not clean up failed media intake job %s", job_id)
        logger.exception("Could not enqueue media intake job %s", job_id)
        raise MediaIntakeError(
            "Não foi possível enfileirar a mídia para processamento.", 503
        ) from exc
