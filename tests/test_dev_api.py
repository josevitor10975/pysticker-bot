from fastapi.testclient import TestClient

from app import main
from app.config import settings


def test_dev_route_is_not_registered_by_default(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", False)
    client = TestClient(main.create_app())
    response = client.post("/dev/test-media")
    assert response.status_code == 404


def test_dev_route_uploads_downloads_processes_and_preserves_successful_objects(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    monkeypatch.setattr(settings, "max_upload_mb", 1)

    calls = []
    monkeypatch.setattr(
        "app.api.dev.upload_incoming_media",
        lambda path, job, media, **kwargs: calls.append(("upload_in", path.read_bytes())) or f"incoming/{job}/{media}.bin",
    )
    monkeypatch.setattr(
        "app.api.dev.download_incoming_media",
        lambda remote, destination: destination.write_bytes(b"image-bytes") or destination,
    )

    class Result:
        sticker_path = None
        animated = False
        audio_path = None

    def fake_process(source, media_type, **kwargs):
        assert source.read_bytes() == b"image-bytes"
        assert media_type == "image"
        calls.append(("process", kwargs))
        output = source.parent / "sticker.webp"
        output.write_bytes(b"webp")
        Result.sticker_path = output
        return Result()

    monkeypatch.setattr("app.api.dev.process_media", fake_process)
    monkeypatch.setattr(
        "app.api.dev.upload_generated_media",
        lambda path, job, kind: calls.append(("upload_out", path.read_bytes())) or f"generated/{job}/sticker.webp",
    )
    monkeypatch.setattr(
        "app.api.dev.cleanup_job_files",
        lambda paths: calls.append(("cleanup", paths)),
    )

    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("sample.png", b"image-bytes", "image/png")},
        data={"command": ".make"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "processed"
    assert payload["input_object"].startswith("incoming/")
    assert payload["output_object"].startswith("generated/")
    assert payload["storage_objects_preserved"] is True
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


def test_dev_route_cleans_remote_objects_when_pipeline_fails(monkeypatch):
    monkeypatch.setattr(settings, "enable_dev_routes", True)
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    cleaned = []

    monkeypatch.setattr(
        "app.api.dev.upload_incoming_media",
        lambda path, job, media, **kwargs: f"incoming/{job}/{media}.bin",
    )
    monkeypatch.setattr(
        "app.api.dev.download_incoming_media",
        lambda remote, destination: destination.write_bytes(b"image-bytes") or destination,
    )
    monkeypatch.setattr(
        "app.api.dev.process_media",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("bad image")),
    )
    monkeypatch.setattr("app.api.dev.cleanup_job_files", cleaned.append)

    client = TestClient(main.create_app())
    response = client.post(
        "/dev/test-media",
        files={"file": ("sample.png", b"image-bytes", "image/png")},
    )

    assert response.status_code == 500
    assert len(cleaned) == 1
    assert cleaned[0][0].startswith("incoming/")
