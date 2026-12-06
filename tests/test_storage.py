from pathlib import Path
from types import SimpleNamespace

import pytest

from app.utils import storage


class FakeBucket:
    def __init__(self):
        self.upload_calls = []
        self.download_result = b"downloaded-content"
        self.remove_calls = []

    def upload(self, **kwargs):
        kwargs["file_bytes"] = kwargs["file"].read()
        self.upload_calls.append(kwargs)
        return {"path": kwargs["path"]}

    def download(self, path):
        self.download_path = path
        return self.download_result

    def remove(self, paths):
        self.remove_calls.append(paths)
        return {}


class FakeClient:
    def __init__(self):
        self.bucket = FakeBucket()
        self.storage = self

    def from_(self, bucket_name):
        self.bucket_name = bucket_name
        return self.bucket


def test_get_supabase_client_requires_both_credentials(monkeypatch):
    monkeypatch.setattr(storage.settings, "supabase_url", "")
    monkeypatch.setattr(storage.settings, "supabase_secret_key", "")

    with pytest.raises(RuntimeError, match="SUPABASE_URL"):
        storage.get_supabase_client()


def test_upload_file_uses_private_bucket_and_detected_content_type(tmp_path, monkeypatch):
    source = tmp_path / "sample.png"
    source.write_bytes(b"png-data")
    client = FakeClient()
    monkeypatch.setattr(storage, "get_supabase_client", lambda: client)

    result = storage.upload_file(source, "incoming/sample.png")

    assert result == "incoming/sample.png"
    assert client.bucket_name == "pysticker-media"
    call = client.bucket.upload_calls[0]
    assert call["path"] == "incoming/sample.png"
    assert call["file_bytes"] == b"png-data"
    assert call["file_options"]["content-type"] == "image/png"


def test_upload_file_rejects_missing_and_oversized_files(tmp_path, monkeypatch):
    monkeypatch.setattr(storage.settings, "max_upload_mb", 0)
    missing = tmp_path / "missing.png"

    with pytest.raises(FileNotFoundError):
        storage.upload_file(missing, "incoming/missing.png")

    source = tmp_path / "large.bin"
    source.write_bytes(b"x")
    with pytest.raises(ValueError, match="configured limit"):
        storage.upload_file(source, "incoming/large.bin")


def test_download_file_writes_returned_bytes(tmp_path, monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(storage, "get_supabase_client", lambda: client)
    destination = tmp_path / "nested" / "result.webp"

    result = storage.download_file("generated/result.webp", destination)

    assert result == destination
    assert destination.read_bytes() == b"downloaded-content"
    assert client.bucket.download_path == "generated/result.webp"


def test_delete_file_uses_storage_api(tmp_path, monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(storage, "get_supabase_client", lambda: client)

    storage.delete_file("incoming/temporary.bin")

    assert client.bucket.remove_calls == [["incoming/temporary.bin"]]


@pytest.mark.parametrize(
    "object_path",
    ["", "/absolute.png", "../escape.png", "incoming/../escape.png",
     "incoming//empty.png", r"incoming\\escape.png"],
)
def test_storage_operations_reject_unsafe_object_paths(object_path):
    with pytest.raises(ValueError):
        storage._validate_object_path(object_path)
