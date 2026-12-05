from pathlib import Path

import pytest

from app.services import media_pipeline


def test_image_pipeline_creates_static_sticker(monkeypatch, tmp_path):
    source = tmp_path / "source.png"
    source.write_bytes(b"image")
    expected = tmp_path / "sticker.webp"
    monkeypatch.setattr(media_pipeline, "create_sticker", lambda path: expected)

    result = media_pipeline.process_media(source, "image")

    assert result.sticker_path == expected
    assert result.animated is False
    assert result.audio_path is None


def test_video_pipeline_extracts_audio_unless_silent(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    sticker = tmp_path / "sticker.webp"
    audio = tmp_path / "audio.ogg"
    monkeypatch.setattr(media_pipeline, "create_animated_sticker", lambda *a, **k: sticker)
    monkeypatch.setattr(media_pipeline, "extract_audio", lambda *a, **k: audio)
    monkeypatch.setattr(media_pipeline, "normalize_audio", lambda *a, **k: audio)

    result = media_pipeline.process_media(source, "video")

    assert result.sticker_path == sticker
    assert result.animated is True
    assert result.audio_path == audio

    silent_result = media_pipeline.process_media(source, "video", silent=True)
    assert silent_result.audio_path is None


def test_clean_is_rejected_for_video(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    with pytest.raises(ValueError, match="somente com imagens"):
        media_pipeline.process_media(source, "video", clean=True)
