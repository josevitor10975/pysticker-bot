from pathlib import Path

import pytest

from app.tasks import media


def test_process_image_task_downloads_processes_and_uploads(monkeypatch):
    calls = []
    expected_sticker = Path("sticker.webp")

    def fake_download(object_path, destination):
        calls.append(("download", object_path))
        Path(destination).write_bytes(b"image")
        return Path(destination)

    def fake_process(source, media_type, *, clean=False):
        calls.append(("process", media_type, clean, Path(source).read_bytes()))
        return type("Result", (), {"sticker_path": expected_sticker})()

    def fake_upload(local_path, job_id, media_kind):
        calls.append(("upload", local_path, job_id, media_kind))
        return f"generated/{job_id}/sticker.webp"

    monkeypatch.setattr(media, "download_incoming_media", fake_download)
    monkeypatch.setattr(media, "process_media", fake_process)
    monkeypatch.setattr(media, "upload_generated_media", fake_upload)

    result = media.process_image_task.apply(
        args=["job-123", "incoming/job-123/media-456.bin"],
        kwargs={"clean": True},
    ).get()

    assert result["media_type"] == "image"
    assert result["output_object"] == "generated/job-123/sticker.webp"
    assert calls[1] == ("process", "image", True, b"image")
    assert calls[2] == ("upload", expected_sticker, "job-123", "sticker")


def test_process_audio_task_downloads_normalizes_and_uploads(monkeypatch):
    calls = []
    expected_output = Path("audio.ogg")

    def fake_download(object_path, destination):
        calls.append(("download", object_path))
        Path(destination).write_bytes(b"original-ogg")
        return Path(destination)

    def fake_normalize(source, output):
        calls.append(("normalize", Path(source).read_bytes(), output.suffix))
        Path(output).write_bytes(b"normalized-opus")
        return Path(output)

    def fake_upload(local_path, job_id, media_kind):
        calls.append(("upload", Path(local_path).read_bytes(), job_id, media_kind))
        return f"generated/{job_id}/audio.ogg"

    monkeypatch.setattr(media, "download_incoming_media", fake_download)
    monkeypatch.setattr(media, "normalize_audio", fake_normalize)
    monkeypatch.setattr(media, "upload_generated_media", fake_upload)

    result = media.process_audio_task.apply(
        args=["job-123", "incoming/job-123/media-456.bin"]
    ).get()

    assert result == {
        "status": "processed",
        "job_id": "job-123",
        "media_type": "audio",
        "input_object": "incoming/job-123/media-456.bin",
        "output_object": "generated/job-123/audio.ogg",
    }
    assert calls[0] == ("download", "incoming/job-123/media-456.bin")
    assert calls[1] == ("normalize", b"original-ogg", ".ogg")
    assert calls[2] == ("upload", b"normalized-opus", "job-123", "audio")


@pytest.mark.parametrize(
    ("job_id", "input_object"),
    [
        ("../other", "incoming/../other/source.bin"),
        ("job-1", "generated/job-1/sticker.webp"),
        ("job-1", "incoming/job-2/source.bin"),
        ("job-1", "incoming/job-1/../source.bin"),
        ("job-1", "incoming/job-1\\source.bin"),
    ],
)
def test_media_tasks_reject_invalid_object_scope(job_id, input_object):
    with pytest.raises(ValueError):
        media.process_image_task.apply(args=[job_id, input_object]).get(propagate=True)
    with pytest.raises(ValueError):
        media.process_audio_task.apply(args=[job_id, input_object]).get(propagate=True)
        media.process_video_task.apply(args=[job_id, input_object]).get(propagate=True)


def test_media_tasks_have_expected_celery_names():
    assert media.process_image_task.name == "app.tasks.media.process_image"
    assert media.process_audio_task.name == "app.tasks.media.process_audio"
    assert media.process_video_task.name == "app.tasks.media.process_video"

