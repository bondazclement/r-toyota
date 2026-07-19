import io
from pathlib import Path

import pytest
from orphee_common.blobstore import BlobMissingError, FsBlobStore


def test_put_get_roundtrip(tmp_path: Path) -> None:
    store = FsBlobStore(tmp_path)
    payload = b"orph\x00\x01binaire" * 1000
    blob_hash = store.put_bytes(payload)
    assert len(blob_hash) == 64
    assert store.exists(blob_hash)
    assert store.size(blob_hash) == len(payload)
    with store.open(blob_hash) as handle:
        assert handle.read() == payload
    # Arborescence ab/cd/hash, hors racine web.
    assert store.path_of(blob_hash).parent.parent.name == blob_hash[:2]


def test_idempotent_and_content_addressed(tmp_path: Path) -> None:
    store = FsBlobStore(tmp_path)
    h1 = store.put_bytes(b"identique")
    h2 = store.put_stream(io.BytesIO(b"identique"))
    h3 = store.put_bytes(b"different")
    assert h1 == h2
    assert h1 != h3
    assert sorted([h1, h3]) == sorted(store.iter_hashes())


def test_missing_and_invalid(tmp_path: Path) -> None:
    store = FsBlobStore(tmp_path)
    with pytest.raises(BlobMissingError):
        store.open("0" * 64)
    with pytest.raises(ValueError):
        store.path_of("pas-un-hash")
    with pytest.raises(ValueError):
        store.path_of("../" * 21 + "x")  # traversée impossible


def test_signing(tmp_path: Path) -> None:
    import time

    from orphee_common.signing import make_signature, verify_signature

    exp = int(time.time()) + 60
    sig = make_signature("secret", "blobs/abc", exp)
    assert verify_signature("secret", "blobs/abc", exp, sig)
    assert not verify_signature("secret", "blobs/autre", exp, sig)
    assert not verify_signature("autre-secret", "blobs/abc", exp, sig)
    assert not verify_signature("secret", "blobs/abc", int(time.time()) - 1, sig)
