import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .bootstrap import ROOT, verify_upstream
from .archives import import_zip
from .isolation import workspace_lock
from .media import tool
from .providers import BILLABLE_JOBS
from .references import delete_reference, ingest
from .routes import api
from .runner import Runner
from .store import atomic_json, db, enqueue, init, now, one, path, rows

STATIC = ROOT / "studio" / "static"


@asynccontextmanager
async def lifespan(_):
    verify_upstream()
    tool("ffmpeg")
    tool("ffprobe")
    with workspace_lock():
        init()
        if os.environ.get("STUDIO_NO_WORKER") == "1":
            yield
            return
        runner = Runner()
        if not path("checks/native.json").exists():
            enqueue("renderer", "native")
        if not path("checks/manim.json").exists() and (
            os.environ.get("STUDIO_MANIM_PYTHON") or (ROOT / ".manim-venv").is_dir()
        ):
            enqueue("renderer", "manim")
        reports = []
        for file in sorted((ROOT / "imports").glob("*.zip")):
            try:
                with file.open("rb") as source:
                    result = import_zip(source, file.name, allow_restore=False)
                reports.append({"name": file.name, "status": "Validated and imported", "id": result["id"]})
            except (OSError, ValueError) as error:
                reports.append({"name": file.name, "status": str(error)})
        atomic_json(path("import-scan.json"), reports)
        runner.start()
        try:
            yield
        finally:
            runner.close()


app = FastAPI(title="Animation Intelligence Studio", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.include_router(api)


@app.middleware("http")
async def local_requests(request: Request, call_next):
    origin = request.headers.get("origin")
    host = request.headers.get("host")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin != f"http://{host}":
        return JSONResponse({"detail": "Open the Studio locally to make changes."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.exception_handler(ValueError)
async def invalid_input(_, error):
    return JSONResponse({"detail": str(error)}, status_code=400)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ready", "economy": True}


@app.get("/api/references")
def references():
    return rows(
        "SELECT refs.*, jobs.status, jobs.progress, jobs.stage, jobs.error, jobs.id AS job, "
        "(SELECT COUNT(*) FROM scenes WHERE scenes.ref=refs.id) AS scenes "
        "FROM refs LEFT JOIN jobs ON jobs.id=(SELECT id FROM jobs newest "
        "WHERE newest.target=refs.id AND newest.kind='analyze' ORDER BY newest.created DESC LIMIT 1) "
        "ORDER BY refs.created DESC"
    )


@app.post("/api/references")
def upload_references(
    files: Annotated[list[UploadFile], File()],
    rights: Annotated[str, Form(min_length=1, max_length=600)],
    source: Annotated[str, Form(max_length=600)] = "",
    style: Annotated[str, Form(max_length=100)] = "",
    subject: Annotated[str, Form(max_length=100)] = "",
    purpose: Annotated[str, Form(max_length=100)] = "",
):
    if not 1 <= len(files) <= 20:
        raise ValueError("Upload between 1 and 20 files at a time.")
    results = []
    for file in files:
        try:
            results.append(ingest(file, source, rights, {
                "style": style.strip(), "subject": subject.strip(), "purpose": purpose.strip(),
            }))
        except (ValueError, OSError) as error:
            results.append({"name": file.filename, "error": str(error)})
    return results


@app.delete("/api/references/{key}")
def remove_reference(key: str):
    if not delete_reference(key):
        raise HTTPException(404, "Reference not found.")
    return {"deleted": key}


@app.get("/api/jobs")
def jobs():
    return rows("SELECT * FROM jobs ORDER BY created DESC LIMIT 150")


@app.get("/api/jobs/{key}")
def get_job(key: str):
    job = one("SELECT * FROM jobs WHERE id=?", (key,))
    if not job:
        raise HTTPException(404, "Job not found.")
    return job


@app.post("/api/jobs/{key}/{action}")
def change_job(key: str, action: str):
    with db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        job = connection.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
        if not job:
            raise HTTPException(404, "Job not found.")
        if action == "cancel" and job["status"] in {"queued", "running"}:
            status = "cancelled" if job["status"] == "queued" else "cancelling"
            connection.execute("UPDATE jobs SET status=?,stage=?,updated=? WHERE id=?",
                               (status, status.capitalize(), now(), key))
            return {"id": key, "status": status}
        if (action == "retry" and job["kind"] not in BILLABLE_JOBS
                and job["status"] in {"failed", "cancelled"}):
            return {"id": enqueue(job["kind"], job["target"], json.loads(job["payload"]), connection)}
    raise HTTPException(409, "This action is unavailable for the current job state.")


@app.get("/media/{asset:path}", include_in_schema=False)
def media(asset: str):
    requested = Path(asset)
    if (not requested.parts or requested.parts[0] not in {"refs", "renders", "demos", "checks", "datasets"}
            or requested.suffix.lower() not in {".jpg", ".png", ".mp4", ".mov", ".webm", ".wav",
                                                ".srt", ".otio", ".xml", ".json", ".zip"}):
        raise HTTPException(404, "Media not found.")
    file = path(asset)
    if not file.is_file():
        raise HTTPException(404, "Media not found.")
    download = file.name if file.suffix.lower() in {".xml", ".json", ".otio", ".srt", ".zip"} else None
    return FileResponse(file, filename=download)
