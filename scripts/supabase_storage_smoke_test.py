import base64
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from app.utils.storage import delete_file, download_file, upload_file


# Valid 1x1 transparent PNG. The bucket accepts image/*.
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/"
    "lXcAAAAASUVORK5CYII="
)


def main() -> None:
    object_path = f"incoming/_smoke-tests/{uuid.uuid4().hex}.png"
    uploaded = False

    with TemporaryDirectory(prefix="pysticker-supabase-") as temp_dir:
        source = Path(temp_dir) / "source.png"
        destination = Path(temp_dir) / "downloaded.png"
        source.write_bytes(PNG_BYTES)

        try:
            upload_file(source, object_path, content_type="image/png")
            uploaded = True
            download_file(object_path, destination)

            if destination.read_bytes() != PNG_BYTES:
                raise RuntimeError("Downloaded content differs from uploaded content.")

            print("Supabase Storage smoke test: upload OK, download OK, content OK.")
        finally:
            if uploaded:
                delete_file(object_path)
                print("Supabase Storage smoke test: cleanup OK.")


if __name__ == "__main__":
    main()
