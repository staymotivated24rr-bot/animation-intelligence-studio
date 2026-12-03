import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .concepts import BUILDERS, CONCEPTS
from .drawing import DEFAULT_THEME
from .knowledge import current_version, learned_references, search_many
from .mechanisms import FILTER_PHASES
from .planning import LocalModelPlanner, LocalPlanner
from .primitives import FOCUS_BASE
from .scenegraph import Stage
from .store import db, dump, enqueue, now, one, uid
from .techniques import DEFAULTS, FAMILIES, active_ids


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
    semantic: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_diagram(self):
        if self.semantic:
            if set(self.semantic) - {"route", "from", "to", "labels", "filter_phase", "small_crossed", "large_stopped"}:
                raise ValueError("Unknown semantic diagram field.")
            if "filter_phase" in self.semantic and (not isinstance(self.semantic["filter_phase"], str)
                                                    or self.semantic["filter_phase"] not in FILTER_PHASES):
                raise ValueError("Invalid size-filter phase.")
            if any(key in self.semantic and ("filter_phase" not in self.semantic or
                   type(self.semantic[key]) is not bool) for key in ("small_crossed", "large_stopped")):
                raise ValueError("Size-filter continuity fields must be booleans.")
            route = self.semantic.get("route", ["junction"])
            labels = self.semantic.get("labels", [])
            if not isinstance(route,list) or not 1<=len(route)<=20 or any(
                    item not in ("junction","left","dead","right","goal") for item in route):
                raise ValueError("Invalid branching route.")
            if not isinstance(labels,list) or len(labels)>4 or any(
                    not isinstance(item,str) or len(item)>60 for item in labels):
                raise ValueError("Relation labels must contain up to four short terms.")
            if any(type(self.semantic.get(key,0)) is not int or not 0<=self.semantic.get(key,0)<=3
                   for key in ("from","to")):
                raise ValueError("Terrain stages range from zero to three.")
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
    narration: str = Field(default="", max_length=1600)
    diagram: Diagram
    graph: Stage | None = None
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
    references: list[str] = Field(default_factory=list, max_length=30)
    reference_mode: Literal["learned", "selected", "approved", "none"] = "learned"
    visual_strength: float = Field(default=.7, ge=0, le=1)
    motion_strength: float = Field(default=.7, ge=0, le=1)
    story_strength: float = Field(default=.7, ge=0, le=1)
    character_strength: float | None = Field(default=None, ge=0, le=1)
    camera_strength: float | None = Field(default=None, ge=0, le=1)
    transition_strength: float | None = Field(default=None, ge=0, le=1)
    review_iterations: int = Field(default=1, ge=0, le=2)
    fps: Literal[24, 30, 60] = 30
    seed: int = Field(default=0, ge=0, le=2**31-1)
    planner: Literal["local", "local_model", "gemini"] = "local"
    narration_speed: float = Field(default=1, ge=.65, le=1.3)
    draft: bool = False


def style_theme(style_ids, reference_ids=(), strength=.7):
    colors = []
    for key in style_ids:
        style = one("SELECT * FROM styles WHERE id=?", (key,))
        if not style:
            raise ValueError("A selected style profile does not exist.")
        colors.extend(style["data"].get("palette", []))
    automatic = not style_ids and bool(reference_ids)
    if automatic:
        for key in reference_ids:
            if style := one("SELECT data FROM styles WHERE id=?", (key,)):
                colors.extend(style["data"].get("palette", []))
    theme = DEFAULT_THEME.copy()
    colors = [color for color in dict.fromkeys(colors) if re.fullmatch(r"#[0-9a-fA-F]{6}", color)]
    for key, color in zip(("accent", "secondary"), colors):
        rgb = [int(color[index:index+2], 16) for index in (1, 3, 5)]
        rgb = [round(value*.55+255*.45) for value in rgb]
        if automatic:
            baseline = [int(theme[key][index:index+2], 16) for index in (1, 3, 5)]
            rgb = [round(a+(b-a)*strength) for a,b in zip(baseline,rgb)]
        theme[key] = "#" + "".join(f"{value:02x}" for value in rgb)
    return theme


def identify(topic):
    text = topic.lower()
    return next((key for key, (_, keywords, _) in CONCEPTS.items()
                 if any(word in text for word in keywords)), None)


