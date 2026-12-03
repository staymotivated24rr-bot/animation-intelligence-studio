import re

from pydantic import BaseModel, ConfigDict, Field

from .concepts import CONCEPTS
from .knowledge import add_candidate, current_version, technique_id
from .primitives import FOCUS_BASE
from .store import db, dump, now, one, rows, uid
from .storyboard import GenerateInput, create
from .techniques import DEFAULTS, specification

WEIGHTS = {
    "clarity": .25, "visual": .20, "smoothness": .20, "movement": .10,
    "transitions": .10, "narration": .10, "consistency": .05,
}
SUBJECTS = {
    "backtracking": "AI", "merge-sort": "DAA", "morphology": "DIP",
    "automata": "TAFL", "sdlc": "SE", "binary-search": "Held-out",
}
CINEMATIC = {
    "cinema-walk": ("Planted character walk",
                    "At a junction, choose the left branch. Try another branch after you return to the last choice."),
    "cinema-parallax": ("Layered environment",
                        "Wind flows toward the mountain. Moist air rises up the windward slope."),
    "cinema-multi": ("Simultaneous moving objects",
                     "A satellite orbits the planet. The satellite moves around the same center on each circuit."),
    "cinema-tracking": ("Camera tracking",
                        "In a maze, follow the left branch. Return to the junction and try the right branch."),
    "cinema-transition": ("Character to diagram",
                          "The explorer walks to a junction in the maze. Backtrack after the branch ends, then explore the right branch."),
    "cinema-science": ("Progressive science explanation",
                       "Moist wind flows towards the ridge. Air rises up the windward side and cools. "
                       "Water condenses into clouds and falls as rain. Dry air descends on the leeward side."),
    "cinema-script": ("Script-to-video expedition",
                      "A search begins at the junction of a maze. Try the left branch first. "
                      "The path hits a dead end. Retrace it to the last choice. Take the right branch and find the goal."),
    "cinema-filtration": ("Dialysis membrane cross-section",
                          "A dialysis membrane has tiny pores. Smaller dissolved particles pass through the pores. "
                          "Larger particles are blocked by the membrane. The size difference separates the mixture."),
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
            if scene.get("graph"):
                camera_defect = (re.search(r"\b(camera|pan|zoom)\b", note) and
                                 re.search(r"\b(abrupt|jerky|jerk|fast|jolt\w*|lurch\w*|shak\w*)\b", note))
                fixes=[
                    (("slide","walk","foot"),"character_movement","stride",-.12),
                    (("transition","abrupt","cut"),"scene_transition","transition",.15),
                    (("static","motion","move"),"object_motion","travel",.15),
                    (("layout","generic","composition"),"composition","framing",.08),
                ]
                chosen = ((), "camera_movement", "camera", -.12) if camera_defect else next((
                    idea for idea in fixes if any(word in note for word in idea[0])
                ), None)
                if not camera_defect and re.search(r"\b(camera|pan|zoom)\b", note):
                    chosen = None
                if chosen:
                    _,family,control,delta=chosen
                    previous=scene.get("controls",{}).get(control,DEFAULTS[control])
                    spec=specification(family,previous+delta)
                    if abs(spec["value"]-previous)>.025:
                        refs=sorted({ref for technique in scene.get("techniques",[]) for ref in technique["reference_ids"]})
                        target=add_candidate(technique_id(key_feedback),spec,{
                            "schema":2,"feedback":key_feedback,"generation":key,"time":rating.seconds,
                            "scene_ordinal":scene["ordinal"],"note":rating.note.strip(),"references":refs,
                            "baseline_value":previous,"direction":1 if delta>0 else -1,
                            "defect_class":"camera abruptness" if camera_defect else None,
                            "assessment":"Focused scene-control adjustment from reviewer feedback"
                        },connection,family)
            elif (scene["diagram"]["kind"] in {"graph", "architecture"}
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
    } for key, values in CONCEPTS.items()] + [{
        "id":key,"title":title,"duration":16,"subject":"Cinematic","held_out":key in {"cinema-script", "cinema-filtration"},
        "runs":rows("SELECT id,version,preview,video,evaluation,created FROM generation WHERE benchmark=? "
                    "ORDER BY created DESC",(key,)),
    } for key,(title,_) in CINEMATIC.items()]


def launch(concept, version_id=None):
    if concept in CINEMATIC:
        title,script=CINEMATIC[concept]
        return create(GenerateInput(topic=title,script=script,duration=16,quality=480,
                                    narration=False,renderer="native",seed=13),
                      benchmark=concept,version_id=version_id)
    if concept not in CONCEPTS:
        raise ValueError("Benchmark concept not found.")
    title, _, duration = CONCEPTS[concept]
    version_id = version_id or current_version()["id"]
    return create(GenerateInput(topic=title, duration=duration, quality=480, narration=False, renderer="native"),
                  benchmark=concept, version_id=version_id)
