import json
import os
import re
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.background import BackgroundTask

from . import archives, benchmarks, knowledge, providers
from .bootstrap import PIN
from .datasets import gpu_status
from .primitives import SPECS
from .render import demo_scene, renderer_status
from .store import dump, enqueue, now, one, path, relative, rows, uid, write
from .storyboard import GenerateInput, create

api = APIRouter(prefix="/api")


def required(sql, args, message):
    entity = one(sql, args)
    if not entity:
        raise HTTPException(404, message)
    return entity


def read_file(file, fallback=None):
    if not file.is_file():
        return fallback
    return json.loads(file.read_text(encoding="utf-8"))


@api.get("/dashboard")
def dashboard():
    counts = {
        name: one(f"SELECT COUNT(*) AS count FROM {table}")["count"]
        for name, table in {"references": "refs", "scenes": "scenes", "renders": "generation"}.items()
    }
    counts["renders"] = one("SELECT COUNT(*) AS count FROM generation WHERE video IS NOT NULL")["count"]
    counts["review"] = one("SELECT COUNT(*) AS count FROM candidates WHERE status='tested'")["count"]
    counts["active_jobs"] = one("SELECT COUNT(*) AS count FROM jobs WHERE status IN ('queued','running','cancelling')")["count"]
    recent = rows("SELECT id,name,meta,created FROM refs ORDER BY created DESC LIMIT 4")
    version = knowledge.current_version()
    renderer = renderer_status("manim")["available"]
    return {"counts": counts, "version": version, "recent": recent,
            "renderer": "Manim" if renderer else "Local vector renderer"}


class ReferenceTags(BaseModel):
    model_config = ConfigDict(extra="forbid")
    style: str = Field(default="", max_length=100)
    subject: str = Field(default="", max_length=100)
    purpose: str = Field(default="", max_length=100)


@api.patch("/references/{key}")
def update_tags(key: str, tags: ReferenceTags):
    required("SELECT id FROM refs WHERE id=?", (key,), "Reference not found.")
    write("UPDATE refs SET tags=? WHERE id=?", (dump(tags.model_dump()), key))
    # Reindex the edited labels without decoding video again.
    ref = one("SELECT * FROM refs WHERE id=?", (key,))
    for scene in rows("SELECT * FROM scenes WHERE ref=?", (key,)):
        obs = scene["observations"]
        _, vector = knowledge.index_scene(ref, scene["start"], scene["end"], obs["palette"],
                                          obs["composition"], obs["motion"], obs["transcript"])
        write("UPDATE scenes SET vector=? WHERE id=?", (dump(vector), scene["id"]))
    return {"id": key}


@api.get("/references/{key}")
def reference(key: str):
    ref = required("SELECT * FROM refs WHERE id=?", (key,), "Reference not found.")
    folder = path(ref["file"]).parent
    report = read_file(folder/"report.json")
    files = {file.suffix[1:] if file.stem == "timeline" else file.stem: relative(file) for file in (
        folder/"timeline.json", folder/"timeline.otio", folder/"timeline.xml",
        folder/"subtitles.srt", folder/"audio.wav",
    ) if file.exists()}
    return {**ref, "report": report, "ai_report": read_file(folder/"gemini.json"), "downloads": files}


@api.get("/scenes")
def scenes(ref: str = "", offset: int = Query(0, ge=0), limit: int = Query(36, ge=1, le=100)):
    return rows(
        "SELECT scenes.id,scenes.ref,idx,start,end,image,refs.name,"
        "json_extract(observations,'$.tags') AS tags FROM scenes JOIN refs ON scenes.ref=refs.id "
        "WHERE (?='' OR scenes.ref=?) ORDER BY refs.created DESC,idx LIMIT ? OFFSET ?",
        (ref, ref, limit, offset),
    )


@api.get("/scenes/{key}")
def scene(key: str):
    scene = required("SELECT scenes.*,refs.name,refs.hash,refs.file FROM scenes JOIN refs "
                     "ON refs.id=scenes.ref WHERE scenes.id=?", (key,), "Scene not found.")
    scene.pop("vector")
    return scene


@api.get("/retrieval")
def retrieval(q: str = Query(min_length=1, max_length=250)):
    return knowledge.search(q, limit=24)


@api.get("/clusters")
def clusters():
    return knowledge.cluster()


