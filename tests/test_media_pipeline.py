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


def test_video_pipeline_is_silent_by_default(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    sticker = tmp_path / "sticker.webp"
    extract_calls = []
    monkeypatch.setattr(media_pipeline, "create_animated_sticker", lambda *a, **k: sticker)
    monkeypatch.setattr(media_pipeline, "extract_audio", lambda *a, **k: extract_calls.append(a) or None)

    result = media_pipeline.process_media(source, "video")

    assert result.sticker_path == sticker
    assert result.animated is True
    assert result.audio_path is None
    assert extract_calls == []


def test_video_sound_requires_audio_and_normalizes_it(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    sticker = tmp_path / "sticker.webp"
    extracted = tmp_path / "extracted.ogg"
    normalized = tmp_path / "audio.ogg"
    normalized.write_bytes(b"opus")
    monkeypatch.setattr(media_pipeline, "create_animated_sticker", lambda *a, **k: sticker)
    monkeypatch.setattr(media_pipeline, "has_audio", lambda path: True)
    monkeypatch.setattr(media_pipeline, "extract_audio", lambda *a, **k: extracted)
    monkeypatch.setattr(media_pipeline, "normalize_audio", lambda *a, **k: normalized)

    result = media_pipeline.process_media(source, "video", include_audio=True)

    assert result.sticker_path == sticker
    assert result.audio_path == normalized


def test_video_sound_fails_without_audio_and_never_falls_back(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    monkeypatch.setattr(media_pipeline, "has_audio", lambda path: False)
    monkeypatch.setattr(
        media_pipeline,
        "create_animated_sticker",
        lambda *a, **k: pytest.fail("sticker não deve ser gerado sem áudio válido"),
    )

    with pytest.raises(ValueError, match="faixa de áudio válida"):
        media_pipeline.process_media(source, "video", include_audio=True)


def test_video_sound_fails_if_extraction_returns_none(monkeypatch, tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    monkeypatch.setattr(media_pipeline, "has_audio", lambda path: True)
    monkeypatch.setattr(media_pipeline, "create_animated_sticker", lambda *a, **k: tmp_path / "sticker.webp")
    monkeypatch.setattr(media_pipeline, "extract_audio", lambda *a, **k: None)

    with pytest.raises(ValueError, match="não conseguiu extrair"):
        media_pipeline.process_media(source, "video", include_audio=True)


def test_clean_is_rejected_for_video(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"video")
    with pytest.raises(ValueError, match="somente com imagens"):
        media_pipeline.process_media(source, "video", clean=True)


def test_audio_option_is_rejected_for_image(tmp_path):
    source = tmp_path / "source.png"
    source.write_bytes(b"image")
    with pytest.raises(ValueError, match="só pode ser solicitado para vídeos"):
        media_pipeline.process_media(source, "image", include_audio=True)
