from io import BytesIO
from zipfile import ZipFile

import pytest

from studio import store
from studio.archives import backup, import_zip


def build_pack(*members):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, content in members:
            archive.writestr(name, content)
    return BytesIO(buffer.getvalue())


def test_import_preserves_provenance_and_never_loads_code(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    store.init()
    pack = build_pack(("styles/Space.json", '{"name":"Space","palette":["#d3fa8d"]}'),
                      ("annotations.csv", "scene,note\n1,Estimate\n"),
                      ("instructions.py", "raise RuntimeError('Never execute this file')"))
    result = import_zip(pack, "reference pack.zip")
    assert result["manifest"]["styles"] == 1
    assert result["manifest"]["members"][1]["records"] == 1
    style = store.one("SELECT * FROM styles")
    assert style["data"]["origin"]["archive"] == result["id"]
    pack.seek(0)
    assert import_zip(pack, "another name.zip")["duplicate"]
    with pytest.raises(ValueError, match="non-portable"):
        import_zip(build_pack(("../anything.py", "x")), "unsafe.zip")


def test_backup_round_trip(tmp_path, monkeypatch):
    original = tmp_path / "original"
    monkeypatch.setattr(store, "DATA", original)
    store.init()
    import_zip(build_pack(("style.json", '{"name":"Ink","palette":["#e1a289"]}')), "art.zip")
    package = tmp_path / "studio.zip"
    backup(package)
    monkeypatch.setattr(store, "DATA", tmp_path / "restored")
    store.init()
    with package.open("rb") as source:
        assert import_zip(source, package.name)["restored"]
    restored = store.one("SELECT * FROM imports")
    assert store.path(f"imports/{restored['id']}/style.json").is_file()
    assert store.one("SELECT * FROM styles")["name"] == "Ink"
