import mimetypes
from pathlib import Path

from supabase import create_client

from app.config import settings

SUPABASE_BUCKET = "pysticker-media"


def ensure_storage() -> None:
    base = Path(settings.storage_dir)
    (base / "uploads").mkdir(parents=True, exist_ok=True)
    (base / "stickers").mkdir(parents=True, exist_ok=True)


def safe_path(folder: str, filename: str) -> Path:
    # Filenames originate from Meta media IDs; never accept user-supplied paths.
    if "/" in filename or "\\" in filename or filename in {"", ".", ".."}:
        raise ValueError("Invalid filename")
    path = Path(settings.storage_dir) / folder / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_supabase_client():
    """Create a server-side Supabase client using private environment settings."""
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise RuntimeError(
            "Supabase Storage is not configured. Set SUPABASE_URL and "
            "SUPABASE_SECRET_KEY in the environment."
        )

    return create_client(settings.supabase_url, settings.supabase_secret_key)


def _validate_object_path(object_path: str) -> str:
    if not isinstance(object_path, str) or not object_path.strip():
        raise ValueError("Object path must be a non-empty string.")
    if object_path.startswith("/") or "\\" in object_path:
        raise ValueError("Object path must be a relative POSIX path.")

    parts = object_path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Object path contains an invalid path segment.")

    return object_path


def upload_file(
    local_path: str | Path,
    object_path: str,
    *,
    content_type: str | None = None,
) -> str:
    """Upload a local file to the private PySticker bucket and return its object path."""
    source = Path(local_path)
    if not source.is_file():
        raise FileNotFoundError(f"Local file not found: {source}")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    if source.stat().st_size > max_bytes:
        raise ValueError(f"File exceeds the configured limit of {settings.max_upload_mb} MB.")

    remote_path = _validate_object_path(object_path)
    detected_type = content_type or mimetypes.guess_type(source.name)[0]
    if not detected_type:
        detected_type = "application/octet-stream"

    with source.open("rb") as file:
        get_supabase_client().storage.from_(SUPABASE_BUCKET).upload(
            path=remote_path,
            file=file,
            file_options={
                "content-type": detected_type,
                "upsert": "false",
            },
        )

    return remote_path


def download_file(object_path: str, destination: str | Path) -> Path:
    """Download an object from the private bucket into a local file."""
    remote_path = _validate_object_path(object_path)
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)

    content = get_supabase_client().storage.from_(SUPABASE_BUCKET).download(remote_path)
    target.write_bytes(content)
    return target


def delete_file(object_path: str) -> None:
    """Permanently delete an object from the private bucket."""
    remote_path = _validate_object_path(object_path)
    get_supabase_client().storage.from_(SUPABASE_BUCKET).remove([remote_path])
