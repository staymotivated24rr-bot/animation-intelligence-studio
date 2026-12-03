import csv
import hashlib
import json
import re
import shutil
import stat
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from .media import copy_upload
from .store import db, dump, now, one, path, uid

TABLES = ("refs", "scenes", "styles", "candidates", "versions", "generation", "feedback", "imports", "jobs")
FOLDERS = {"refs", "renders", "demos", "imports", "checks", "datasets"}
LIMIT = 16 * 1024**3
TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,179}$")
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"{prefix}{i}" for prefix in ("COM", "LPT") for i in range(10))}


def member_name(name):
    parts = name.rstrip("/").split("/")
    if not parts or any(not TOKEN.fullmatch(part) or part.endswith((".", " "))
                        or part.split(".")[0].upper() in RESERVED for part in parts):
        raise ValueError("Archive contains an unsafe or non-portable path.")
    return PurePosixPath(*parts).as_posix()


def validate(archive):
    members, seen, total = [], set(), 0
    if len(archive.infolist()) > 60000:
        raise ValueError("Archive has too many entries.")
    for info in archive.infolist():
        name = member_name(info.filename)
        if (name.lower() in seen or info.flag_bits & 1
                or stat.S_ISLNK(info.external_attr >> 16)):
            raise ValueError("Archives cannot include duplicate paths, symlinks or encrypted entries.")
        seen.add(name.lower())
        total += info.file_size
        if total > LIMIT or info.file_size > 3 * 1024**3:
            raise ValueError("Archive exceeds the extracted size limit.")
        if not info.is_dir():
            members.append((name, info))
    return members


def sha256(file):
    with file.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def read_manifest(archive, info, max_bytes=24*1024**2):
    if info.file_size > max_bytes:
        raise ValueError("Archive metadata exceeds its size limit.")
    with archive.open(info) as stream:
        return stream.read().decode("utf-8-sig")


def inspect_document(name, info, archive):
    suffix = PurePosixPath(name).suffix.lower()
    if info.file_size > 8*1024**2:
        return None, None
    if suffix == ".json":
        content = json.loads(read_manifest(archive, info))
        return content, len(content) if isinstance(content, list) else None
    if suffix == ".csv":
        content = read_manifest(archive, info)
        return None, sum(1 for _ in csv.DictReader(content.splitlines()))
    return None, None


