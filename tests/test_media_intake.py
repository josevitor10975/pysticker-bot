from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import job_context_store, media_intake


def _make_file(tmp_path: Path, name: str = "sample.png", content: bytes = b"media-bytes") -> Path:
    path = tmp_path / name
    path.write_bytes(content)
    return path


def _patch_storage(monkeypatch, uploaded=None, cleaned=None):
    uploaded = uploaded if uploaded is not None else []
    cleaned = cleaned if cleaned is not None else []

    def upload(path, job_id, media_id, *, content_type):
        uploaded.append(
            {
                "path": path,
                "job_id": job_id,
                "media_id": media_id,
                "content_type": content_type,
            }
        )
        return f"incoming/{job_id}/{media_id}.bin"

    monkeypatch.setattr(media_intake, "upload_incoming_media", upload)
    monkeypatch.setattr(media_intake, "cleanup_job_files", lambda objects: cleaned.append(objects))
    return uploaded, cleaned


@pytest.mark.parametrize(
    ("filename", "content_type", "media_type", "task_name"),
    [
        ("sample.jpg", "image/jpeg", "image", "process_image_task"),
        ("sample.png", "image/png", "image", "process_image_task"),
        ("sample.webp", "image/webp", "image", "process_image_task"),
        ("sample.gif", "image/gif", "image", "process_image_task"),
        ("clip.mp4", "video/mp4", "video", "process_video_task"),
    ],
)
def test_enqueue_media_uploads_and_dispatches_the_matching_task(
    tmp_path, monkeypatch, filename, content_type, media_type, task_name
):
    path = _make_file(tmp_path, filename)
    uploaded, cleaned = _patch_storage(monkeypatch)
    task_calls = []
    async_result = SimpleNamespace(id="celery-task-123")

    def delay(job_id, input_object, **kwargs):
        task_calls.append((job_id, input_object, kwargs))
        return async_result

    monkeypatch.setattr(getattr(media_intake, task_name), "delay", delay)

    command = ".make .silent" if media_type == "video" else ".make"
    result = media_intake.enqueue_media(path, filename, content_type, command)

    assert result["status"] == "queued"
    assert result["task_id"] == "celery-task-123"
    assert result["media_type"] == media_type
    assert result["command"] == command
    assert result["size_bytes"] == len(b"media-bytes")
    assert result["storage_objects_preserved"] is True
    assert result["input_object"].startswith(f"incoming/{result['job_id']}/")
    assert len(uploaded) == 1
    assert uploaded[0]["path"] == path
    assert uploaded[0]["content_type"] == content_type
    expected_kwargs = {"clean": False} if media_type == "image" else {"include_audio": False}
    assert task_calls == [(result["job_id"], result["input_object"], expected_kwargs)]
    assert cleaned == []


def test_enqueue_image_clean_passes_background_removal_option(tmp_path, monkeypatch):
    path = _make_file(tmp_path)
    _patch_storage(monkeypatch)
    task_calls = []
    monkeypatch.setattr(
        media_intake.process_image_task,
        "delay",
        lambda job_id, input_object, *, clean=False: task_calls.append(
            (job_id, input_object, clean)
        ) or SimpleNamespace(id="image-clean-task"),
    )

    result = media_intake.enqueue_media(path, "sample.png", "image/png", ".make .clean")

    assert result["command"] == ".make .clean"
    assert task_calls == [(result["job_id"], result["input_object"], True)]


@pytest.mark.parametrize(
    ("filename", "content_type", "command", "expected_status"),
    [
        ("sample.txt", "text/plain", ".make", 415),
        ("sample.jpg", "image/png", ".make", 415),
        ("voice.mp3", "audio/ogg", ".make", 415),
        ("clip.mov", "video/mp4", ".make", 415),
        ("sample.png", "image/png", ".unknown", 400),
        ("sample.png", "image/png", ".make clean", 400),
        ("clip.mp4", "video/mp4", ".make clean", 400),
        ("sample.png", "image/png", ".help", 400),
        ("clip.mp4", "video/mp4", ".make .clean", 400),
        ("clip.mp4", "video/mp4", ".make sound", 400),
        ("sample.png", "image/png", ".make .sound", 400),
        ("sample.png", "image/png", ".make .silent", 400),
    ],
)
def test_enqueue_media_rejects_invalid_input_before_upload(
    tmp_path, monkeypatch, filename, content_type, command, expected_status
):
    path = _make_file(tmp_path, filename)
    uploaded, _ = _patch_storage(monkeypatch)

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(path, filename, content_type, command)

    assert exc_info.value.status_code == expected_status
    assert uploaded == []


def test_enqueue_media_rejects_missing_file(tmp_path, monkeypatch):
    uploaded, _ = _patch_storage(monkeypatch)

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(tmp_path / "missing.png", "missing.png", "image/png")

    assert exc_info.value.status_code == 400
    assert uploaded == []


def test_enqueue_media_rejects_empty_file(tmp_path, monkeypatch):
    path = _make_file(tmp_path, content=b"")
    uploaded, _ = _patch_storage(monkeypatch)

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(path, "sample.png", "image/png")

    assert exc_info.value.status_code == 400
    assert uploaded == []


def test_enqueue_media_rejects_file_above_configured_limit(tmp_path, monkeypatch):
    path = _make_file(tmp_path, content=b"x" * 11)
    uploaded, _ = _patch_storage(monkeypatch)
    monkeypatch.setattr(media_intake.settings, "max_upload_mb", 0)

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(path, "sample.png", "image/png")

    assert exc_info.value.status_code == 413
    assert uploaded == []


