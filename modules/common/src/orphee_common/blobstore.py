"""BlobStore — stockage binaire adressé par contenu blake3 (SPEC §3.3, M1-1.1).

Interface pensée S3-compatible (put/get/exists/open) pour une bascule MinIO
sans toucher aux modules. L'implémentation filesystem range les blobs hors
racine web sous `ab/cd/abcd…` (SPEC §11).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO, Protocol, runtime_checkable

import blake3

_CHUNK = 1024 * 1024


def hash_stream(stream: BinaryIO) -> str:
    """blake3 hexadécimal d'un flux (lu par morceaux, position non restaurée)."""
    hasher = blake3.blake3()
    while chunk := stream.read(_CHUNK):
        hasher.update(chunk)
    return hasher.hexdigest()


@runtime_checkable
class BlobStore(Protocol):
    """Capacité `storage.blob` (voir module.toml des consommateurs)."""

    def put_stream(self, stream: BinaryIO) -> str:
        """Stocke le flux, retourne son hash blake3 (idempotent)."""
        ...

    def put_bytes(self, data: bytes) -> str: ...

    def put_file(self, path: Path) -> str: ...

    def exists(self, blob_hash: str) -> bool: ...

    def open(self, blob_hash: str) -> BinaryIO: ...

    def path_of(self, blob_hash: str) -> Path:
        """Chemin local du blob (lecture seule ; spécifique à l'impl. filesystem)."""
        ...

    def size(self, blob_hash: str) -> int: ...


class BlobMissingError(FileNotFoundError):
    pass


class FsBlobStore:
    """Filesystem adressé par contenu. Écriture atomique (tmp + rename)."""

    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "tmp").mkdir(parents=True, exist_ok=True)

    def _path(self, blob_hash: str) -> Path:
        if len(blob_hash) != 64 or not all(c in "0123456789abcdef" for c in blob_hash):
            raise ValueError(f"hash blake3 invalide : {blob_hash!r}")
        return self.root / blob_hash[:2] / blob_hash[2:4] / blob_hash

    def put_stream(self, stream: BinaryIO) -> str:
        import os
        import tempfile

        hasher = blake3.blake3()
        fd, tmp_name = tempfile.mkstemp(dir=self.root / "tmp")
        try:
            with os.fdopen(fd, "wb") as tmp:
                while chunk := stream.read(_CHUNK):
                    hasher.update(chunk)
                    tmp.write(chunk)
            blob_hash = hasher.hexdigest()
            target = self._path(blob_hash)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                Path(tmp_name).unlink()
            else:
                Path(tmp_name).replace(target)
            return blob_hash
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise

    def put_bytes(self, data: bytes) -> str:
        import io

        return self.put_stream(io.BytesIO(data))

    def put_file(self, path: Path) -> str:
        with path.open("rb") as stream:
            return self.put_stream(stream)

    def exists(self, blob_hash: str) -> bool:
        return self._path(blob_hash).is_file()

    def open(self, blob_hash: str) -> BinaryIO:
        try:
            return self._path(blob_hash).open("rb")
        except FileNotFoundError as exc:
            raise BlobMissingError(blob_hash) from exc

    def path_of(self, blob_hash: str) -> Path:
        path = self._path(blob_hash)
        if not path.is_file():
            raise BlobMissingError(blob_hash)
        return path

    def size(self, blob_hash: str) -> int:
        return self.path_of(blob_hash).stat().st_size

    def iter_hashes(self) -> Iterator[str]:
        for path in self.root.glob("??/??/*"):
            if path.is_file():
                yield path.name
