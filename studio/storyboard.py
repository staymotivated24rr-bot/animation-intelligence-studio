import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .concepts import BUILDERS, CONCEPTS
from .drawing import DEFAULT_THEME
from .knowledge import current_version, search
from .primitives import FOCUS_BASE
from .store import db, dump, enqueue, now, one, uid


class Node(BaseModel):
    id: str = Field(min_length=1, max_length=24)
    label: str = Field(min_length=1, max_length=10)
    x: float = Field(ge=.07, le=.93)
    y: float = Field(ge=.12, le=.83)


class Diagram(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["card", "graph", "architecture", "arrays", "grids", "table", "matrix",
                  "derivation", "cycle", "character", "object", "camera"]
    text: str = Field(default="", max_length=270)
    objects: list[Node] = Field(default_factory=list, max_length=20)
    edges: list[tuple[str, str]] = Field(default_factory=list, max_length=40)
    path: list[str] = Field(default_factory=list, max_length=20)
    dead: bool = False
    focus: str = ""
    previous: str = ""
    arrays: list[list[int | str]] = Field(default_factory=list, max_length=6)
    bounds: tuple[int, int, int] | None = None
    grids: list[list[list[int]]] = Field(default_factory=list, max_length=4)
    labels: list[str] = Field(default_factory=list, max_length=4)
    kernel: bool = False
    headers: list[str] = Field(default_factory=list, max_length=6)
    rows: list[list[str]] = Field(default_factory=list, max_length=8)
    stages: list[str] = Field(default_factory=list, max_length=8)
    selected: int = 0
    mode: str = ""

    @model_validator(mode="after")
    def check_diagram(self):
        if self.kind in {"graph", "architecture"}:
            ids = {node.id for node in self.objects}
            if len(ids) != len(self.objects) or self.focus not in ids:
                raise ValueError("Graph nodes need unique IDs and a valid focus.")
            linked = {item for edge in self.edges for item in edge}
            if not (linked | set(self.path) | {self.previous or self.focus}) <= ids:
                raise ValueError("Graph edges, previous focus and path must refer to existing nodes.")
            self.previous = self.previous or self.focus
        if self.kind == "arrays" and (not self.arrays or any(
                not 1 <= len(row) <= 16 or any(len(str(value)) > 5 for value in row) for row in self.arrays)):
            raise ValueError("Array diagrams require rows of 1–16 short values.")
        if self.kind == "grids" and (not self.grids or len(self.labels) != len(self.grids) or any(
                not 1 <= len(grid) <= 10 or any(not row or len(row) != len(grid[0]) or
                len(row) > 10 or set(row) - {0, 1} for row in grid) for grid in self.grids)):
            raise ValueError("Grid diagrams require rectangular binary matrices and one label per grid.")
        if self.kind in {"table", "matrix", "derivation"} and (not self.headers or any(
                len(row) != len(self.headers) or any(len(value) > 42 for value in row)
                for row in [self.headers, *self.rows])):
            raise ValueError("Table diagrams require matching short columns.")
        if self.kind == "cycle" and (not 2 <= len(self.stages) <= 8 or
                not 0 <= self.selected < len(self.stages) or any(len(item) > 10 for item in self.stages)):
            raise ValueError("Cycle diagrams require 2–8 labels and a valid active index.")
        modes = {
            "character": {"walk", "run", "jump", "blink", "breathe", "point", "think", "react", "celebrate", "turn"},
            "object": {"translate", "rotate", "scale", "morph", "squash", "elastic",
                       "collision", "orbit", "particles", "mask", "exploded"},
            "camera": {"pan", "zoom", "track", "focus", "depth", "parallax"},
        }
        if self.kind in modes and self.mode not in modes[self.kind]:
            raise ValueError("Choose a supported primitive mode.")
        return self


class SceneInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=100)
    narration: str = Field(default="", max_length=300)
    diagram: Diagram
    weight: float = Field(default=1, ge=.5, le=4)


class GenerateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str = Field(default="", max_length=180)
    script: str = Field(default="", max_length=12000)
    scenes: list[SceneInput] = Field(default_factory=list, max_length=14)
    duration: int = Field(default=24, ge=8, le=180)
    level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    mode: Literal["first principles", "worked example", "revision"] = "first principles"
    aspect: Literal["16:9", "9:16", "1:1"] = "16:9"
    quality: Literal[480, 720, 1080] = 720
    language: str = Field(default="en-US", pattern=r"^[a-z]{2,3}(-[A-Za-z]{2,8}){0,2}$")
    narration: bool = True
    renderer: Literal["auto", "manim", "native", "mixed"] = "auto"
    styles: list[str] = Field(default_factory=list, max_length=5)


def style_theme(style_ids):
    colors = []
    for key in style_ids:
        style = one("SELECT * FROM styles WHERE id=?", (key,))
        if not style:
            raise ValueError("A selected style profile does not exist.")
        colors.extend(style["data"].get("palette", []))
    theme = DEFAULT_THEME.copy()
    colors = [color for color in dict.fromkeys(colors) if re.fullmatch(r"#[0-9a-fA-F]{6}", color)]
    for key, color in zip(("accent", "secondary"), colors):
        rgb = [int(color[index:index+2], 16) for index in (1, 3, 5)]
        rgb = [round(value*.55+255*.45) for value in rgb]
        theme[key] = "#" + "".join(f"{value:02x}" for value in rgb)
    return theme


