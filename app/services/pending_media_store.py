import json

from redis import Redis

from app.config import settings

KEY_PREFIX = "pysticker:pending-media:v1:"
PENDING_TTL_SECONDS = 10 * 60


def _client() -> Redis:
    return Redis.from_url(settings.redis_url, decode_responses=True)


def _key(message_id: str) -> str:
    return f"{KEY_PREFIX}{message_id}"


def save_pending_media(
    message_id: str,
    *,
    sender_id: str,
    media_type: str,
    object_path: str,
    job_id: str,
) -> None:
    payload = {
        "schema_version": 1,
        "message_id": message_id,
        "sender_id": sender_id,
        "media_type": media_type,
        "object_path": object_path,
        "job_id": job_id,
    }
    client = _client()
    try:
        client.set(
            _key(message_id),
            json.dumps(payload, separators=(",", ":")),
            ex=PENDING_TTL_SECONDS,
        )
    finally:
        client.close()


def get_pending_media(message_id: str) -> dict | None:
    client = _client()
    try:
        raw = client.get(_key(message_id))
        if raw is None:
            return None
        try:
            payload = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid pending media payload.") from exc
        if (
            not isinstance(payload, dict)
            or payload.get("schema_version") != 1
            or payload.get("message_id") != message_id
        ):
            raise ValueError("Invalid or unsupported pending media payload.")
        required = ("sender_id", "media_type", "object_path", "job_id")
        if any(not isinstance(payload.get(field), str) or not payload[field] for field in required):
            raise ValueError("Pending media payload is missing required fields.")
        return payload
    finally:
        client.close()


def consume_pending_media(message_id: str) -> dict | None:
    """Atomically retrieve and remove a pending media association."""
    client = _client()
    try:
        raw = client.getdel(_key(message_id))
        if raw is None:
            return None
        try:
            payload = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid pending media payload.") from exc
        if (
            not isinstance(payload, dict)
            or payload.get("schema_version") != 1
            or payload.get("message_id") != message_id
        ):
            raise ValueError("Invalid or unsupported pending media payload.")
        required = ("sender_id", "media_type", "object_path", "job_id")
        if any(not isinstance(payload.get(field), str) or not payload[field] for field in required):
            raise ValueError("Pending media payload is missing required fields.")
        return payload
    finally:
        client.close()


def delete_pending_media(message_id: str) -> None:
    client = _client()
    try:
        client.delete(_key(message_id))
    finally:
        client.close()
