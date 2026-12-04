from pathlib import Path
from app.config import settings

def ensure_storage():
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