def test_process_video_task_persists_sticker_and_optional_audio(monkeypatch):
    calls = []
    sticker = Path('sticker.webp')
    audio = Path('audio.ogg')
    def download(obj, dest):
        calls.append(('download', obj))
        Path(dest).write_bytes(b'video')
    def process(source, kind, *, include_audio=False):
        calls.append(('process', kind, include_audio, Path(source).read_bytes()))
        return type('Result', (), {'sticker_path': sticker, 'audio_path': audio if include_audio else None, 'animated': True})()
    def upload(path, job, kind):
        calls.append(('upload', path, job, kind))
        return f'generated/{job}/' + ('sticker.webp' if kind == 'sticker' else 'audio.ogg')
    monkeypatch.setattr(media, 'download_incoming_media', download)
    monkeypatch.setattr(media, 'process_media', process)
    monkeypatch.setattr(media, 'upload_generated_media', upload)
    result = media.process_video_task.apply(args=['job-123', 'incoming/job-123/source.bin']).get()
    assert result['media_type'] == 'video'
    assert result['output_object'] == 'generated/job-123/sticker.webp'
    assert result['audio_object'] is None
    assert result['animated'] is True
    assert calls[1] == ('process', 'video', False, b'video')
    assert calls[2] == ('upload', sticker, 'job-123', 'sticker')

def test_process_video_task_without_audio(monkeypatch):
    monkeypatch.setattr(media, 'download_incoming_media', lambda obj, dest: Path(dest).write_bytes(b'video'))
    process_calls = []
    monkeypatch.setattr(media, 'process_media', lambda source, kind, *, include_audio=False: process_calls.append(include_audio) or type('Result', (), {'sticker_path': Path('sticker.webp'), 'audio_path': None, 'animated': True})())
    uploads = []
    monkeypatch.setattr(media, 'upload_generated_media', lambda path, job, kind: uploads.append(kind) or f'generated/{job}/sticker.webp')
    result = media.process_video_task.apply(args=['job-123', 'incoming/job-123/source.bin']).get()
    assert result['audio_object'] is None
    assert uploads == ['sticker']
    assert process_calls == [False]



@pytest.mark.parametrize("task_name", ["image", "audio", "video"])
def test_media_tasks_update_job_context_lifecycle(monkeypatch, task_name):
    states = []
    monkeypatch.setattr(
        media,
        "_update_job_context",
        lambda job_id, status, output_objects=None: states.append(
            (job_id, status, output_objects)
        ),
    )
    monkeypatch.setattr(
        media,
        "download_incoming_media",
        lambda object_path, destination: Path(destination).write_bytes(b"media"),
    )
    monkeypatch.setattr(
        media,
        "process_media",
        lambda *args, **kwargs: type(
            "Result",
            (),
            {"sticker_path": Path("sticker.webp"), "audio_path": None},
        )(),
    )
    monkeypatch.setattr(
        media,
        "normalize_audio",
        lambda source, output: Path(output).write_bytes(b"audio"),
    )
    monkeypatch.setattr(
        media,
        "upload_generated_media",
        lambda path, job_id, kind: f"generated/{job_id}/{kind}",
    )

    task = {
        "image": media.process_image_task,
        "audio": media.process_audio_task,
        "video": media.process_video_task,
    }[task_name]
    task.apply(args=["job-lifecycle", "incoming/job-lifecycle/source.bin"]).get()

    assert states[0] == ("job-lifecycle", "processing", None)
    assert states[1][0:2] == ("job-lifecycle", "completed")
    assert states[1][2]


def test_media_task_marks_context_failed_when_processing_raises(monkeypatch):
    states = []
    monkeypatch.setattr(
        media,
        "_update_job_context",
        lambda job_id, status, output_objects=None: states.append((job_id, status)),
    )
    monkeypatch.setattr(
        media,
        "download_incoming_media",
        lambda object_path, destination: Path(destination).write_bytes(b"media"),
    )
    monkeypatch.setattr(
        media,
        "process_media",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("processing failed")),
    )

    result = media.process_image_task.apply(
        args=["job-failed", "incoming/job-failed/source.bin"]
    )

    assert result.failed()
    assert states == [
        ("job-failed", "processing"),
        ("job-failed", "failed"),
    ]


