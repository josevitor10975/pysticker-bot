from PIL import Image
from app.services.image_processor import create_sticker

def test_create_sticker_is_512_webp(tmp_path):
    source = tmp_path / "source.png"
    Image.new("RGBA", (100, 200), (255, 0, 0, 255)).save(source)
    result = create_sticker(source, tmp_path / "sticker.webp")
    with Image.open(result) as sticker:
        assert sticker.format == "WEBP"
        assert sticker.size == (512, 512)
        assert sticker.mode == "RGBA"
    assert result.stat().st_size <= 100 * 1024
