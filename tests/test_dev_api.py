from fastapi.testclient import TestClient

from app import main
from app.config import settings


def test_dev_route_is_not_registered_by_default(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", False)
    client = TestClient(main.create_app())
    response = client.post("/dev/test-media")
    assert response.status_code == 404


def test_dev_route_uploads_and_enqueues_image_without_processing_inline(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    monkeypatch.setattr(settings, "max_upload_mb", 1)

    calls = []
    monkeypatch.setattr(
        "app.api.dev.upload_incoming_media",
        lambda path, job, media, **kwargs: calls.append(("upload", path.read_bytes())) or f"incoming/{job}/{media}.bin",
    )
    monkeypatch.setattr(
        "app.api.dev.cleanup_job_files",
        lambda paths: calls.append(("cleanup", paths)),
    )

    class AsyncResult:
        id = "celery-task-123"

    def fake_delay(job_id, input_object, *, clean=False):
        calls.append(("enqueue", job_id, input_object, clean))
        return AsyncResult()

    monkeypatch.setattr("app.api.dev.process_image_task.delay", fake_delay)

    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("sample.png", b"image-bytes", "image/png")},
        data={"command": ".make clean"},
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "queued"
    assert payload["task_id"] == "celery-task-123"
    assert payload["input_object"].startswith("incoming/")
    assert payload["media_type"] == "image"
    assert payload["command"] == ".make clean"
    assert payload["size_bytes"] == len(b"image-bytes")
    assert payload["storage_objects_preserved"] is True
    assert calls[0] == ("upload", b"image-bytes")
    assert calls[1][0] == "enqueue"
    assert calls[1][1] == payload["job_id"]
    assert calls[1][2] == payload["input_object"]
    assert calls[1][3] is True
    assert not any(call[0] == "cleanup" for call in calls)


def test_dev_route_rejects_unsupported_content_type(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("sample.txt", b"not-image", "text/plain")},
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
        "app.api.dev.upload_incoming_media",
        lambda path, job, media, **kwargs: f"incoming/{job}/{media}.bin",
    )
    monkeypatch.setattr("app.api.dev.cleanup_job_files", cleaned.append)
    monkeypatch.setattr(
        "app.api.dev.process_image_task.delay",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError("Redis unavailable")),
    )

    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("sample.png", b"image-bytes", "image/png")},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Não foi possível enfileirar a imagem para processamento."
    assert len(cleaned) == 1
    assert cleaned[0][0].startswith("incoming/")