@api.get("/styles")
def styles():
    return rows("SELECT * FROM styles ORDER BY created DESC")


class StyleInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    palette: list[str] = Field(default_factory=list, max_length=8)
    sources: list[str] = Field(default_factory=list, max_length=8)
    notes: str = Field(default="", max_length=500)


@api.post("/styles")
def add_style(data: StyleInput):
    palette = data.palette.copy()
    for key in data.sources:
        profile = required("SELECT * FROM styles WHERE id=?", (key,), "A source style was not found.")
        palette.extend(profile["data"].get("palette", []))
    palette = list(dict.fromkeys(palette))[:8]
    if not palette or any(not re.fullmatch(r"#[0-9a-fA-F]{6}", color) for color in palette):
        raise ValueError("A profile requires at least one six-digit hex color.")
    key = uid()
    write("INSERT INTO styles VALUES(?,?,?,?)", (key, data.name.strip(), dump({
        "palette": palette, "origin": {"styles": data.sources}, "notes": data.notes,
        "status": "User-composed",
    }), now()))
    return {"id": key}


@api.get("/candidates")
def candidates():
    return rows("SELECT * FROM candidates ORDER BY created DESC LIMIT 150")


@api.post("/candidates/{key}/{action}")
def review_candidate(key: str, action: str):
    return {"version": knowledge.review(key, action)}


@api.get("/versions")
def versions():
    return rows("SELECT * FROM versions ORDER BY id DESC")


@api.post("/versions/{version}/restore")
def restore_version(version: int):
    return {"version": knowledge.rollback(version)}


@api.get("/primitives")
def primitives():
    active = knowledge.current_version()["active"]
    result = []
    for identifier, (title, category, parameters, limits) in SPECS.items():
        mode = demo_scene(identifier)["diagram"].get("mode", "default")
        default_demo = path(f"demos/{identifier}-{mode}.mp4")
        candidate = one("SELECT * FROM candidates WHERE id=?", (active[identifier],)) if identifier in active else None
        result.append({
            "id": identifier, "title": title, "category": category, "parameters": parameters,
            "limits": limits, "version": candidate["id"] if candidate else "1.0",
            "preview": candidate["result"]["video"] if candidate else
            (relative(default_demo) if default_demo.exists() else None),
            "example": demo_scene(identifier)["diagram"], "provenance": candidate["evidence"] if candidate else
            {"source": "Studio-authored implementation"},
            "renderers": ["native", "manim"], "tests": "tests/test_render.py",
            "modes": {demo.stem.removeprefix(identifier + "-"): relative(demo)
                      for demo in path("demos").glob(f"{identifier}-*.mp4") if ".working." not in demo.name},
        })
    return result


@api.post("/primitives/{identifier}/preview")
def preview_primitive(identifier: str, mode: str = ""):
    if identifier not in SPECS:
        raise HTTPException(404, "Primitive not found.")
    selection = SPECS[identifier][2].get("mode", [])
    if mode and mode not in selection:
        raise ValueError("Unsupported primitive mode.")
    return {"job": enqueue("demo", identifier, {"mode": mode})}


@api.get("/generations")
def generations():
    return rows("SELECT id,title,version,preview,video,benchmark,created,evaluation "
                "FROM generation ORDER BY created DESC LIMIT 120")


@api.get("/generations/{key}")
def generation(key: str):
    item = required("SELECT * FROM generation WHERE id=?", (key,), "Generation not found.")
    item["jobs"] = rows("SELECT id,kind,status,progress,stage,error FROM jobs WHERE target=? ORDER BY created DESC", (key,))
    item["preview_evaluation"] = read_file(path(f"renders/{key}/preview/evaluation.json"))
    item["ratings"] = rows("SELECT * FROM feedback WHERE generation=? ORDER BY created DESC", (key,))
    return item


@api.post("/generations")
def generate(options: GenerateInput):
    return create(options)


