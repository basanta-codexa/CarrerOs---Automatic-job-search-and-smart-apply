import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

_EXTENSION_RE = re.compile(r"[a-z0-9]{1,10}")
_KEY_RE = re.compile(r"[a-f0-9]{32}\.[a-z0-9]{1,10}")


class InvalidStorageKeyError(ValueError):
    """Raised when a storage key is malformed or attempts path traversal."""


@dataclass(frozen=True)
class StoredFile:
    key: str
    sha256: str
    size: int


class LocalFileStorage:
    """Stores files under a private root directory using generated keys."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def save_bytes(self, data: bytes, *, extension: str) -> StoredFile:
        normalized = extension.lower().lstrip(".")
        if not _EXTENSION_RE.fullmatch(normalized):
            raise ValueError(f"invalid file extension: {extension!r}")
        key = f"{uuid.uuid4().hex}.{normalized}"
        self._path_for(key).write_bytes(data)
        return StoredFile(
            key=key,
            sha256=hashlib.sha256(data).hexdigest(),
            size=len(data),
        )

    def read_bytes(self, key: str) -> bytes:
        return self._path_for(key).read_bytes()

    def path(self, key: str) -> Path:
        return self._path_for(key)

    def delete(self, key: str) -> None:
        self._path_for(key).unlink(missing_ok=True)

    def _path_for(self, key: str) -> Path:
        if not _KEY_RE.fullmatch(key):
            raise InvalidStorageKeyError(f"invalid storage key: {key!r}")
        path = (self.root / key).resolve()
        if path.parent != self.root:
            raise InvalidStorageKeyError(f"storage key escapes root: {key!r}")
        return path
