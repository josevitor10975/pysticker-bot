from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app.config import settings
from app.services.media_intake import MediaIntakeError


def _client(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_token", "test-internal-token")
    monkeypatch.setattr(settings, "max_upload_mb", 1)
    return TestClient(main.create_app())


def _payload():
    return {
        "file": ("sample.png", b"image-bytes", "image/png"),
        "chat_id": "group@g.us",
        "sender_id": "user@s.whatsapp.net",
        "message_id": "message-123",
        "command": ".make",
    }


def test_internal_media_requires_bearer_token(monkeypatch):
    client = _client(monkeypatch)

    response = client.post(
        "/internal/v1/media",
        files={"file": _payload()["file"]},
        data={key: value for key, value in _payload().items() if key != "file"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Credencial inválida."


def test_internal_media_rejects_invalid_bearer_token(monkeypatch):
    client = _client(monkeypatch)
    response = client.post(
        "/internal/v1/media",
        headers={"Authorization": "Bearer wrong-token"},
        files={"file": _payload()["file"]},
        data={key: value for key, value in _payload().items() if key != "file"},
    )

    assert response.status_code == 401


def test_internal_media_returns_503_when_token_is_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_token", "")
    client = TestClient(main.create_app())

    response = client.post(
        "/internal/v1/media",
        headers={"Authorization": "Bearer any-token"},
        files={"file": _payload()["file"]},
        data={key: value for key, value in _payload().items() if key != "file"},
    )

    assert response.status_code == 503


def test_internal_media_accepts_valid_image_and_returns_public_job_fields(monkeypatch):
    client = _client(monkeypatch)
    calls = []

    def enqueue(path, filename, content_type, command, origin_context):
        calls.append((path.read_bytes(), filename, content_type, command, origin_context))
        return {
            "status": "queued",
            "job_id": "job-123",
            "task_id": "private-celery-id",
            "input_object": "incoming/private/path",
            "media_type": "image",
            "command": command,
        }

    monkeypatch.setattr("app.api.internal.enqueue_media", enqueue)
    response = client.post(
        "/internal/v1/media",
        headers={"Authorization": "Bearer test-internal-token"},
        files={"file": _payload()["file"]},
        data={key: value for key, value in _payload().items() if key != "file"},
    )

    assert response.status_code == 202
    assert response.json() == {
        "status": "queued",
        "job_id": "job-123",
        "media_type": "image",
        "command": ".make",
    }
    assert calls == [(
        b"image-bytes",
        "sample.png",
        "image/png",
        ".make",
        {
            "chat_id": "group@g.us",
            "sender_id": "user@s.whatsapp.net",
            "message_id": "message-123",
        },
    )]


def test_internal_media_rejects_blank_origin_metadata_with_400(monkeypatch):
    client = _client(monkeypatch)
    response = client.post(
        "/internal/v1/media",
        headers={"Authorization": "Bearer test-internal-token"},
        files={"file": _payload()["file"]},
        data={"chat_id": " ", "sender_id": "sender", "message_id": "message"},
    )

    assert response.status_code == 400


def test_internal_media_returns_422_when_required_metadata_is_missing(monkeypatch):
    client = _client(monkeypatch)
    response = client.post(
        "/internal/v1/media",
        headers={"Authorization": "Bearer test-internal-token"},
        files={"file": _payload()["file"]},
        data={"chat_id": "chat", "sender_id": "sender"},
    )

    assert response.status_code == 422


def test_internal_media_rejects_empty_file(monkeypatch):
    client = _client(monkeypatch)
    payload = _payload()
    payload["file"] = ("sample.png", b"", "image/png")
    response = client.post(
        "/internal/v1/media",
        headers={"Authorization": "Bearer test-internal-token"},
        files={"file": payload["file"]},
        data={key: value for key, value in payload.items() if key != "file"},
    )

    assert response.status_code == 400


def test_internal_media_enforces_upload_limit(monkeypatch):
    client = _client(monkeypatch)
    payload = _payload()
    payload["file"] = ("sample.png", b"x" * (1024 * 1024 + 1), "image/png")
    response = client.post(
        "/internal/v1/media",
        headers={"Authorization": "Bearer test-internal-token"},
        files={"file": payload["file"]},
        data={key: value for key, value in payload.items() if key != "file"},
    )

    assert response.status_code == 413


def test_internal_media_maps_media_intake_errors_to_http(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr(
        "app.api.internal.enqueue_media",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            MediaIntakeError("Tipo de mídia não permitido.", 415)
        ),
    )
    response = client.post(
        "/internal/v1/media",
        headers={"Authorization": "Bearer test-internal-token"},
        files={"file": _payload()["file"]},
        data={key: value for key, value in _payload().items() if key != "file"},
    )

    assert response.status_code == 415
    assert response.json()["detail"] == "Tipo de mídia não permitido."


def test_internal_media_maps_queue_failure_to_503(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr(
        "app.api.internal.enqueue_media",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            MediaIntakeError("Não foi possível enfileirar a mídia para processamento.", 503)
        ),
    )
    response = client.post(
        "/internal/v1/media",
        headers={"Authorization": "Bearer test-internal-token"},
        files={"file": _payload()["file"]},
        data={key: value for key, value in _payload().items() if key != "file"},
    )

    assert response.status_code == 503


def _job_context(status="queued", output_objects=None):
    return {
        "schema_version": 1,
        "job_id": "job-123",
        "chat_id": "group@g.us",
        "sender_id": "user@s.whatsapp.net",
        "message_id": "message-123",
        "media_type": "video",
        "command": ".make",
        "status": status,
        "output_objects": output_objects or [],
    }


def test_internal_job_requires_bearer_token(monkeypatch):
    client = _client(monkeypatch)
    response = client.get("/internal/v1/jobs/job-123")

    assert response.status_code == 401
    assert response.json()["detail"] == "Credencial inválida."


def test_internal_job_rejects_invalid_bearer_token(monkeypatch):
    client = _client(monkeypatch)
    response = client.get(
        "/internal/v1/jobs/job-123",
        headers={"Authorization": "Bearer invalid"},
    )

    assert response.status_code == 401


def test_internal_job_returns_404_when_context_is_missing(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr("app.api.internal.get_job_context", lambda job_id: None)

    response = client.get(
        "/internal/v1/jobs/job-123",
        headers={"Authorization": "Bearer test-internal-token"},
    )

    assert response.status_code == 404


def test_internal_job_returns_503_when_redis_is_unavailable(monkeypatch):
    from redis.exceptions import RedisError

    client = _client(monkeypatch)
    monkeypatch.setattr(
        "app.api.internal.get_job_context",
        lambda job_id: (_ for _ in ()).throw(RedisError("private redis error")),
    )

    response = client.get(
        "/internal/v1/jobs/job-123",
        headers={"Authorization": "Bearer test-internal-token"},
    )

    assert response.status_code == 503
    assert "private redis error" not in response.text


def test_internal_job_returns_queued_context_without_storage_keys(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr(
        "app.api.internal.get_job_context",
        lambda job_id: _job_context("queued"),
    )

    response = client.get(
        "/internal/v1/jobs/job-123",
        headers={"Authorization": "Bearer test-internal-token"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "job_id": "job-123",
        "status": "queued",
        "media_type": "video",
        "command": ".make",
        "origin": {
            "chat_id": "group@g.us",
            "sender_id": "user@s.whatsapp.net",
            "message_id": "message-123",
        },
        "outputs": [],
    }


def test_internal_job_returns_completed_outputs_without_private_paths(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr(
        "app.api.internal.get_job_context",
        lambda job_id: _job_context(
            "completed",
            [
                "generated/job-123/sticker.webp",
                "generated/job-123/audio.ogg",
            ],
        ),
    )

    response = client.get(
        "/internal/v1/jobs/job-123",
        headers={"Authorization": "Bearer test-internal-token"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["outputs"] == [
        {
            "id": "sticker",
            "kind": "sticker",
            "mime_type": "image/webp",
            "filename": "sticker.webp",
        },
        {
            "id": "audio",
            "kind": "audio",
            "mime_type": "audio/ogg",
            "filename": "audio.ogg",
        },
    ]
    assert "generated/job-123/" not in response.text


def test_internal_job_returns_processing_and_failed_states(monkeypatch):
    client = _client(monkeypatch)
    contexts = iter([_job_context("processing"), _job_context("failed")])
    monkeypatch.setattr("app.api.internal.get_job_context", lambda job_id: next(contexts))

    headers = {"Authorization": "Bearer test-internal-token"}
    assert client.get("/internal/v1/jobs/job-123", headers=headers).json()["status"] == "processing"
    assert client.get("/internal/v1/jobs/job-123", headers=headers).json()["status"] == "failed"


def test_internal_job_rejects_output_object_outside_job_prefix(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr(
        "app.api.internal.get_job_context",
        lambda job_id: _job_context("completed", ["generated/another-job/sticker.webp"]),
    )

    response = client.get(
        "/internal/v1/jobs/job-123",
        headers={"Authorization": "Bearer test-internal-token"},
    )

    assert response.status_code == 503



def test_internal_output_requires_bearer_token(monkeypatch):
    client = _client(monkeypatch)
    response = client.get("/internal/v1/jobs/job-123/outputs/sticker")
    assert response.status_code == 401


def test_internal_output_requires_completed_job(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr("app.api.internal.get_job_context", lambda job_id: _job_context("processing"))
    response = client.get(
        "/internal/v1/jobs/job-123/outputs/sticker",
        headers={"Authorization": "Bearer test-internal-token"},
    )
    assert response.status_code == 409


def test_internal_output_rejects_output_not_owned_by_job(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr(
        "app.api.internal.get_job_context",
        lambda job_id: _job_context("completed", ["generated/job-123/audio.ogg"]),
    )
    response = client.get(
        "/internal/v1/jobs/job-123/outputs/sticker",
        headers={"Authorization": "Bearer test-internal-token"},
    )
    assert response.status_code == 404


def test_internal_output_streams_only_registered_generated_file(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr(
        "app.api.internal.get_job_context",
        lambda job_id: _job_context("completed", ["generated/job-123/sticker.webp"]),
    )
    downloads = []

    def download(job_id, output_id, destination):
        downloads.append((job_id, output_id, destination))
        Path(destination).write_bytes(b"webp-content")
        return Path(destination)

    monkeypatch.setattr("app.api.internal.download_generated_media", download)
    response = client.get(
        "/internal/v1/jobs/job-123/outputs/sticker",
        headers={"Authorization": "Bearer test-internal-token"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    assert response.content == b"webp-content"
    assert len(downloads) == 1
    assert downloads[0][0:2] == ("job-123", "sticker")
    assert "generated/job-123/" not in response.headers.get("content-disposition", "")


def test_internal_output_returns_503_when_storage_download_fails(monkeypatch):
    client = _client(monkeypatch)
    monkeypatch.setattr(
        "app.api.internal.get_job_context",
        lambda job_id: _job_context("completed", ["generated/job-123/sticker.webp"]),
    )
    monkeypatch.setattr(
        "app.api.internal.download_generated_media",
        lambda *args: (_ for _ in ()).throw(RuntimeError("private storage detail")),
    )
    response = client.get(
        "/internal/v1/jobs/job-123/outputs/sticker",
        headers={"Authorization": "Bearer test-internal-token"},
    )

    assert response.status_code == 503
    assert "private storage detail" not in response.text
