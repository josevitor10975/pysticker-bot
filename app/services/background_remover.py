from pathlib import Path
from PIL import Image
from rembg import remove
import io

def remove_background(source: Path, output: Path | None = None) -> Path:
    output = output or source.with_name(source.stem + "-no-bg.png")
    raw = source.read_bytes()
    result = remove(raw)
    with Image.open(io.BytesIO(result)) as image:
        image.convert("RGBA").save(output, format="PNG")
    return output
