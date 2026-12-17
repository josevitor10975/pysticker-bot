from pathlib import Path
import pytest
from app.services import storage_service

def test_upload_incoming_media_scopes_object_by_job(tmp_path, monkeypatch):
    source = tmp_path / "source.bin"; source.write_bytes(b"media")
    calls=[]
    monkeypatch.setattr(storage_service, "upload_file", lambda p, r, **k: calls.append((r,k)) or r)
    result=storage_service.upload_incoming_media(source,"job-1","media-1",content_type="image/png")
    assert result=="incoming/job-1/media-1.bin"
    assert calls[0][1]["content_type"]=="image/png"

def test_download_incoming_media_rejects_other_prefixes(tmp_path):
    with pytest.raises(ValueError, match="incoming"):
        storage_service.download_incoming_media("generated/job/file.webp",tmp_path/"file")

@pytest.mark.parametrize(("kind","name","mime"),[("sticker","sticker.webp","image/webp"),("audio","audio.ogg","audio/ogg")])
def test_upload_generated_media_uses_expected_mime_and_path(tmp_path,monkeypatch,kind,name,mime):
    source=tmp_path/name; source.write_bytes(b"result"); calls=[]
    monkeypatch.setattr(storage_service,"upload_file",lambda p,r,**k:calls.append((r,k)) or r)
    assert storage_service.upload_generated_media(source,"job-1",kind)==f"generated/job-1/{name}"
    assert calls[0][1]["content_type"]==mime

def test_cleanup_job_files_deletes_known_prefixes(monkeypatch):
    deleted=[]
    monkeypatch.setattr(storage_service,"delete_file",deleted.append)
    storage_service.cleanup_job_files(["incoming/job/source.bin","generated/job/sticker.webp"])
    assert len(deleted)==2

def test_cleanup_rejects_unknown_prefix():
    with pytest.raises(ValueError,match="prefixes"):
        storage_service.cleanup_job_files(["other/file.bin"])


def test_download_generated_media_uses_job_scoped_known_output(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        storage_service,
        "download_file",
        lambda object_path, destination: calls.append((object_path, destination)) or Path(destination),
    )

    destination = tmp_path / "sticker.webp"
    result = storage_service.download_generated_media("job-123", "sticker", destination)

    assert result == destination
    assert calls == [("generated/job-123/sticker.webp", destination)]


@pytest.mark.parametrize("job_id,output_id", [
    ("../other", "sticker"),
    ("job-123", "../secret"),
    ("job-123", "unknown"),
])
def test_download_generated_media_rejects_invalid_identifiers(job_id, output_id, tmp_path):
    with pytest.raises(ValueError):
        storage_service.download_generated_media(job_id, output_id, tmp_path / "output")