def test_process_video_task_sound_uploads_both_outputs(monkeypatch, tmp_path):
    sticker = Path("sticker.webp")
    audio = tmp_path / "audio.ogg"
    audio.write_bytes(b"opus")
    calls = []

    monkeypatch.setattr(
        media,
        "download_incoming_media",
        lambda obj, dest: Path(dest).write_bytes(b"video"),
    )

    def process(source, media_type, *, include_audio=False):
        calls.append(include_audio)
        return type("Result", (), {
            "sticker_path": sticker,
            "audio_path": audio if include_audio else None,
            "animated": True,
        })()

    monkeypatch.setattr(media, "process_media", process)
    monkeypatch.setattr(
        media,
        "upload_generated_media",
        lambda path, job, kind: f"generated/{job}/" + ("sticker.webp" if kind == "sticker" else "audio.ogg"),
    )

    result = media.process_video_task.apply(
        args=["job-sound", "incoming/job-sound/source.bin"],
        kwargs={"include_audio": True},
    ).get()

    assert calls == [True]
    assert result["include_audio"] is True
    assert result["output_object"] == "generated/job-sound/sticker.webp"
    assert result["audio_object"] == "generated/job-sound/audio.ogg"


def test_process_video_task_sound_fails_if_audio_output_missing(monkeypatch):
    monkeypatch.setattr(
        media,
        "download_incoming_media",
        lambda obj, dest: Path(dest).write_bytes(b"video"),
    )
    monkeypatch.setattr(
        media,
        "process_media",
        lambda *args, **kwargs: type("Result", (), {
            "sticker_path": Path("sticker.webp"),
            "audio_path": None,
            "animated": True,
        })(),
    )

    with pytest.raises(ValueError, match="exige áudio válido"):
        media.process_video_task.apply(
            args=["job-no-audio", "incoming/job-no-audio/source.bin"],
            kwargs={"include_audio": True},
        ).get(propagate=True)


def test_process_video_task_sound_uploads_both_outputs(monkeypatch, tmp_path):
    sticker = Path("sticker.webp")
    audio = tmp_path / "audio.ogg"
    audio.write_bytes(b"opus")
    calls = []

    monkeypatch.setattr(
        media,
        "download_incoming_media",
        lambda obj, dest: Path(dest).write_bytes(b"video"),
    )

    def process(source, media_type, *, include_audio=False):
        calls.append(include_audio)
        return type("Result", (), {
            "sticker_path": sticker,
            "audio_path": audio if include_audio else None,
            "animated": True,
        })()

    monkeypatch.setattr(media, "process_media", process)
    monkeypatch.setattr(
        media,
        "upload_generated_media",
        lambda path, job, kind: f"generated/{job}/" + ("sticker.webp" if kind == "sticker" else "audio.ogg"),
    )

    result = media.process_video_task.apply(
        args=["job-sound", "incoming/job-sound/source.bin"],
        kwargs={"include_audio": True},
    ).get()

    assert calls == [True]
    assert result["include_audio"] is True
    assert result["output_object"] == "generated/job-sound/sticker.webp"
    assert result["audio_object"] == "generated/job-sound/audio.ogg"


def test_process_video_task_sound_fails_if_audio_output_missing(monkeypatch):
    monkeypatch.setattr(
        media,
        "download_incoming_media",
        lambda obj, dest: Path(dest).write_bytes(b"video"),
    )
    monkeypatch.setattr(
        media,
        "process_media",
        lambda *args, **kwargs: type("Result", (), {
            "sticker_path": Path("sticker.webp"),
            "audio_path": None,
            "animated": True,
        })(),
    )

    with pytest.raises(ValueError, match="exige áudio válido"):
        media.process_video_task.apply(
            args=["job-no-audio", "incoming/job-no-audio/source.bin"],
            kwargs={"include_audio": True},
        ).get(propagate=True)