def import_zip(source, name, allow_restore=True):
    staging = path(f"staging/{uid()}/package.zip")
    try:
        digest = copy_upload(source, staging, limit=LIMIT)
        duplicate = one("SELECT id FROM imports WHERE hash=?", (digest,))
        if duplicate:
            return {**duplicate, "duplicate": True}
        with ZipFile(staging) as archive:
            members = validate(archive)
            lookup = dict(members)
            if "studio-backup.json" in lookup:
                if not allow_restore:
                    raise ValueError("Restore Studio backups explicitly through the upload page.")
                return restore(archive, lookup)
            return import_reference_pack(archive, members, name, digest, staging.parent)
    except (BadZipFile, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Invalid ZIP or malformed JSON metadata.") from error
    finally:
        shutil.rmtree(staging.parent, ignore_errors=True)


def import_reference_pack(archive, members, name, digest, staging):
    if not members:
        raise ValueError("The ZIP is empty.")
    entries, styles = [], []
    folder = staging / "assets"
    for filename, info in members:
        document, records = inspect_document(filename, info, archive)
        file = folder.joinpath(*PurePosixPath(filename).parts)
        with archive.open(info) as entry:
            checksum = copy_upload(entry, file, limit=LIMIT) if info.file_size else None
        if not info.file_size:
            file.parent.mkdir(exist_ok=True, parents=True)
            file.touch()
        entries.append({"name": filename, "bytes": info.file_size, "sha256": checksum, "records": records})
        if isinstance(document, dict) and "style" in filename.lower():
            profiles = document.get("styles", [document])
            if not isinstance(profiles, list):
                profiles = [document]
            for profile in profiles[:100]:
                if not isinstance(profile, dict):
                    continue
                # Leave other fields as source metadata rather than render them as instructions.
                palette = profile.get("palette", profile.get("colors", []))
                if not isinstance(palette, list):
                    palette = []
                colors = [color.get("hex") if isinstance(color, dict) else color for color in palette[:30]]
                colors = [color for color in colors if isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", color)]
                if colors:
                    styles.append((str(profile.get("name") or PurePosixPath(filename).stem)[:120], colors[:8], filename))
    record = {"mode": "Reference pack", "members": entries, "styles": len(styles),
              "interpretation": "File checksums and recognized profile colors validated. Annotations remain source claims."}
    key = uid()
    destination = path(f"imports/{key}")
    destination.parent.mkdir(exist_ok=True)
    with db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        duplicate = connection.execute("SELECT id FROM imports WHERE hash=?", (digest,)).fetchone()
        if duplicate:
            return {"id": duplicate["id"], "duplicate": True}
        folder.replace(destination)
        try:
            connection.execute("INSERT INTO imports VALUES(?,?,?,?,?)", (key, digest, name[:200], dump(record), now()))
            for title, palette, file in styles:
                data = {"palette": palette, "origin": {"archive": key, "sha256": digest, "file": file},
                        "status": "Imported source metadata"}
                connection.execute("INSERT INTO styles VALUES(?,?,?,?)", (uid(), title, dump(data), now()))
            connection.commit()
        except BaseException:
            shutil.rmtree(destination, ignore_errors=True)
            raise
    return {"id": key, "manifest": record}


def backup(output):
    with db() as connection, ZipFile(output, "w", allowZip64=True) as archive:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute(
            "SELECT 1 FROM jobs WHERE status IN ('queued','running','cancelling')"
        ).fetchone():
            raise ValueError("Wait for active jobs to finish or cancel them before exporting a consistent backup.")
        tables = {name: [dict(row) for row in connection.execute(f"SELECT * FROM {name}")] for name in TABLES}
        checksums = {}
        for prefix in FOLDERS:
            for file in sorted(path(prefix).rglob("*")):
                if not file.is_file() or file.is_symlink() or {"manim-cache", "_cache"} & set(file.parts):
                    continue
                suffix = file.name.lower()
                if suffix.endswith((".tmp", ".working.mp4", ".request.json")):
                    continue
                name = member_name(file.relative_to(path(".")).as_posix())
                checksums[name] = sha256(file)
                archive.write(file, arcname=f"assets/{name}", compress_type=ZIP_STORED)
        manifest = {"format": "animation-intelligence-studio/1", "tables": tables, "sha256": checksums}
        archive.writestr("studio-backup.json", dump(manifest), compress_type=ZIP_DEFLATED)


def restore(archive, members):
    manifest = json.loads(read_manifest(archive, members["studio-backup.json"], 256*1024**2))
    if not isinstance(manifest, dict) or manifest.get("format") != "animation-intelligence-studio/1":
        raise ValueError("Unsupported Studio backup version.")
    tables, checksums = manifest.get("tables"), manifest.get("sha256")
    if not isinstance(tables, dict) or set(tables) != set(TABLES) or not isinstance(checksums, dict):
        raise ValueError("The Studio backup manifest is incomplete.")
    if set(members) != {"studio-backup.json", *(f"assets/{name}" for name in checksums)}:
        raise ValueError("Backup members do not match the manifest.")
    staging = path(f"staging/{uid()}")
    restored = []
    try:
        for name, checksum in checksums.items():
            portable = PurePosixPath(member_name(name))
            if portable.parts[0] not in FOLDERS or len(portable.parts) < 2:
                raise ValueError("Invalid backup asset location.")
            file = staging.joinpath(*portable.parts)
            with archive.open(members[f"assets/{name}"]) as stream:
                calculated = copy_upload(stream, file, limit=LIMIT, allow_empty=True)
            if calculated != checksum:
                raise ValueError("A backup checksum does not match.")
        with db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if any(connection.execute(f"SELECT 1 FROM {name} LIMIT 1").fetchone()
                   for name in ("refs", "scenes", "styles", "candidates", "generation", "feedback", "imports")):
                raise ValueError("Restore a Studio backup into a fresh workspace. Reference packs can be merged.")
            if connection.execute("SELECT 1 FROM jobs WHERE status IN ('running','queued','cancelling')").fetchone():
                raise ValueError("Wait for the workspace jobs before restoring.")
            connection.execute("DELETE FROM jobs")
            connection.execute("DELETE FROM versions")
            for table in TABLES:
                columns = [row["name"] for row in connection.execute(f"PRAGMA table_info({table})")]
                entries = tables[table]
                if not isinstance(entries, list):
                    raise ValueError("A backup table has an invalid format.")
                for item in entries:
                    if not isinstance(item, dict) or set(item) != set(columns):
                        raise ValueError("A backup table has invalid fields.")
                    if table == "jobs":
                        item["status"] = item["status"] if item["status"] in {"done", "cancelled", "failed"} else "failed"
                        item["stage"] = "Restored history"
                        item["payload"] = "{}"
                        if item["kind"] not in {"analyze", "preview", "render", "candidate", "renderer", "gemini", "gemini_plan",
                                                "demo", "dataset", "learn", "scene_preview"}:
                            continue
                    connection.execute(
                        f"INSERT INTO {table} VALUES({','.join('?' for _ in columns)})",
                        tuple(item[column] for column in columns),
                    )
            if not connection.execute("SELECT 1 FROM versions LIMIT 1").fetchone():
                raise ValueError("Backup has no valid knowledge versions.")
            for prefix in FOLDERS:
                directory = staging / prefix
                if prefix == "checks" or not directory.exists():
                    continue
                for file in directory.rglob("*"):
                    if not file.is_file():
                        continue
                    destination = path(file.relative_to(staging))
                    if destination.exists():
                        if sha256(destination) == sha256(file):
                            continue
                        if prefix == "checks":
                            continue
                        raise ValueError("A local file conflicts with a backup asset.")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    file.replace(destination)
                    restored.append(destination)
            connection.commit()
        return {"restored": True, "references": len(tables["refs"]), "versions": len(tables["versions"])}
    except BaseException:
        for file in restored:
            file.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)
