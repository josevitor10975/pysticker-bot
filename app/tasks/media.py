import tempfile
from pathlib import Path
from tempfile import TemporaryDirectory

from app.celery_app import celery_app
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


@celery_app.task(name="app.tasks.media.process_image")
def process_image_task(job_id: str, input_object: str, *, clean: bool = False) -> dict:
    """Process an image from Supabase Storage and persist its WebP result.

    Only identifiers and object paths travel through Redis. Media bytes stay
    in Supabase Storage and are downloaded to a temporary worker directory.
    """
    _validate_job_input(job_id, input_object)

    with TemporaryDirectory(prefix=f"pysticker-worker-{job_id[:8]}-") as temp_dir:
        source_path = Path(temp_dir) / "source.bin"
        download_incoming_media(input_object, source_path)

        result = process_media(source_path, "image", clean=clean)
        output_object = upload_generated_media(
            result.sticker_path, job_id, "sticker"
        )

    return {
        "status": "processed",
        "job_id": job_id,
        "media_type": "image",
        "input_object": input_object,
        "output_object": output_object,
        "clean": clean,
    }