@api.post("/generations/document")
def from_pdf(
    document: Annotated[UploadFile, File()],
    options: Annotated[str, Form(max_length=16000)],
):
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    if not document.filename or Path(document.filename).suffix.lower() != ".pdf":
        raise ValueError("Choose a PDF with selectable text.")
    if document.size and document.size > 12*1024**2:
        raise ValueError("PDF exceeds 12 MB.")
    try:
        request = GenerateInput.model_validate_json(options)
    except ValidationError as error:
        raise ValueError(str(error)) from error
    try:
        pdf = PdfReader(document.file, strict=False)
        if pdf.is_encrypted:
            raise ValueError("Choose an unencrypted PDF.")
        text = []
        for index in range(min(12, len(pdf.pages))):
            page = pdf.pages[index]
            contents = page.get_contents()
            if contents and len(contents.get_data()) > 8*1024**2:
                raise ValueError("A PDF page exceeds the supported text processing size.")
            if extracted := page.extract_text():
                text.append(" ".join(extracted.split()))
            if sum(map(len, text)) > 2200:
                break
    except PdfReadError as error:
        raise ValueError("The PDF could not be read.") from error
    content = "\n".join(text).strip()
    if len(content) < 25:
        raise ValueError("No usable selectable text was found. Provide a lesson script for scanned pages.")
    request = request.model_copy(update={
        "topic": request.topic or Path(document.filename).stem[:100],
        "script": content[:1800].rsplit(" ", 1)[0], "scenes": [],
    })
    return create(request)


@api.post("/generations/{key}/render")
def request_render(key: str):
    item = required("SELECT * FROM generation WHERE id=?", (key,), "Generation not found.")
    if not item["preview"]:
        raise ValueError("Render and review the eight-second preview before starting the full video.")
    if item["video"]:
        return {"rendered": True}
    return {"job": enqueue("render", key)}


@api.post("/generations/{key}/feedback")
def feedback(key: str, rating: benchmarks.Rating):
    return benchmarks.rate(key, rating)


@api.get("/benchmarks")
def benchmark_list():
    return benchmarks.catalog()


@api.post("/benchmarks/{concept}")
def benchmark_run(concept: str, version: int | None = None):
    return benchmarks.launch(concept, version)


@api.get("/settings")
def settings():
    return {
        "economy": True, "upstream": PIN, "gpu": gpu_status(),
        "renderers": [renderer_status(name) for name in ("manim", "native")],
        "optional_renderers": ["Motion Canvas", "p5.js", "D3.js", "NetworkX", "Mermaid", "PlantUML", "Blender"],
        "gemini": providers.available(), "gemini_price": providers.PRICING,
        "whisper": bool(os.environ.get("STUDIO_WHISPER_MODEL")),
        "archive_scan": read_file(path("import-scan.json"), []),
    }


@api.post("/renderers/{name}/verify")
def verify_renderer(name: str):
    if name not in {"manim", "native"}:
        raise HTTPException(404, "Renderer adapter not found.")
    return {"job": enqueue("renderer", name)}


@api.post("/providers/gemini/{reference}/quote")
def quote(reference: str):
    return providers.quote(reference)


@api.post("/providers/gemini/{reference}/approve/{quote_id}")
def authorize_gemini(reference: str, quote_id: str):
    return providers.approve(reference, quote_id)


@api.get("/imports")
def imports():
    return rows("SELECT * FROM imports ORDER BY created DESC")


@api.post("/imports")
def import_package(package: Annotated[UploadFile, File()]):
    if Path(package.filename or "").suffix.lower() != ".zip":
        raise ValueError("Choose a ZIP archive.")
    return archives.import_zip(package.file, package.filename)


@api.get("/imports/{key}/asset/{filename:path}")
def import_asset(key: str, filename: str):
    required("SELECT id FROM imports WHERE id=?", (key,), "Import not found.")
    file = path(f"imports/{key}/{archives.member_name(filename)}")
    if not file.is_file():
        raise HTTPException(404, "Archive member not found.")
    return FileResponse(file, filename=file.name, media_type="application/octet-stream")


@api.post("/backup")
def backup():
    output = path(f"staging/{uid()}.zip")
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        archives.backup(output)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    return FileResponse(output, filename="animation-intelligence-studio.zip",
                        background=BackgroundTask(output.unlink, missing_ok=True))


class DatasetRequest(BaseModel):
    scenes: list[str] = Field(min_length=1, max_length=30)


@api.post("/datasets")
def dataset(data: DatasetRequest):
    key = uid()
    return {"id": key, "job": enqueue("dataset", key, data.model_dump())}


@api.get("/datasets")
def datasets():
    return rows("SELECT id,target,status,progress,created FROM jobs WHERE kind='dataset' ORDER BY created DESC")