def identify(topic):
    text = topic.lower()
    return next((key for key, (_, keywords, _) in CONCEPTS.items()
                 if any(word in text for word in keywords)), None)


def scripted(content):
    parts = [" ".join(item.split()) for item in re.split(r"(?<=[.!?])\s+|\n+", content) if item.strip()]
    beats = []
    for item in parts:
        while item:
            line = item[:240]
            if len(item) > 240 and " " in line:
                line = line.rsplit(" ", 1)[0]
            beats.append({"title": " ".join(line.split()[:6])[:72], "narration": line,
                          "diagram": {"kind": "card", "text": line}})
            item = item[len(line):].lstrip()
    if len(beats) > 14:
        raise ValueError("Supply a shorter lesson script or a PDF excerpt with up to 14 teaching beats.")
    return beats


def storyboard(options, version=None, benchmark=None):
    version = version or current_version()
    learned = version["active"].get("subject_focus")
    candidate = one("SELECT * FROM candidates WHERE id=?", (learned,)) if learned else None
    focus = {**FOCUS_BASE, **(candidate["spec"] if candidate else {})}
    title = options.topic.strip() or "Untitled lesson"
    concept = benchmark or identify(title)
    if options.scenes:
        steps = [scene.model_dump(exclude_defaults=True, exclude_none=True) for scene in options.scenes]
        origin = "User storyboard"
    elif options.script.strip():
        steps = scripted(options.script)
        origin = "User-supplied lesson text"
    elif concept:
        steps = BUILDERS[concept]()
        title = CONCEPTS[concept][0]
        origin = "Checked local concept trace"
    elif options.topic.strip():
        steps = scripted(
            f"Start by defining {title}. What problem does it solve?\n"
            "Work through one small example. Name its inputs and the expected result.\n"
            "Recall the steps from memory. Check your reasoning on a second example."
        )
        origin = "Topic planning scaffold"
    else:
        raise ValueError("Enter a topic, lesson text, PDF excerpt or storyboard.")
    total = options.duration * 30
    if total < 30 * len(steps):
        raise ValueError("Allow at least one second per storyboard scene.")
    weights = [item.get("weight", 1) for item in steps]
    if not benchmark and options.mode == "worked example" and len(weights) > 2:
        weights = [weight * (1.5 if 0 < i < len(weights)-1 else 1) for i, weight in enumerate(weights)]
    elif not benchmark and options.mode == "revision":
        weights[-1] *= 1.5
    remaining, start = total - 30*len(steps), 0
    knowledge_matches = {}
    for index, (scene, weight) in enumerate(zip(steps, weights)):
        frames = total-start if index == len(steps)-1 else 30 + int(remaining * weight/sum(weights))
        diagram = scene["diagram"]
        kind = diagram["kind"]
        scene_matches = search(f"{title} {scene['title']} {'directional focus' if kind == 'graph' else kind}", 2)
        for match in scene_matches:
            knowledge_matches[match["id"]] = match
        scene.update({
            "ordinal": index+1, "start": start/30, "duration": frames/30, "frames": frames,
            "motion": {"primitive": "subject_focus" if kind in {"graph", "architecture"} else "lesson_diagram",
                       "from": diagram.get("previous"), "to": diagram.get("focus"),
                       "candidate": learned if kind in {"graph", "architecture"} else None},
            "camera": {"type": "fixed", "framing": "fit logical diagram"},
            "transition": "cut", "narration_range": [start/30, (start+frames)/30],
            "retrieval": scene_matches,
        })
        start += frames
    return {
        "schema": 1, "title": title, "concept": concept, "source": origin,
        "duration": options.duration, "fps": 30, "aspect": options.aspect, "quality": options.quality,
        "level": options.level, "teaching_mode": options.mode, "language": options.language,
        "theme": style_theme(options.styles), "styles": options.styles, "focus": focus,
        "knowledge_version": version["id"], "learned_candidate": learned if any(
            step["motion"]["candidate"] for step in steps) else None,
        "retrieval": list(knowledge_matches.values()), "scenes": steps,
    }


def create(options, benchmark=None, version_id=None):
    version = one("SELECT * FROM versions WHERE id=?", (version_id,)) if version_id else current_version()
    if not version:
        raise ValueError("Knowledge version not found.")
    plan = storyboard(options, version, benchmark)
    key = uid()
    with db() as connection:
        connection.execute(
            "INSERT INTO generation VALUES(?,?,?,?,?,NULL,NULL,NULL,?,?)",
            (key, plan["title"], version["id"], dump(plan), dump(options.model_dump()), benchmark, now()),
        )
        job = enqueue("preview", key, connection=connection)
    return {"id": key, "job": job, "storyboard": plan}