def conditioning(options, active, query=""):
    selected = list(dict.fromkeys(options.references))
    if options.reference_mode == "selected" and not selected:
        raise ValueError("Select at least one reference, or use all approved references.")
    for ref_id in selected:
        if not one("SELECT id FROM refs WHERE id=?", (ref_id,)):
            raise ValueError("A selected reference no longer exists.")
    if options.reference_mode == "approved" and not selected:
        pending = list(options.styles)
        visited = set()
        while pending:
            style_id = pending.pop()
            if style_id in visited:
                continue
            visited.add(style_id)
            style = one("SELECT * FROM styles WHERE id=?", (style_id,))
            origin = style["data"].get("origin", {}) if style else {}
            if origin.get("reference"):
                selected.append(origin["reference"])
            pending.extend(origin.get("styles", []))
    chosen = set(selected)
    sources = set()
    library = {}
    if options.reference_mode == "none":
        return [], {}
    if options.reference_mode == "learned":
        references, library = learned_references(query, selected)
        if references:
            return references, library
        # Existing workspaces can still use their versioned library before importing footage.
    for family in FAMILIES:
        for key in active_ids(active, family):
            candidate = one("SELECT * FROM candidates WHERE id=?", (key,))
            if not candidate:
                continue
            evidence = candidate["evidence"]
            refs = set(evidence.get("references", []))
            if evidence.get("reference"):
                refs.add(evidence["reference"])
            intersection = refs & chosen if chosen else refs
            if chosen and not intersection:
                continue
            sources.update(intersection)
            library.setdefault(family, []).append((candidate, intersection))
    return list(dict.fromkeys(selected)) or sorted(sources), library


def conditioning_strengths(options):
    return {"visual": options.visual_strength, "motion": options.motion_strength, "story": options.story_strength,
            "character": options.motion_strength if options.character_strength is None else options.character_strength,
            "camera": options.motion_strength if options.camera_strength is None else options.camera_strength,
            "transitions": options.story_strength if options.transition_strength is None else options.transition_strength}


def condition_scene(scene, options, library, matches):
    controls = DEFAULTS.copy()
    trace = []
    strengths = conditioning_strengths(options)
    assets = {item["asset"] for item in scene["graph"]["actors"]}
    for family, entries in library.items():
        capability = FAMILIES[family]
        override = {"character_movement": "character", "character_expression": "character",
                    "camera_movement": "camera", "scene_transition": "transitions"}
        channel = strengths[override.get(family, capability.channel)]
        if not channel:
            continue
        if ((family == "scientific_visualisation" and not assets & {"terrain", "size_filter"}) or
            (family == "algorithm_animation" and "tree" not in assets and "diagram" not in assets) or
            (family == "character_movement" and not any(a["motion"] in {"walk", "run"} for a in scene["graph"]["actors"])) or
            (family == "character_expression" and "explorer" not in assets) or
            (family == "camera_movement" and len(scene["graph"]["camera"]) <= 1) or
            (family == "object_easing" and not assets & {"flow", "compare", "diagram"}) or
            (family in {"object_motion","shape_transformation"} and not assets & {"orbit","flow","compare","diagram"}) or
            (family == "scene_transition" and scene["graph"]["transition"]=="cut")):
            continue
        ranked = sorted(entries, key=lambda row: (
            -sum(match["score"] for match in matches if match["ref"] in row[1]),
            -row[0]["evidence"].get("confidence",.5), row[0]["id"],
        ))
        top = ranked[:3]
        value = sum(row[0]["spec"]["value"] for row in top)/len(top)
        applied = round(capability.baseline+(value-capability.baseline)*channel,4)
        controls[capability.control] = applied
        trace.extend({"candidate": candidate["id"], "family": family, "control": capability.control,
                      "value": applied, "reference_ids": sorted(refs),
                      "source": "Indexed footage" if candidate["id"].startswith("measured:") else "Approved technique", "scenes": [
                          example["scene"] for example in candidate["evidence"].get("examples",[])
                          if example["reference"] in refs
                      ][:8]} for candidate,refs in top)
    scene["controls"] = controls
    scene["techniques"] = trace
    if "transition" in controls and trace:
        scene["graph"]["transition_seconds"] = controls["transition"]


