import json

from app.services import job_context_store


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.expirations = {}
        self.closed = False

    def set(self, key, value, ex):
        self.values[key] = value
        self.expirations[key] = ex

    def get(self, key):
        return self.values.get(key)

    def delete(self, key):
        self.values.pop(key, None)
        self.expirations.pop(key, None)

    def ttl(self, key):
        if key not in self.values:
            return -2
        return self.expirations.get(key, -1)

    def close(self):
        self.closed = True


def test_save_job_context_writes_versioned_json_with_ttl(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(job_context_store, "_client", lambda: client)
    monkeypatch.setattr(job_context_store.settings, "job_context_ttl_seconds", 86400)
    job_context_store.save_job_context("job-123", {
        "chat_id": "chat@g.us", "sender_id": "sender", "message_id": "message-1",
        "media_type": "image", "command": ".make",
    })
    key = "pysticker:job-context:v1:job-123"
    payload = json.loads(client.values[key])
    assert payload["schema_version"] == 1
    assert payload["job_id"] == "job-123"
    assert payload["chat_id"] == "chat@g.us"
    assert payload["sender_id"] == "sender"
    assert payload["message_id"] == "message-1"
    assert payload["media_type"] == "image"
    assert payload["command"] == ".make"
    assert payload["status"] == "queued"
    assert payload["created_at"].endswith("Z")
    assert client.expirations[key] == 86400
    assert client.closed


def test_get_job_context_returns_decoded_context(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(job_context_store, "_client", lambda: client)
    job_context_store.save_job_context("job-456", {
        "chat_id": "chat", "sender_id": "sender", "message_id": "message",
        "media_type": "audio", "command": ".make",
    })
    result = job_context_store.get_job_context("job-456")
    assert result["job_id"] == "job-456"
    assert result["media_type"] == "audio"


def test_get_job_context_returns_none_when_key_is_missing(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(job_context_store, "_client", lambda: client)
    assert job_context_store.get_job_context("missing") is None


def test_get_job_context_rejects_invalid_schema(monkeypatch):
    client = FakeRedis()
    client.values["pysticker:job-context:v1:job-1"] = '{"schema_version": 2, "job_id": "job-1"}'
    monkeypatch.setattr(job_context_store, "_client", lambda: client)
    try:
        job_context_store.get_job_context("job-1")
    except ValueError as exc:
        assert "unsupported" in str(exc)
    else:
        raise AssertionError("Expected invalid schema to be rejected")


def test_delete_job_context_removes_only_target_key(monkeypatch):
    client = FakeRedis()
    client.values["pysticker:job-context:v1:job-1"] = "{}"
    client.values["celery-task-meta-1"] = "{}"
    monkeypatch.setattr(job_context_store, "_client", lambda: client)
    job_context_store.delete_job_context("job-1")
    assert "pysticker:job-context:v1:job-1" not in client.values
    assert "celery-task-meta-1" in client.values



def test_update_job_context_changes_status_and_preserves_remaining_ttl(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(job_context_store, "_client", lambda: client)
    job_context_store.save_job_context("job-state", {
        "chat_id": "chat",
        "sender_id": "sender",
        "message_id": "message",
        "media_type": "video",
        "command": ".make",
    })
    key = "pysticker:job-context:v1:job-state"
    client.expirations[key] = 43200

    updated = job_context_store.update_job_context(
        "job-state",
        status="completed",
        output_objects=["generated/job-state/sticker.webp", "generated/job-state/audio.ogg"],
    )

    payload = json.loads(client.values[key])
    assert updated is True
    assert payload["status"] == "completed"
    assert payload["output_objects"] == [
        "generated/job-state/sticker.webp",
        "generated/job-state/audio.ogg",
    ]
    assert payload["updated_at"].endswith("Z")
    assert client.expirations[key] == 43200
    assert client.closed


def test_update_job_context_returns_false_when_context_is_missing(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(job_context_store, "_client", lambda: client)

    assert job_context_store.update_job_context("missing", status="processing") is False
    assert client.closed


def test_update_job_context_rejects_unknown_status(monkeypatch):
    client_called = False

    def track_client():
        nonlocal client_called
        client_called = True
        return FakeRedis()

    monkeypatch.setattr(job_context_store, "_client", track_client)

    try:
        job_context_store.update_job_context("job-state", status="unknown")
    except ValueError as exc:
        assert "status" in str(exc)
    else:
        raise AssertionError("Expected invalid status to be rejected")
    assert not client_called
