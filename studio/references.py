import json
import re
import shutil
from pathlib import Path

from .media import VIDEO_TYPES, copy_upload, probe
from .store import db, decode, dump, enqueue, now, one, path, relative, uid


def ingest(upload, source, rights, tags):
    name = re.split(r"[/\\]", upload.filename or "")[-1][:200]
    suffix = Path(name).suffix.lower()
    if suffix not in VIDEO_TYPES:
        raise ValueError("Choose an MP4, MOV or WebM video.")
    if not rights.strip():
        raise ValueError("Record the applicable usage rights before importing.")
    key = uid()
    directory = path(f"refs/{key}")
    original = directory / ("original" + suffix)
    keep = False
    try:
        digest = copy_upload(upload.file, original)
        with db() as connection:
            existing = connection.execute("SELECT id FROM refs WHERE hash=?", (digest,)).fetchone()
            if existing:
                return {"id": existing["id"], "duplicate": True, "name": name}
        meta = probe(original, check_type=True)
        with db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute("SELECT id FROM refs WHERE hash=?", (digest,)).fetchone()
            if existing:
                return {"id": existing["id"], "duplicate": True, "name": name}
            connection.execute(
                "INSERT INTO refs VALUES(?,?,?,?,?,?,?,?,?)",
                (key, digest, name, relative(original), source.strip() or "Local upload",
                 rights.strip(), dump(tags), dump(meta), now()),
            )
            job = enqueue("analyze", key, connection=connection)
        keep = True
        return {"id": key, "job": job, "duplicate": False, "name": name}
    finally:
        if not keep and directory.exists():
            shutil.rmtree(directory)


def delete_reference(key):
    ref = one("SELECT * FROM refs WHERE id=?", (key,))
    if not ref:
        return False
    remove_folders = [f"refs/{key}"]
    remove_logs = []
    with db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        candidates = [decode(item) for item in connection.execute("SELECT * FROM candidates")]
        derived = [item for item in candidates if item["evidence"].get("reference") == key]
        dataset_jobs = [decode(item) for item in connection.execute("SELECT * FROM jobs WHERE kind='dataset'")]
        linked_datasets = {item["target"] for item in dataset_jobs
                           if any(scene.startswith(key + "-") for scene in item["payload"].get("scenes", []))}
        targets = [key, *[item["id"] for item in derived], *linked_datasets]
        params = ",".join("?" for _ in targets)
        jobs = connection.execute(f"SELECT id,status FROM jobs WHERE target IN ({params})", targets).fetchall()
        if any(item["status"] in {"queued", "running", "cancelling"} for item in jobs):
            raise ValueError("Cancel active jobs for this reference before deleting it.")
        remove_logs.extend(item["id"] for item in jobs)
        connection.execute(f"DELETE FROM jobs WHERE target IN ({params})", targets)
        connection.execute("DELETE FROM provider_quotes WHERE target=?", (key,))
        for item in candidates:
            evidence = item["evidence"]
            if evidence.get("reference") == key:
                if item["status"] == "approved":
                    remaining = [example for example in evidence.get("examples", [])
                                 if example["reference"] != key]
                    other = {**remaining[0], "examples":remaining,"reference_removed":True,
                             "references":[ref for ref in evidence.get("references",[]) if ref!=key],
                             "approved_version":evidence.get("approved_version")} if remaining else {
                                 "reference_removed":True,
                             }
                    connection.execute("UPDATE candidates SET evidence=? WHERE id=?",
                                       (dump(other), item["id"]))
                else:
                    remove_folders.append(f"demos/{item['id']}")
                    connection.execute("DELETE FROM candidates WHERE id=?", (item["id"],))
            elif any(match["scene"].startswith(key + "-") for match in evidence.get("similar", [])):
                evidence["similar"] = [match for match in evidence["similar"]
                                       if not match["scene"].startswith(key + "-")]
                connection.execute("UPDATE candidates SET evidence=? WHERE id=?", (dump(evidence), item["id"]))
            elif key in evidence.get("references", []):
                evidence["references"] = [ref for ref in evidence["references"] if ref!=key]
                evidence["examples"] = [example for example in evidence.get("examples", [])
                                        if example["reference"] != key]
                connection.execute("UPDATE candidates SET evidence=? WHERE id=?",(dump(evidence),item["id"]))
        remove_folders.extend(f"datasets/{target}" for target in linked_datasets)
        for item in connection.execute("SELECT id,storyboard FROM generation"):
            storyboard = json.loads(item["storyboard"])
            matches = storyboard.get("retrieval", [])
            if any(match.get("ref") == key for match in matches):
                storyboard["retrieval"] = [match for match in matches if match.get("ref") != key]
                for scene in storyboard["scenes"]:
                    scene["retrieval"] = [match for match in scene.get("retrieval", []) if match.get("ref") != key]
                connection.execute("UPDATE generation SET storyboard=? WHERE id=?", (dump(storyboard), item["id"]))
        connection.execute("DELETE FROM styles WHERE id=?", (key,))
        connection.execute("DELETE FROM refs WHERE id=?", (key,))
    for location in remove_folders:
        directory = path(location)
        if directory.is_dir():
            shutil.rmtree(directory)
    for job in remove_logs:
        path(f"logs/{job}.log").unlink(missing_ok=True)
    return True
