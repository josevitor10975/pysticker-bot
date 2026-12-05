import asyncio
from pathlib import Path
from types import SimpleNamespace

from app.api import whatsapp_webhook
from app.commands.parser import MakeCommand


class FakeWhatsAppClient:
    def __init__(self, *, fail_sticker=False):
        self.messages = []
        self.fail_sticker = fail_sticker

    async def send_text(self, to, body):
        self.messages.append(("text", body))

    async def send_sticker(self, to, path):
        self.messages.append(("sticker", path))
        if self.fail_sticker:
            raise RuntimeError("provider failure")

    async def send_audio(self, to, path):
        self.messages.append(("audio", path))


def test_processing_feedback_reports_success(monkeypatch, tmp_path):
    sticker = tmp_path / "sticker.webp"
    source = tmp_path / "source.png"
    source.write_bytes(b"image")
    monkeypatch.setattr(
        whatsapp_webhook,
        "process_media",
        lambda *args, **kwargs: SimpleNamespace(
            sticker_path=sticker, audio_path=None
        ),
    )
    client = FakeWhatsAppClient()

    asyncio.run(
        whatsapp_webhook._run_command(
            client, "5511999999999", "image", source, MakeCommand()
        )
    )

    assert [kind for kind, _ in client.messages] == [
        "text", "text", "sticker", "text"
    ]
    assert [body for kind, body in client.messages if kind == "text"] == [
        whatsapp_webhook.FEEDBACK_MESSAGES["received"],
        whatsapp_webhook.FEEDBACK_MESSAGES["processing"],
        whatsapp_webhook.FEEDBACK_MESSAGES["completed"],
    ]


def test_processing_feedback_reports_failure(monkeypatch, tmp_path):
    source = tmp_path / "source.png"
    source.write_bytes(b"image")

    def fail_processing(*args, **kwargs):
        raise ValueError("internal processing detail")

    monkeypatch.setattr(whatsapp_webhook, "process_media", fail_processing)
    client = FakeWhatsAppClient()

    asyncio.run(
        whatsapp_webhook._run_command(
            client, "5511999999999", "image", source, MakeCommand()
        )
    )

    assert [kind for kind, _ in client.messages] == ["text", "text", "text"]
    assert client.messages[-1][1] == whatsapp_webhook.FEEDBACK_MESSAGES["failed"]
    assert "internal processing detail" not in client.messages[-1][1]


def test_processing_feedback_reports_sticker_delivery_failure(monkeypatch, tmp_path):
    sticker = tmp_path / "sticker.webp"
    source = tmp_path / "source.png"
    source.write_bytes(b"image")
    monkeypatch.setattr(
        whatsapp_webhook,
        "process_media",
        lambda *args, **kwargs: SimpleNamespace(
            sticker_path=sticker, audio_path=None
        ),
    )
    client = FakeWhatsAppClient(fail_sticker=True)

    asyncio.run(
        whatsapp_webhook._run_command(
            client, "5511999999999", "image", source, MakeCommand()
        )
    )

    assert [kind for kind, _ in client.messages] == ["text", "text", "sticker", "text"]
    assert client.messages[-1][1] == whatsapp_webhook.FEEDBACK_MESSAGES["failed"]


def test_feedback_delivery_failure_does_not_block_processing(monkeypatch, tmp_path):
    sticker = tmp_path / "sticker.webp"
    source = tmp_path / "source.png"
    source.write_bytes(b"image")
    monkeypatch.setattr(
        whatsapp_webhook,
        "process_media",
        lambda *args, **kwargs: SimpleNamespace(
            sticker_path=sticker, audio_path=None
        ),
    )

    class FeedbackUnavailableClient(FakeWhatsAppClient):
        async def send_text(self, to, body):
            raise RuntimeError("temporary WhatsApp error")

    client = FeedbackUnavailableClient()
    asyncio.run(
        whatsapp_webhook._run_command(
            client, "5511999999999", "image", source, MakeCommand()
        )
    )

    assert any(kind == "sticker" for kind, _ in client.messages)
