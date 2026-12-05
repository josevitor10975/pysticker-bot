from pathlib import Path
import json
import subprocess

MAX_ANIMATED_BYTES = 500 * 1024


def _run(command: list[str]) -> subprocess.CompletedProcess:
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"FFmpeg/FFprobe falhou: {result.stderr[-1200:]}")
    return result


def has_audio(source: Path) -> bool:
    result = _run([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_type", "-of", "json", str(source),
    ])
    return bool(json.loads(result.stdout).get("streams"))


def extract_audio(source: Path, output: Path) -> Path | None:
    if not has_audio(source):
        return None
    output.parent.mkdir(parents=True, exist_ok=True)
    _run([
        "ffmpeg", "-y", "-i", str(source), "-t", "10", "-vn",
        "-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "64k",
        "-f", "ogg", str(output),
    ])
    return output


def create_animated_sticker(source: Path, output: Path | None = None,
                            max_seconds: int = 6) -> Path:
    output = output or source.with_name(source.stem + "-sticker.webp")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Try progressively smaller encodings while preserving the 512px canvas.
    for fps, quality in ((15, 65), (12, 55), (10, 45), (8, 35)):
        command = [
            "ffmpeg", "-y", "-i", str(source), "-t", str(max_seconds),
            "-an", "-vf",
            f"fps={fps},scale=512:512:force_original_aspect_ratio=decrease:flags=lanczos,"
            "pad=512:512:(ow-iw)/2:(oh-ih)/2:color=0x00000000,format=yuva420p",
            "-loop", "0", "-c:v", "libwebp", "-quality", str(quality),
            "-compression_level", "6", str(output),
        ]
        _run(command)
        if output.exists() and output.stat().st_size <= MAX_ANIMATED_BYTES:
            return output
    raise ValueError("O vídeo não coube no limite de 500 KB. Tente um vídeo menor ou com menos detalhes.")
