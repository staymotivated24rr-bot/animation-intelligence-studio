from io import BytesIO
from types import SimpleNamespace

import pytest

from studio import references, store


@pytest.fixture
def local_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    store.init()
    return tmp_path


def test_upload_validates_then_deduplicates(local_store, monkeypatch):
    monkeypatch.setattr(references, "probe", lambda file, **_: {"bytes": file.stat().st_size})
    def upload(name, payload):
        return SimpleNamespace(filename=name, file=BytesIO(payload))

    first = references.ingest(upload("example.mp4", b"fixture"), "original", "Own work", {})
    second = references.ingest(upload("duplicate.mov", b"fixture"), "", "Own work", {})
    assert second["duplicate"] and first["id"] == second["id"]
    assert store.one("SELECT * FROM jobs")["status"] == "queued"
    assert len(list((local_store / "refs").iterdir())) == 1
    with pytest.raises(ValueError, match="MP4"):
        references.ingest(upload("wrong.txt", b"bad"), "", "Own work", {})
