from pathlib import Path
import httpx
from app.config import settings

class WhatsAppClient:
    def __init__(self):
        if not settings.whatsapp_token or not settings.whatsapp_phone_number_id:
            raise RuntimeError("Configure WHATSAPP_TOKEN e WHATSAPP_PHONE_NUMBER_ID.")
        self.base = f"https://graph.facebook.com/{settings.graph_api_version}"
        self.headers = {"Authorization": f"Bearer {settings.whatsapp_token}"}

    async def download_media(self, media_id: str) -> bytes:
        async with httpx.AsyncClient(timeout=60) as client:
            metadata = await client.get(f"{self.base}/{media_id}", headers=self.headers)
            metadata.raise_for_status()
            url = metadata.json()["url"]
            response = await client.get(url, headers=self.headers)
            response.raise_for_status()
            return response.content

    async def _upload(self, path: Path, mime: str) -> str:
        data = {
            "messaging_product": "whatsapp",
            "type": mime,
        }
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{self.base}/{settings.whatsapp_phone_number_id}/media",
                headers=self.headers,
                data=data,
                files={"file": (path.name, path.read_bytes(), mime)},
            )
            response.raise_for_status()
            return response.json()["id"]

    async def _send(self, payload: dict):
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self.base}/{settings.whatsapp_phone_number_id}/messages",
                headers={**self.headers, "Content-Type": "application/json"},
                json={"messaging_product": "whatsapp", **payload},
            )
            response.raise_for_status()
            return response.json()

    async def send_text(self, to: str, body: str):
        return await self._send({"to": to, "type": "text", "text": {"body": body}})

    async def send_sticker(self, to: str, path: Path):
        media_id = await self._upload(path, "image/webp")
        return await self._send({
            "to": to, "type": "sticker", "sticker": {"id": media_id}
        })

    async def send_audio(self, to: str, path: Path):
        media_id = await self._upload(path, "audio/ogg")
        return await self._send({
            "to": to, "type": "audio", "audio": {"id": media_id}
        })
