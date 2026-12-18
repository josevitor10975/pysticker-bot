from fastapi.testclient import TestClient

from app import main
from app.config import settings


def test_dev_route_is_not_registered_by_default(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", False)
    client = TestClient(main.create_app())
    assert client.post("/dev/test-media").status_code == 404


def _patch_upload(monkeypatch, calls):
    monkeypatch.setattr(
        "app.services.media_intake.upload_incoming_media",
        lambda path, job, media, **kwargs: calls.append(
            ("upload", path.read_bytes(), kwargs.get("content_type"))
        ) or f"incoming/{job}/{media}.bin",
    )
    monkeypatch.setattr(
        "app.services.media_intake.cleanup_job_files",
        lambda paths: calls.append(("cleanup", paths)),
    )


def test_dev_route_uploads_and_enqueues_image(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    calls = []
    _patch_upload(monkeypatch, calls)

    class AsyncResult:
        id = "celery-image-123"

    monkeypatch.setattr(
        "app.services.media_intake.process_image_task.delay",
        lambda job, obj, *, clean=False: calls.append(("image_task", job, obj, clean)) or AsyncResult(),
    )
    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("sample.png", b"image-bytes", "image/png")},
        data={"command": ".make .clean"},
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["media_type"] == "image"
    assert payload["task_id"] == "celery-image-123"
    assert payload["command"] == ".make .clean"
    assert calls[0] == ("upload", b"image-bytes", "image/png")
    assert calls[1] == ("image_task", payload["job_id"], payload["input_object"], True)
    assert not any(call[0] == "cleanup" for call in calls)


def test_dev_route_rejects_standalone_ogg_audio(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("voice.ogg", b"ogg-audio-bytes", "audio/ogg")},
        data={"command": ".make .sound"},
    )

    assert response.status_code == 415


def test_dev_route_uploads_and_enqueues_mp4_video(monkeypatch):
    monkeypatch.setattr(settings, 'enable_dev_routes', True)
    monkeypatch.setattr(settings, 'max_upload_mb', 1)
    calls = []
    _patch_upload(monkeypatch, calls)
    class AsyncResult:
        id = 'celery-video-123'
    monkeypatch.setattr(
        'app.services.media_intake.process_video_task.delay',
        lambda job, obj, *, include_audio=False: calls.append(('video_task', job, obj, include_audio)) or AsyncResult(),
    )
    client = TestClient(main.create_app())
    response = client.post('/dev/test-media', files={'file': ('sample.mp4', b'mp4-video-bytes', 'video/mp4')}, data={'command': '.make .silent'})
    assert response.status_code == 202
    payload = response.json()
    assert payload['status'] == 'queued'
    assert payload['media_type'] == 'video'
    assert payload['task_id'] == 'celery-video-123'
    assert payload['command'] == '.make .silent'
    assert calls[0] == ('upload', b'mp4-video-bytes', 'video/mp4')
    assert calls[1] == ('video_task', payload['job_id'], payload['input_object'], False)


def test_dev_route_uploads_and_enqueues_mp4_video_with_sound(monkeypatch):
    monkeypatch.setattr(settings, 'enable_dev_routes', True)
    monkeypatch.setattr(settings, 'max_upload_mb', 1)
    calls = []
    _patch_upload(monkeypatch, calls)
    class AsyncResult:
        id = 'celery-video-sound-123'
    monkeypatch.setattr(
        'app.services.media_intake.process_video_task.delay',
        lambda job, obj, *, include_audio=False: calls.append(('video_task', job, obj, include_audio)) or AsyncResult(),
    )
    client = TestClient(main.create_app())
    response = client.post('/dev/test-media', files={'file': ('sample.mp4', b'mp4-video-bytes', 'video/mp4')}, data={'command': '.make .sound'})
    assert response.status_code == 202
    payload = response.json()
    assert payload['status'] == 'queued'
    assert payload['media_type'] == 'video'
    assert payload['task_id'] == 'celery-video-sound-123'
    assert payload['command'] == '.make .sound'
    assert calls[0] == ('upload', b'mp4-video-bytes', 'video/mp4')
    assert calls[1] == ('video_task', payload['job_id'], payload['input_object'], True)

def test_dev_route_rejects_clean_command_for_video(monkeypatch):
    monkeypatch.setattr(settings, 'enable_dev_routes', True)
    client = TestClient(main.create_app())
    response = client.post('/dev/test-media', files={'file': ('sample.mp4', b'mp4', 'video/mp4')}, data={'command': '.make .clean'})
    assert response.status_code == 400

def test_dev_route_rejects_wrong_mp4_extension(monkeypatch):
    monkeypatch.setattr(settings, 'enable_dev_routes', True)
    client = TestClient(main.create_app())
    response = client.post('/dev/test-media', files={'file': ('sample.mov', b'mp4', 'video/mp4')})
    assert response.status_code == 415


def test_dev_route_rejects_unsupported_content_type(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("sample.txt", b"not-media", "text/plain")},
    )
    assert response.status_code == 415


def test_dev_route_rejects_audio_with_clean_command(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("voice.ogg", b"audio", "audio/ogg")},
        data={"command": ".make .clean"},
    )
    assert response.status_code == 415


def test_dev_route_rejects_wrong_ogg_extension(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("voice.mp3", b"audio", "audio/ogg")},
    )
    assert response.status_code == 415


def test_dev_route_enforces_upload_limit(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("sample.png", b"x" * (1024 * 1024 + 1), "image/png")},
    )
    assert response.status_code == 413


def test_dev_route_cleans_uploaded_object_when_queue_publish_fails(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    cleaned = []
    monkeypatch.setattr(
        "app.services.media_intake.upload_incoming_media",
        lambda path, job, media, **kwargs: f"incoming/{job}/{media}.bin",
    )
    monkeypatch.setattr("app.services.media_intake.cleanup_job_files", cleaned.append)
    monkeypatch.setattr(
        "app.services.media_intake.process_image_task.delay",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError("Redis unavailable")),
    )
    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("sample.png", b"image-bytes", "image/png")},
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "Não foi possível enfileirar a mídia para processamento."
    assert len(cleaned) == 1
    assert cleaned[0][0].startswith("incoming/")
