from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.services.audio_processor import normalize_audio
from app.services.background_remover import remove_background
from app.services.image_processor import create_sticker
from app.services.video_processor import (
    create_animated_sticker, extract_audio,
)


@dataclass(frozen=True)
class MediaResult:
    sticker_path: Path
    animated: bool
    audio_path: Path | None = None


def process_media(source: Path, media_type: str, *, silent: bool = False,
                  clean: bool = False) -> MediaResult:
    if media_type == "image":
        processed = source
        if clean:
            if not settings.enable_background_removal:
                raise ValueError("A remoção de fundo está desativada no servidor.")
            processed = remove_background(source)
        elif clean:
            raise ValueError(".make clean só funciona com imagens.")
        return MediaResult(create_sticker(processed), False)

    if media_type == "video":
        if clean:
            raise ValueError(".make clean só funciona com imagens.")
        sticker = create_animated_sticker(
            source, max_seconds=settings.max_video_seconds
        )
        audio_path = None
        if not silent:
            extracted = extract_audio(source, source.with_suffix(".extracted.ogg"))
            if extracted:
                audio_path = normalize_audio(extracted, source.with_suffix(".audio.ogg"))
        return MediaResult(sticker, True, audio_path)

    raise ValueError("Formato não suportado. Envie uma imagem ou vídeo.")
