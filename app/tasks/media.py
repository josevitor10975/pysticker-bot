from pathlib import Path
from tempfile import TemporaryDirectory

from app.celery_app import celery_app
from app.services.audio_processor import normalize_audio
from app.services.media_pipeline import process_media
from app.services.storage_service import (
    download_incoming_media,
    upload_generated_media,
)


def _validate_job_input(job_id: str, input_object: str) -> None:
    if not job_id or job_id in {".", ".."} or "/" in job_id or "\\" in job_id:
        raise ValueError("Invalid job identifier.")

    expected_prefix = f"incoming/{job_id}/"
    if not isinstance(input_object, str) or not input_object.startswith(expected_prefix):
        raise ValueError("Input object must belong to this job in incoming/.")

    parts = input_object.split("/")
    if any(part in {"", ".", ".."} for part in parts) or "\\" in input_object:
        raise ValueError("Input object contains an invalid path.")


def _update_job_context(job_id: str, status: str, output_objects: list[str] | None = None) -> None:
    from app.services.job_context_store import update_job_context

    update_job_context(job_id, status=status, output_objects=output_objects)


@celery_app.task(name="app.tasks.media.process_image")
def process_image_task(job_id: str, input_object: str, *, clean: bool = False) -> dict:
    """Process an image from Supabase Storage and persist its WebP result."""
    _validate_job_input(job_id, input_object)
    _update_job_context(job_id, "processing")

    try:
        with TemporaryDirectory(prefix=f"pysticker-worker-{job_id[:8]}-") as temp_dir:
            source_path = Path(temp_dir) / "source.bin"
            download_incoming_media(input_object, source_path)
            result = process_media(source_path, "image", clean=clean)
            output_object = upload_generated_media(result.sticker_path, job_id, "sticker")
    except Exception:
        _update_job_context(job_id, "failed")
        raise

    _update_job_context(job_id, "completed", [output_object])
    return {
        "status": "processed",
        "job_id": job_id,
        "media_type": "image",
        "input_object": input_object,
        "output_object": output_object,
        "clean": clean,
    }


@celery_app.task(name="app.tasks.media.process_audio")
def process_audio_task(job_id: str, input_object: str) -> dict:
    """Normalize an OGG audio upload to mono Opus and persist it in Storage."""
    _validate_job_input(job_id, input_object)
    _update_job_context(job_id, "processing")

    try:
        with TemporaryDirectory(prefix=f"pysticker-audio-worker-{job_id[:8]}-") as temp_dir:
            source_path = Path(temp_dir) / "source.ogg"
            normalized_path = Path(temp_dir) / "audio.ogg"
            download_incoming_media(input_object, source_path)
            normalize_audio(source_path, normalized_path)
            output_object = upload_generated_media(normalized_path, job_id, "audio")
    except Exception:
        _update_job_context(job_id, "failed")
        raise

    _update_job_context(job_id, "completed", [output_object])
    return {
        "status": "processed",
        "job_id": job_id,
        "media_type": "audio",
        "input_object": input_object,
        "output_object": output_object,
    }


@celery_app.task(name="app.tasks.media.process_video")
def process_video_task(
    job_id: str,
    input_object: str,
    *,
    include_audio: bool = False,
) -> dict:
    """Create an animated WebP; extract and persist audio only when explicitly requested."""
    _validate_job_input(job_id, input_object)
    _update_job_context(job_id, "processing")

    try:
        with TemporaryDirectory(prefix=f"pysticker-video-worker-{job_id[:8]}-") as temp_dir:
            source_path = Path(temp_dir) / "source.mp4"
            download_incoming_media(input_object, source_path)
            result = process_media(
                source_path, "video", include_audio=include_audio
            )
            audio_object = None
            if include_audio:
                if result.audio_path is None or not Path(result.audio_path).is_file():
                    raise ValueError(
                        ".make .sound exige áudio válido; nenhum artefato de áudio foi produzido."
                    )
                audio_object = upload_generated_media(
                    result.audio_path, job_id, "audio"
                )
            sticker_object = upload_generated_media(
                result.sticker_path, job_id, "sticker"
            )
    except Exception:
        _update_job_context(job_id, "failed")
        raise

    output_objects = [sticker_object]
    if audio_object is not None:
        output_objects.append(audio_object)
    _update_job_context(job_id, "completed", output_objects)
    return {
        "status": "processed",
        "job_id": job_id,
        "media_type": "video",
        "input_object": input_object,
        "output_object": sticker_object,
        "animated": True,
        "audio_object": audio_object,
        "include_audio": include_audio,
    }
