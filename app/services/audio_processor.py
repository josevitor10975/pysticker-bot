from pathlib import Path
import subprocess

MAX_AUDIO_SECONDS = 10

def normalize_audio(source: Path, output: Path | None = None) -> Path:
    """Convert audio to mono Opus/Ogg, capped at 10 seconds.

    Requires FFmpeg installed and available on PATH.
    """
    output = output or source.with_suffix(".ogg")
    command = [
        "ffmpeg", "-y", "-i", str(source),
        "-t", str(MAX_AUDIO_SECONDS),
        "-vn", "-ac", "1", "-ar", "48000",
        "-c:a", "libopus", "-b:a", "64k",
        str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg falhou: {result.stderr[-1000:]}")
    return output