def test_enqueue_media_returns_service_unavailable_when_storage_upload_fails(
    tmp_path, monkeypatch
):
    path = _make_file(tmp_path)
    cleaned = []
    monkeypatch.setattr(
        media_intake,
        "upload_incoming_media",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError("Storage unavailable")),
    )
    monkeypatch.setattr(media_intake, "cleanup_job_files", cleaned.append)

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(path, "sample.png", "image/png")

    assert exc_info.value.status_code == 503
    assert cleaned == []


def test_enqueue_media_cleans_uploaded_object_when_task_publish_fails(tmp_path, monkeypatch):
    path = _make_file(tmp_path)
    uploaded, cleaned = _patch_storage(monkeypatch)
    monkeypatch.setattr(
        media_intake.process_image_task,
        "delay",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError("Redis unavailable")),
    )

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(path, "sample.png", "image/png")

    assert exc_info.value.status_code == 503
    assert len(uploaded) == 1
    assert cleaned == [[f"incoming/{uploaded[0]['job_id']}/{uploaded[0]['media_id']}.bin"]]


def test_enqueue_media_does_not_mask_queue_error_when_cleanup_fails(tmp_path, monkeypatch, caplog):
    path = _make_file(tmp_path)
    uploaded, _ = _patch_storage(monkeypatch)

    def fail_cleanup(_objects):
        raise RuntimeError("Cleanup unavailable")

    monkeypatch.setattr(media_intake, "cleanup_job_files", fail_cleanup)
    monkeypatch.setattr(
        media_intake.process_image_task,
        "delay",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError("Redis unavailable")),
    )

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(path, "sample.png", "image/png")

    assert exc_info.value.status_code == 503
    assert len(uploaded) == 1
    assert "Could not clean up failed media intake job" in caplog.text


def test_enqueue_media_persists_origin_context_before_publishing_task(tmp_path, monkeypatch):
    path = _make_file(tmp_path)
    _patch_storage(monkeypatch)
    events = []

    monkeypatch.setattr(
        job_context_store,
        "save_job_context",
        lambda job_id, context: events.append(("save", job_id, context.copy())),
    )
    monkeypatch.setattr(
        media_intake.process_image_task,
        "delay",
        lambda job_id, input_object, **kwargs: events.append(("publish", job_id, input_object))
        or SimpleNamespace(id="task-with-context"),
    )

    result = media_intake.enqueue_media(
        path,
        "sample.png",
        "image/png",
        origin_context={
            "chat_id": "chat@g.us",
            "sender_id": "sender",
            "message_id": "message-123",
        },
    )

    assert result["status"] == "queued"
    assert events[0][0] == "save"
    assert events[0][1] == result["job_id"]
    assert events[0][2] == {
        "chat_id": "chat@g.us",
        "sender_id": "sender",
        "message_id": "message-123",
        "media_type": "image",
        "command": ".make",
    }
    assert events[1][0] == "publish"
    assert events[1][1] == result["job_id"]


def test_enqueue_media_does_not_publish_when_context_persistence_fails(tmp_path, monkeypatch):
    path = _make_file(tmp_path)
    uploaded, cleaned = _patch_storage(monkeypatch)
    task_calls = []
    monkeypatch.setattr(
        job_context_store,
        "save_job_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError("Redis unavailable")),
    )
    monkeypatch.setattr(
        media_intake.process_image_task,
        "delay",
        lambda *args, **kwargs: task_calls.append(args),
    )

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(
            path,
            "sample.png",
            "image/png",
            origin_context={
                "chat_id": "chat",
                "sender_id": "sender",
                "message_id": "message",
            },
        )

    assert exc_info.value.status_code == 503
    assert task_calls == []
    assert len(uploaded) == 1
    assert cleaned == [[f"incoming/{uploaded[0]['job_id']}/{uploaded[0]['media_id']}.bin"]]


def test_enqueue_media_deletes_context_when_task_publish_fails(tmp_path, monkeypatch):
    path = _make_file(tmp_path)
    uploaded, cleaned = _patch_storage(monkeypatch)
    deleted = []
    monkeypatch.setattr(job_context_store, "save_job_context", lambda *args, **kwargs: None)
    monkeypatch.setattr(job_context_store, "delete_job_context", deleted.append)
    monkeypatch.setattr(
        media_intake.process_image_task,
        "delay",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError("Celery unavailable")),
    )

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(
            path,
            "sample.png",
            "image/png",
            origin_context={
                "chat_id": "chat",
                "sender_id": "sender",
                "message_id": "message",
            },
        )

    assert exc_info.value.status_code == 503
    assert len(uploaded) == 1
    assert deleted == [uploaded[0]["job_id"]]
    assert cleaned == [[f"incoming/{uploaded[0]['job_id']}/{uploaded[0]['media_id']}.bin"]]

    
def test_enqueue_video_sound_passes_explicit_audio_option(tmp_path, monkeypatch):
    path = _make_file(tmp_path, "clip.mp4")
    _patch_storage(monkeypatch)
    calls = []
    monkeypatch.setattr(
        media_intake.process_video_task,
        "delay",
        lambda job_id, input_object, **kwargs: calls.append(kwargs)
        or SimpleNamespace(id="video-sound-task"),
    )

    result = media_intake.enqueue_media(path, "clip.mp4", "video/mp4", ".make .sound")

    assert result["command"] == ".make .sound"
    assert calls == [{"include_audio": True}]


def test_enqueue_media_rejects_standalone_audio_before_upload(tmp_path, monkeypatch):
    path = _make_file(tmp_path, "voice.ogg")
    uploaded, _ = _patch_storage(monkeypatch)

    with pytest.raises(media_intake.MediaIntakeError) as exc_info:
        media_intake.enqueue_media(path, "voice.ogg", "audio/ogg", ".make .sound")

    assert exc_info.value.status_code == 415
    assert uploaded == []
