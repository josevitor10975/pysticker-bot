import logging
from pathlib import Path
from uuid import uuid4

from app.commands.parser import CommandParseError, MakeCommand, parse_command
from app.config import settings
from app.services.storage_service import cleanup_job_files, upload_incoming_media
from app.tasks.media import process_audio_task, process_image_task, process_video_task

logger = logging.getLogger(__name__)

ALLOWED_MEDIA = {
    "image/jpeg": ("image", {".jpg", ".jpeg"}),
    "image/png": ("image", {".png"}),
    "image/webp": ("image", {".webp"}),
    "image/gif": ("image", {".gif"}),
    "audio/ogg": ("audio", {".ogg"}),
    "video/mp4": ("video", {".mp4"}),
}


class MediaIntakeError(Exception):
    """Expected validation or queueing error raised by the media intake service."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def enqueue_media(
    local_path: str | Path,
    filename: str,
    content_type: str,
    command: str = ".make",
    origin_context: dict | None = None,
) -> dict:
    """Validate, store and enqueue media without depending on an HTTP transport."""
    source_path = Path(local_path)
    normalized_type = (content_type or "").lower()
    media_definition = ALLOWED_MEDIA.get(normalized_type)
    if media_definition is None:
        raise MediaIntakeError(
            "Envie uma imagem JPEG, PNG, WebP ou GIF, um áudio OGG/Opus ou um vídeo MP4.",
            415,
        )

    media_type, allowed_suffixes = media_definition
    suffix = Path(filename or "").suffix.lower()
    if suffix not in allowed_suffixes:
        raise MediaIntakeError(
            "Extensão de arquivo incompatível com o tipo de mídia enviado.",
            415,
        )

    try:
        parsed_command = parse_command(command)
    except CommandParseError as exc:
        raise MediaIntakeError(str(exc), 400) from exc

    normalized_command = command.strip().lower()
    if not isinstance(parsed_command, MakeCommand) or normalized_command not in {
        ".make",
        ".make clean",
    }:
        raise MediaIntakeError("Neste fluxo, use .make ou .make clean.", 400)

    if media_type != "image" and parsed_command.remove_background:
        raise MediaIntakeError(".make clean funciona somente com imagens.", 400)

    if not source_path.is_file():
        raise MediaIntakeError("O arquivo enviado está vazio.", 400)

    size_bytes = source_path.stat().st_size
    if size_bytes == 0:
        raise MediaIntakeError("O arquivo enviado está vazio.", 400)

    max_bytes = settings.max_upload_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise MediaIntakeError(
            f"Arquivo excede o limite de {settings.max_upload_mb} MB.",
            413,
        )

    job_id = uuid4().hex
    media_id = uuid4().hex
    uploaded_objects: list[str] = []

    try:
        incoming_object = upload_incoming_media(
            source_path,
            job_id,
            media_id,
            content_type=normalized_type,
        )
        uploaded_objects.append(incoming_object)

        context_saved = False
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

        task_by_media = {
            "image": process_image_task,
            "audio": process_audio_task,
            "video": process_video_task,
        }
        task = task_by_media[media_type]
        task_kwargs = (
            {"clean": parsed_command.remove_background}
            if media_type == "image"
            else {}
        )
        async_result = task.delay(job_id, incoming_object, **task_kwargs)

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
        if locals().get("context_saved", False):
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
            "Não foi possível enfileirar a mídia para processamento.",
            503,
        ) from exc
