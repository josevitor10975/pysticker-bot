from pathlib import Path

import pytest

from app.tasks import media


def test_process_image_task_downloads_processes_and_uploads(monkeypatch):
    calls = []
    expected_sticker = Path("sticker.webp")

    def fake_download(object_path, destination):
        calls.append(("download", object_path))
        Path(destination).write_bytes(b"image")
        return Path(destination)

    def fake_process(source, media_type, *, clean=False):
        calls.append(("process", media_type, clean, Path(source).read_bytes()))
        return type("Result", (), {"sticker_path": expected_sticker})()

    def fake_upload(local_path, job_id, media_kind):
        calls.append(("upload", local_path, job_id, media_kind))
        return f"generated/{job_id}/sticker.webp"

    monkeypatch.setattr(media, "download_incoming_media", fake_download)
    monkeypatch.setattr(media, "process_media", fake_process)
    monkeypatch.setattr(media, "upload_generated_media", fake_upload)

    result = media.process_image_task.apply(
        args=["job-123", "incoming/job-123/media-456.bin"],
        kwargs={"clean": True},
    ).get()

    assert result["media_type"] == "image"
    assert result["output_object"] == "generated/job-123/sticker.webp"
    assert calls[1] == ("process", "image", True, b"image")
    assert calls[2] == ("upload", expected_sticker, "job-123", "sticker")


def test_process_audio_task_downloads_normalizes_and_uploads(monkeypatch):
    calls = []
    expected_output = Path("audio.ogg")

    def fake_download(object_path, destination):
        calls.append(("download", object_path))
        Path(destination).write_bytes(b"original-ogg")
        return Path(destination)

    def fake_normalize(source, output):
        calls.append(("normalize", Path(source).read_bytes(), output.suffix))
        Path(output).write_bytes(b"normalized-opus")
        return Path(output)

    def fake_upload(local_path, job_id, media_kind):
        calls.append(("upload", Path(local_path).read_bytes(), job_id, media_kind))
        return f"generated/{job_id}/audio.ogg"

    monkeypatch.setattr(media, "download_incoming_media", fake_download)
    monkeypatch.setattr(media, "normalize_audio", fake_normalize)
    monkeypatch.setattr(media, "upload_generated_media", fake_upload)

    result = media.process_audio_task.apply(
        args=["job-123", "incoming/job-123/media-456.bin"]
    ).get()

    assert result == {
        "status": "processed",
        "job_id": "job-123",
        "media_type": "audio",
        "input_object": "incoming/job-123/media-456.bin",
        "output_object": "generated/job-123/audio.ogg",
    }
    assert calls[0] == ("download", "incoming/job-123/media-456.bin")
    assert calls[1] == ("normalize", b"original-ogg", ".ogg")
    assert calls[2] == ("upload", b"normalized-opus", "job-123", "audio")


@pytest.mark.parametrize(
    ("job_id", "input_object"),
    [
        ("../other", "incoming/../other/source.bin"),
        ("job-1", "generated/job-1/sticker.webp"),
        ("job-1", "incoming/job-2/source.bin"),
        ("job-1", "incoming/job-1/../source.bin"),
        ("job-1", "incoming/job-1\\source.bin"),
    ],
)
def test_media_tasks_reject_invalid_object_scope(job_id, input_object):
    with pytest.raises(ValueError):
        media.process_image_task.apply(args=[job_id, input_object]).get(propagate=True)
    with pytest.raises(ValueError):
        media.process_audio_task.apply(args=[job_id, input_object]).get(propagate=True)


def test_media_tasks_have_expected_celery_names():
    assert media.process_image_task.name == "app.tasks.media.process_image"
    assert media.process_audio_task.name == "app.tasks.media.process_audio"
