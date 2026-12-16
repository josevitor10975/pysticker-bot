import json

import pytest

from app.services import pending_media_store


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

    def getdel(self, key):
        value = self.values.pop(key, None)
        self.expirations.pop(key, None)
        return value

    def delete(self, key):
        self.values.pop(key, None)
        self.expirations.pop(key, None)

    def close(self):
        self.closed = True


@pytest.fixture
def fake_redis(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr(pending_media_store, "_client", lambda: client)
    return client


def _save(message_id="wamid-123"):
    pending_media_store.save_pending_media(
        message_id,
        sender_id="5511999999999",
        media_type="image",
        object_path="incoming/job-123/source.bin",
        job_id="job-123",
    )


def test_save_pending_media_uses_versioned_key_and_ten_minute_ttl(fake_redis):
    _save()

    key = "pysticker:pending-media:v1:wamid-123"
    payload = json.loads(fake_redis.values[key])

    assert payload == {
        "schema_version": 1,
        "message_id": "wamid-123",
        "sender_id": "5511999999999",
        "media_type": "image",
        "object_path": "incoming/job-123/source.bin",
        "job_id": "job-123",
    }
    assert fake_redis.expirations[key] == 600
    assert fake_redis.closed


def test_get_pending_media_returns_decoded_payload(fake_redis):
    _save()

    result = pending_media_store.get_pending_media("wamid-123")

    assert result["job_id"] == "job-123"
    assert result["sender_id"] == "5511999999999"
    assert fake_redis.closed


def test_get_pending_media_returns_none_when_missing(fake_redis):
    assert pending_media_store.get_pending_media("missing") is None
    assert fake_redis.closed


def test_consume_pending_media_returns_payload_and_deletes_key(fake_redis):
    _save()

    result = pending_media_store.consume_pending_media("wamid-123")

    assert result["message_id"] == "wamid-123"
    assert "pysticker:pending-media:v1:wamid-123" not in fake_redis.values
    assert "pysticker:pending-media:v1:wamid-123" not in fake_redis.expirations
    assert fake_redis.closed


def test_consume_pending_media_returns_none_when_missing(fake_redis):
    assert pending_media_store.consume_pending_media("missing") is None


def test_delete_pending_media_removes_only_target_key(fake_redis):
    _save("wamid-1")
    _save("wamid-2")

    pending_media_store.delete_pending_media("wamid-1")

    assert "pysticker:pending-media:v1:wamid-1" not in fake_redis.values
    assert "pysticker:pending-media:v1:wamid-2" in fake_redis.values


@pytest.mark.parametrize(
    "raw",
    [
        "{invalid-json",
        json.dumps({"schema_version": 2, "message_id": "wamid-123"}),
        json.dumps({"schema_version": 1, "message_id": "different-id"}),
        json.dumps({"schema_version": 1, "message_id": "wamid-123", "sender_id": ""}),
    ],
)
def test_get_pending_media_rejects_invalid_payload(fake_redis, raw):
    fake_redis.values["pysticker:pending-media:v1:wamid-123"] = raw

    with pytest.raises(ValueError):
        pending_media_store.get_pending_media("wamid-123")


def test_consume_pending_media_rejects_invalid_payload(fake_redis):
    fake_redis.values["pysticker:pending-media:v1:wamid-123"] = "{invalid-json"

    with pytest.raises(ValueError):
        pending_media_store.consume_pending_media("wamid-123")

    assert "pysticker:pending-media:v1:wamid-123" not in fake_redis.values
