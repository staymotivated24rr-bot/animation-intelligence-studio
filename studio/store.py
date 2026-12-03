import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .bootstrap import ROOT

DATA = Path(os.environ.get("STUDIO_DATA", ROOT / "studio-data")).resolve()
SCHEMA = """
CREATE TABLE IF NOT EXISTS refs (
  id TEXT PRIMARY KEY, hash TEXT UNIQUE NOT NULL, name TEXT NOT NULL, file TEXT NOT NULL,
  source TEXT NOT NULL, rights TEXT NOT NULL, tags TEXT NOT NULL, meta TEXT NOT NULL,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, target TEXT NOT NULL, status TEXT NOT NULL,
  progress REAL NOT NULL, stage TEXT NOT NULL, error TEXT, payload TEXT NOT NULL,
  created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(status, created);
CREATE TABLE IF NOT EXISTS scenes (
  id TEXT PRIMARY KEY, ref TEXT NOT NULL REFERENCES refs(id) ON DELETE CASCADE,
  idx INTEGER NOT NULL, start REAL NOT NULL, end REAL NOT NULL, image TEXT NOT NULL,
  observations TEXT NOT NULL, vector TEXT NOT NULL, UNIQUE(ref, idx)
);
CREATE TABLE IF NOT EXISTS styles (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, data TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS candidates (
  id TEXT PRIMARY KEY, family TEXT NOT NULL, status TEXT NOT NULL, spec TEXT NOT NULL,
  evidence TEXT NOT NULL, result TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, parent INTEGER REFERENCES versions(id),
  active TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS generation (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, version INTEGER NOT NULL REFERENCES versions(id),
  storyboard TEXT NOT NULL, options TEXT NOT NULL, preview TEXT, video TEXT, evaluation TEXT,
  benchmark TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
  id TEXT PRIMARY KEY, generation TEXT NOT NULL REFERENCES generation(id),
  scores TEXT NOT NULL, score REAL NOT NULL, seconds REAL, note TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS imports (
  id TEXT PRIMARY KEY, hash TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  manifest TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS provider_quotes (
  id TEXT PRIMARY KEY, target TEXT NOT NULL, snapshot TEXT NOT NULL,
  expires REAL NOT NULL, used INTEGER NOT NULL DEFAULT 0
);
"""
JSON_KEYS = {
    "tags", "meta", "payload", "observations", "vector", "data", "spec", "evidence",
    "result", "active", "storyboard", "options", "evaluation", "scores", "manifest",
}


def uid():
    return uuid.uuid4().hex


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


@contextmanager
def db():
    DATA.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATA / "studio.sqlite3", timeout=20)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init():
    with db() as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.executescript(SCHEMA)
        connection.execute(
            "INSERT OR IGNORE INTO versions VALUES(1,NULL,'{}','Initial primitive library',?)",
            (now(),),
        )


def decode(row):
    if row is None:
        return None
    return {
        key: json.loads(row[key]) if key in JSON_KEYS and row[key] is not None else row[key]
        for key in row.keys()
    }


def rows(sql, args=()):
    with db() as connection:
        return [decode(row) for row in connection.execute(sql, args)]


def one(sql, args=()):
    with db() as connection:
        return decode(connection.execute(sql, args).fetchone())


def write(sql, args=()):
    with db() as connection:
        connection.execute(sql, args)


def path(relative):
    result = (DATA / relative).resolve()
    if not result.is_relative_to(DATA):
        raise ValueError("Invalid storage path.")
    return result


def relative(file):
    return file.resolve().relative_to(DATA).as_posix()


def atomic_json(file, contents):
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(file.name + "." + uid() + ".tmp")
    temporary.write_text(dump(contents), encoding="utf-8")
    temporary.replace(file)


def enqueue(kind, target, payload=None, connection=None):
    if connection is None:
        with db() as owned:
            return enqueue(kind, target, payload, owned)
    active = connection.execute(
        "SELECT id FROM jobs WHERE target=? AND kind=? AND status IN ('queued','running','cancelling')",
        (target, kind),
    ).fetchone()
    if active:
        return active["id"]
    key, timestamp = uid(), now()
    connection.execute(
        "INSERT INTO jobs VALUES(?,?,?,'queued',0,'Queued',NULL,?,?,?)",
        (key, kind, target, dump(payload or {}), timestamp, timestamp),
    )
    return key
