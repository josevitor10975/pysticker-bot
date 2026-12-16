import json
from datetime import datetime, timezone

from redis import Redis

from app.config import settings

KEY_PREFIX = "pysticker:job-context:v1:"


def _client() -> Redis:
    return Redis.from_url(settings.redis_url, decode_responses=True)


def _key(job_id: str) -> str:
    return f"{KEY_PREFIX}{job_id}"


def save_job_context(job_id: str, context: dict) -> None:
    payload = {
        "schema_version": 1,
        "job_id": job_id,
        "chat_id": context["chat_id"],
        "sender_id": context["sender_id"],
        "message_id": context["message_id"],
        "media_type": context["media_type"],
        "command": context["command"],
        "status": "queued",
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    client = _client()
    try:
        client.set(_key(job_id), json.dumps(payload, separators=(",", ":")), ex=settings.job_context_ttl_seconds)
    finally:
        client.close()


def get_job_context(job_id: str) -> dict | None:
    client = _client()
    try:
        raw = client.get(_key(job_id))
        if raw is None:
            return None
        payload = json.loads(raw)
        if payload.get("schema_version") != 1 or payload.get("job_id") != job_id:
            raise ValueError("Invalid or unsupported job context.")
        required = ("chat_id", "sender_id", "message_id", "media_type", "command")
        if any(not payload.get(field) for field in required):
            raise ValueError("Job context is missing required fields.")
        return payload
    finally:
        client.close()


def delete_job_context(job_id: str) -> None:
    client = _client()
    try:
        client.delete(_key(job_id))
    finally:
        client.close()
