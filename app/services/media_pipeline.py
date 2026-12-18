from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.services.audio_processor import normalize_audio
from app.services.background_remover import remove_background
from app.services.image_processor import create_sticker
from app.services.video_processor import (
    create_animated_sticker,
    extract_audio,
    has_audio,
)


@dataclass(frozen=True)
class MediaResult:
    sticker_path: Path
    animated: bool
    audio_path: Path | None = None


def process_media(
    source: Path,
    media_type: str,
    *,
    include_audio: bool = False,
    clean: bool = False,
) -> MediaResult:
    if media_type == "image":
        if include_audio:
            raise ValueError("Áudio só pode ser solicitado para vídeos.")
        processed = source
        if clean:
            if not settings.enable_background_removal:
                raise ValueError("A remoção de fundo está desativada no servidor.")
            processed = remove_background(source)
        return MediaResult(create_sticker(processed), False)

    if media_type == "video":
        if clean:
            raise ValueError(".make .clean funciona somente com imagens.")
        if include_audio and not has_audio(source):
            raise ValueError(
                ".make .sound exige um vídeo com faixa de áudio válida."
            )

        sticker = create_animated_sticker(
            source, max_seconds=settings.max_video_seconds
        )
        audio_path = None
        if include_audio:
            extracted = extract_audio(
                source, source.with_suffix(".extracted.ogg")
            )
            if extracted is None:
                raise ValueError(
                    ".make .sound não conseguiu extrair uma faixa de áudio válida."
                )
            audio_path = normalize_audio(
                extracted, source.with_suffix(".audio.ogg")
            )
            if not audio_path or not Path(audio_path).is_file():
                raise ValueError(
                    ".make .sound não conseguiu normalizar a faixa de áudio."
                )
        return MediaResult(sticker, True, audio_path)

    raise ValueError("Formato não suportado. Envie uma imagem ou vídeo.")
