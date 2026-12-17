from pathlib import Path
from app.utils.storage import delete_file, download_file, upload_file

def _safe_job_id(job_id: str) -> str:
    if not job_id or job_id in {".", ".."} or "/" in job_id or "\\" in job_id:
        raise ValueError("Invalid job identifier.")
    return job_id

def upload_incoming_media(local_path: str | Path, job_id: str, media_id: str, *, content_type: str | None = None) -> str:
    job_id = _safe_job_id(job_id)
    if not media_id or "/" in media_id or "\\" in media_id:
        raise ValueError("Invalid media identifier.")
    return upload_file(local_path, f"incoming/{job_id}/{media_id}.bin", content_type=content_type)

def download_incoming_media(object_path: str, destination: str | Path) -> Path:
    if not object_path.startswith("incoming/"):
        raise ValueError("Expected an object from incoming/.")
    return download_file(object_path, destination)

def upload_generated_media(local_path: str | Path, job_id: str, media_kind: str) -> str:
    job_id = _safe_job_id(job_id)
    outputs = {"sticker": ("sticker.webp", "image/webp"), "audio": ("audio.ogg", "audio/ogg")}
    if media_kind not in outputs:
        raise ValueError("Unsupported generated media kind.")
    filename, mime = outputs[media_kind]
    return upload_file(local_path, f"generated/{job_id}/{filename}", content_type=mime)

def download_generated_media(job_id: str, output_id: str, destination: str | Path) -> Path:
    """Download a known generated output belonging to the supplied job."""
    job_id = _safe_job_id(job_id)
    outputs = {
        "sticker": ("sticker.webp", "image/webp"),
        "audio": ("audio.ogg", "audio/ogg"),
    }
    if output_id not in outputs:
        raise ValueError("Unsupported generated output identifier.")

    filename, _content_type = outputs[output_id]
    return download_file(f"generated/{job_id}/{filename}", destination)


def cleanup_job_files(object_paths: list[str]) -> None:
    for object_path in object_paths:
        if not object_path.startswith(("incoming/", "generated/")):
            raise ValueError("Cleanup is restricted to job media prefixes.")
        delete_file(object_path)
