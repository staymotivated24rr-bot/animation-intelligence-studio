from pydantic import BaseModel, ConfigDict, Field

from .concepts import CONCEPTS
from .knowledge import add_candidate, current_version, technique_id
from .primitives import FOCUS_BASE
from .store import db, dump, now, one, rows, uid
from .storyboard import GenerateInput, create

WEIGHTS = {
    "clarity": .25, "visual": .20, "smoothness": .20, "movement": .10,
    "transitions": .10, "narration": .10, "consistency": .05,
}
SUBJECTS = {
    "backtracking": "AI", "merge-sort": "DAA", "morphology": "DIP",
    "automata": "TAFL", "sdlc": "SE", "binary-search": "Held-out",
}


class Rating(BaseModel):
    model_config = ConfigDict(extra="forbid")
    clarity: float = Field(ge=0, le=10)
    visual: float = Field(ge=0, le=10)
    smoothness: float = Field(ge=0, le=10)
    movement: float = Field(ge=0, le=10)
    transitions: float = Field(ge=0, le=10)
    narration: float = Field(ge=0, le=10)
    consistency: float = Field(ge=0, le=10)
    seconds: float | None = Field(default=None, ge=0)
    note: str = Field(default="", max_length=1800)


def rate(key, rating):
    movie = one("SELECT * FROM generation WHERE id=?", (key,))
    if not movie or not movie["video"]:
        raise ValueError("Render the full video before rating it.")
    plan = movie["storyboard"]
    if rating.seconds is not None and not rating.seconds < plan["duration"]:
        raise ValueError("The feedback timestamp is outside the video.")
    scores = {name: getattr(rating, name) for name in WEIGHTS}
    score = round(sum(value * WEIGHTS[name] for name, value in scores.items()), 3)
    key_feedback = uid()
    target = None
    suggestion = None
    with db() as connection:
        connection.execute("INSERT INTO feedback VALUES(?,?,?,?,?,?,?)", (
            key_feedback, key, dump(scores), score, rating.seconds, rating.note.strip(), now(),
        ))
        if rating.seconds is not None and rating.note.strip():
            scene = next(item for item in plan["scenes"]
                         if item["start"] <= rating.seconds < item["start"] + item["duration"] + 1e-7)
            note = rating.note.lower()
            if (scene["diagram"]["kind"] in {"graph", "architecture"}
                    and any(word in note for word in ("fast", "slide", "smooth", "jerk", "abrupt", "motion"))):
                current = plan.get("focus", FOCUS_BASE)
                if current["ease_seconds"] < 1.4:
                    spec = {**current, "ease_seconds": round(min(1.4, current["ease_seconds"] + .18), 2)}
                    target = add_candidate(technique_id(key_feedback), spec, {
                        "feedback": key_feedback, "generation": key, "time": rating.seconds,
                        "note": rating.note.strip(), "scene_ordinal": scene["ordinal"],
                        "baseline_seconds": current["ease_seconds"],
                        "assessment": "Proposed timing adjustment based on subjective feedback",
                    }, connection)
            if not target:
                suggestion = "Saved for manual review. No matching automatic implementation rule for this scene."
    return {"id": key_feedback, "score": score, "candidate": target, "suggestion": suggestion}


def catalog():
    return [{
        "id": key, "title": values[0], "duration": values[2], "subject": SUBJECTS[key],
        "held_out": SUBJECTS[key] == "Held-out",
        "runs": rows("SELECT id,version,preview,video,evaluation,created FROM generation "
                     "WHERE benchmark=? ORDER BY created DESC", (key,)),
    } for key, values in CONCEPTS.items()]


def launch(concept, version_id=None):
    if concept not in CONCEPTS:
        raise ValueError("Benchmark concept not found.")
    title, _, duration = CONCEPTS[concept]
    version_id = version_id or current_version()["id"]
    return create(GenerateInput(topic=title, duration=duration, quality=480, narration=False, renderer="native"),
                  benchmark=concept, version_id=version_id)
