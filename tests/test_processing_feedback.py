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

def setup_pipeline(monkeypatch, tmp_path, fail=False):
    sticker = tmp_path / "sticker.webp"
    sticker.write_bytes(b"webp")
    def download(object_path, destination):
        Path(destination).write_bytes(b"image")
        return Path(destination)
    monkeypatch.setattr(whatsapp_webhook, "download_incoming_media", download)
    monkeypatch.setattr(whatsapp_webhook, "cleanup_job_files", lambda paths: None)
    def process(*args, **kwargs):
        if fail:
            raise ValueError("internal processing detail")
        return SimpleNamespace(sticker_path=sticker, audio_path=None)
    monkeypatch.setattr(whatsapp_webhook, "process_media", process)
    monkeypatch.setattr(whatsapp_webhook, "upload_generated_media", lambda *a, **k: "generated/job/sticker.webp")

def execute(client):
    asyncio.run(whatsapp_webhook._run_command(client, "5511999999999", "image", "incoming/job/source.bin", "job", MakeCommand()))

def test_processing_feedback_reports_success(monkeypatch, tmp_path):
    setup_pipeline(monkeypatch, tmp_path)
    client = FakeWhatsAppClient()
    execute(client)
    assert [kind for kind, _ in client.messages] == ["text", "text", "sticker", "text"]
    assert [body for kind, body in client.messages if kind == "text"] == [whatsapp_webhook.FEEDBACK_MESSAGES[x] for x in ("received", "processing", "completed")]

def test_processing_feedback_reports_failure(monkeypatch, tmp_path):
    setup_pipeline(monkeypatch, tmp_path, fail=True)
    client = FakeWhatsAppClient()
    execute(client)
    assert [kind for kind, _ in client.messages] == ["text", "text", "text"]
    assert client.messages[-1][1] == whatsapp_webhook.FEEDBACK_MESSAGES["failed"]
    assert "internal processing detail" not in client.messages[-1][1]

def test_processing_feedback_reports_sticker_delivery_failure(monkeypatch, tmp_path):
    setup_pipeline(monkeypatch, tmp_path)
    client = FakeWhatsAppClient(fail_sticker=True)
    execute(client)
    assert [kind for kind, _ in client.messages] == ["text", "text", "sticker", "text"]
    assert client.messages[-1][1] == whatsapp_webhook.FEEDBACK_MESSAGES["failed"]

def test_feedback_delivery_failure_does_not_block_processing(monkeypatch, tmp_path):
    setup_pipeline(monkeypatch, tmp_path)
    class FeedbackUnavailableClient(FakeWhatsAppClient):
        async def send_text(self, to, body):
            raise RuntimeError("temporary WhatsApp error")
    client = FeedbackUnavailableClient()
    execute(client)
    assert any(kind == "sticker" for kind, _ in client.messages)
