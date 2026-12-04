from pathlib import Path
from PIL import Image, ImageOps
import io

STICKER_SIZE = (512, 512)
MAX_STATIC_BYTES = 100 * 1024

def create_sticker(source: Path, output: Path | None = None) -> Path:
    output = output or source.with_suffix(".webp")
    with Image.open(source) as original:
        image = ImageOps.exif_transpose(original).convert("RGBA")
        image.thumbnail((440, 440), Image.Resampling.LANCZOS)

        canvas = Image.new("RGBA", STICKER_SIZE, (0, 0, 0, 0))
        x = (STICKER_SIZE[0] - image.width) // 2
        y = (STICKER_SIZE[1] - image.height) // 2
        canvas.alpha_composite(image, (x, y))

        # Decrease WebP quality until the WhatsApp static-sticker limit is met.
        for quality in range(90, 9, -5):
            buffer = io.BytesIO()
            canvas.save(buffer, format="WEBP", quality=quality, method=6)
            data = buffer.getvalue()
            if len(data) <= MAX_STATIC_BYTES:
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(data)
                return output

    raise ValueError("Não foi possível comprimir a figurinha para menos de 100 KB.")
