import asyncio

from app.api import whatsapp_webhook
from app.commands.parser import MakeCommand


class FakeWhatsAppClient:
    def __init__(self):
        self.messages = []

    async def send_text(self, to, body):
        self.messages.append((to, body))


def test_reply_command_consumes_redis_pending_media(monkeypatch):
    client = FakeWhatsAppClient()
    consumed = []
    executed = []

    monkeypatch.setattr(whatsapp_webhook, "WhatsAppClient", lambda: client)
    monkeypatch.setattr(
        whatsapp_webhook,
        "consume_pending_media",
        lambda message_id: consumed.append(message_id) or {
            "schema_version": 1,
            "message_id": message_id,
            "sender_id": "5511999999999",
            "media_type": "video",
            "object_path": "incoming/job-1/source.bin",
            "job_id": "job-1",
        },
    )
    async def run_command(*args):
        executed.append(args)

    monkeypatch.setattr(whatsapp_webhook, "_run_command", run_command)

    asyncio.run(whatsapp_webhook._handle_message({
        "from": "5511999999999",
        "type": "text",
        "text": {"body": ".make"},
        "context": {"id": "wamid-original"},
    }))

    assert consumed == ["wamid-original"]
    assert len(executed) == 1
    assert executed[0][1:] == (
        "5511999999999",
        "video",
        "incoming/job-1/source.bin",
        "job-1",
        MakeCommand(),
    )


def test_reply_from_different_sender_does_not_process_pending_media(monkeypatch):
    client = FakeWhatsAppClient()
    monkeypatch.setattr(whatsapp_webhook, "WhatsAppClient", lambda: client)
    monkeypatch.setattr(
        whatsapp_webhook,
        "consume_pending_media",
        lambda message_id: {
            "schema_version": 1,
            "message_id": message_id,
            "sender_id": "another-sender",
            "media_type": "image",
            "object_path": "incoming/job-2/source.bin",
            "job_id": "job-2",
        },
    )
    executed = []
    async def run_command(*args):
        executed.append(args)
    monkeypatch.setattr(whatsapp_webhook, "_run_command", run_command)

    asyncio.run(whatsapp_webhook._handle_message({
        "from": "5511999999999",
        "type": "text",
        "text": {"body": ".make"},
        "context": {"id": "wamid-original"},
    }))

    assert executed == []
    assert "outra conversa" in client.messages[-1][1]


def test_reply_without_context_id_does_not_access_pending_store(monkeypatch):
    client = FakeWhatsAppClient()
    monkeypatch.setattr(whatsapp_webhook, "WhatsAppClient", lambda: client)
    called = []
    monkeypatch.setattr(
        whatsapp_webhook,
        "consume_pending_media",
        lambda message_id: called.append(message_id),
    )

    asyncio.run(whatsapp_webhook._handle_message({
        "from": "5511999999999",
        "type": "text",
        "text": {"body": ".make"},
    }))

    assert called == []
    assert "Não encontrei" in client.messages[-1][1]


def test_invalid_pending_payload_is_handled_without_processing(monkeypatch):
    client = FakeWhatsAppClient()
    monkeypatch.setattr(whatsapp_webhook, "WhatsAppClient", lambda: client)

    def invalid_payload(_):
        raise ValueError("invalid payload")
    monkeypatch.setattr(whatsapp_webhook, "consume_pending_media", invalid_payload)
    executed = []
    async def run_command(*args):
        executed.append(args)
    monkeypatch.setattr(whatsapp_webhook, "_run_command", run_command)

    asyncio.run(whatsapp_webhook._handle_message({
        "from": "5511999999999",
        "type": "text",
        "text": {"body": ".make"},
        "context": {"id": "wamid-original"},
    }))

    assert executed == []
    assert "Não foi possível recuperar" in client.messages[-1][1]
