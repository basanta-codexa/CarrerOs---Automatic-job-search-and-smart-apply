import hashlib

import pytest

from app.services.file_storage import InvalidStorageKeyError, LocalFileStorage


def test_save_and_read_roundtrip(tmp_path) -> None:
    storage = LocalFileStorage(tmp_path / "private")
    data = b"%PDF-1.4 fake resume bytes"

    stored = storage.save_bytes(data, extension=".PDF")

    assert stored.key.endswith(".pdf")
    assert stored.sha256 == hashlib.sha256(data).hexdigest()
    assert stored.size == len(data)
    assert storage.read_bytes(stored.key) == data
    assert storage.path(stored.key).is_file()


def test_same_content_gets_distinct_keys(tmp_path) -> None:
    storage = LocalFileStorage(tmp_path)

    first = storage.save_bytes(b"same", extension="pdf")
    second = storage.save_bytes(b"same", extension="pdf")

    assert first.key != second.key
    assert first.sha256 == second.sha256


@pytest.mark.parametrize(
    "bad_key",
    ["../secret.pdf", "..\\secret.pdf", "C:/Windows/win.ini", "not-a-key", ""],
)
def test_invalid_storage_keys_rejected(tmp_path, bad_key: str) -> None:
    storage = LocalFileStorage(tmp_path)

    with pytest.raises(InvalidStorageKeyError):
        storage.read_bytes(bad_key)


def test_invalid_extension_rejected(tmp_path) -> None:
    storage = LocalFileStorage(tmp_path)

    with pytest.raises(ValueError):
        storage.save_bytes(b"data", extension="../pdf")