def storyboard(options, version=None, benchmark=None, approved_shots=None):
    version = version or current_version()
    learned = version["active"].get("subject_focus")
    candidate = one("SELECT * FROM candidates WHERE id=?", (learned,)) if learned else None
    focus = {**FOCUS_BASE, **(candidate["spec"] if candidate else {})}
    title = options.topic.strip() or "Untitled lesson"
    concept = benchmark if benchmark in CONCEPTS else identify(title)
    if options.planner=="gemini":
        if approved_shots is None:
            raise ValueError("Review a Gemini storyboard quote and approve it before sending the script.")
        from .planning import model_steps, narrations

        steps=model_steps(narrations(options.script),approved_shots,title,options.seed)
        origin="Approved Gemini storyboard"
    elif options.scenes:
        steps = []
        for authored in options.scenes:
            scene = authored.model_dump(exclude_defaults=True, exclude_none=True)
            scene.setdefault("narration", "")
            if authored.graph:
                scene["graph"] = authored.graph.model_dump()
            steps.append(scene)
        origin = "User storyboard"
    elif options.script.strip():
        planner = LocalPlanner(options.seed) if options.planner == "local" else LocalModelPlanner(options.seed)
        steps = planner.illustrate(options.script, title, concept)
        origin = "Local semantic storyboard" if options.planner == "local" else "Local model storyboard"
    elif concept:
        steps = BUILDERS[concept]()
        title = CONCEPTS[concept][0]
        origin = "Checked local concept trace"
    elif options.topic.strip():
        raise ValueError("Supply a lesson script or storyboard for topics outside the built-in concept traces.")
    else:
        raise ValueError("Enter a topic, lesson text, PDF excerpt or storyboard.")
    fps = options.fps
    total = options.duration * fps
    if total < fps * len(steps):
        raise ValueError("Allow at least one second per storyboard scene.")
    weights = [item.get("weight", 1) for item in steps]
    if not benchmark and options.mode == "worked example" and len(weights) > 2:
        weights = [weight * (1.5 if 0 < i < len(weights)-1 else 1) for i, weight in enumerate(weights)]
    elif not benchmark and options.mode == "revision":
        weights[-1] *= 1.5
    advanced = any(scene.get("graph") for scene in steps)
    references, library = conditioning(options, version["active"], f"{title} {options.script}") if advanced else ([],{})
    remaining, start = total - fps*len(steps), 0
    knowledge_matches = {}
    queries = [
        f"{title} {scene['title']} {' '.join(scene.get('terms', []))} "
        f"{'directional focus' if scene['diagram']['kind']=='graph' else scene['diagram']['kind']}"
        for scene in steps
    ]
    matches = search_many(queries,3,references if advanced else None)
    # A lesson uses the same learned visual language across shots, with controls gated by each shot's assets.
    conditioning_matches = max(matches, key=lambda hits: sum(hit["score"] for hit in hits))
    for index, (scene, weight, scene_matches) in enumerate(zip(steps,weights,matches)):
        frames = total-start if index == len(steps)-1 else fps + int(remaining * weight/sum(weights))
        diagram = scene["diagram"]
        kind = diagram["kind"]
        if scene.get("graph"):
            condition_scene(scene, options, library,
                            conditioning_matches if options.reference_mode == "learned" else scene_matches)
        for match in scene_matches:
            knowledge_matches[match["id"]] = match
        scene.update({
            "ordinal": index+1, "start": start/fps, "duration": frames/fps, "frames": frames,
            "motion": {"primitive": "subject_focus" if kind in {"graph", "architecture"} else "lesson_diagram",
                       "from": diagram.get("previous"), "to": diagram.get("focus"),
                       "candidate": learned if kind in {"graph", "architecture"} else None},
            "camera": scene["graph"]["camera"] if scene.get("graph") else {"type": "fixed", "framing": "fit logical diagram"},
            "transition": scene.get("graph", {}).get("transition", "cut"),
            "narration_range": [start/fps, (start+frames)/fps],
            "retrieval": scene_matches,
        })
        start += frames
    return {
        "schema": 2 if advanced else 1, "title": title, "concept": concept, "source": origin,
        "duration": options.duration, "fps": fps, "aspect": options.aspect, "quality": options.quality,
        "level": options.level, "teaching_mode": options.mode, "language": options.language,
        "theme": style_theme(options.styles, references if options.reference_mode == "learned" else (),
                             options.visual_strength), "styles": options.styles, "focus": focus,
        "knowledge_version": version["id"], "learned_candidate": learned if any(
            step["motion"]["candidate"] for step in steps) else None,
        "retrieval": list(knowledge_matches.values()), "scenes": steps,
        "conditioning": {"reference_ids": references, "mode": options.reference_mode,
                         "strengths": conditioning_strengths(options)},
        "seed": options.seed,
    }


def create(options, benchmark=None, version_id=None, *, key=None, approved_shots=None):
    version = one("SELECT * FROM versions WHERE id=?", (version_id,)) if version_id else current_version()
    if not version:
        raise ValueError("Knowledge version not found.")
    plan = storyboard(options, version, benchmark,approved_shots)
    key = key or uid()
    with db() as connection:
        connection.execute(
            "INSERT INTO generation VALUES(?,?,?,?,?,NULL,NULL,NULL,?,?)",
            (key, plan["title"], version["id"], dump(plan), dump(options.model_dump()), benchmark, now()),
        )
        job = None if options.draft else enqueue("preview", key, connection=connection)
    return {"id": key, "job": job, "storyboard": plan}
