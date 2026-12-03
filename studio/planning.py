"""Plan original scenes from bounded local semantic rules or an explicit local model."""

import json
import os
import re
from typing import Protocol
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from .concepts import BUILDERS
from .mechanisms import FILTER_PHASES, filter_narrative
from .scenegraph import Actor, Pose, Stage

WORDS = re.compile(r"[\w-]+", re.UNICODE)
STOP = set("a an the then this that these those and or through while from into with when where your our each here there some".split())
TERRAIN = re.compile(r"\b(rain shadow|leeward|windward|mountains?|orographic|ridges?)\b", re.I)
SEARCH = re.compile(r"\b(backtrack\w*|search tree|dead[ -]end|branch\w*|junction|choice point|maze)\b", re.I)
RELATIONS = [
    (r"\b(orbit\w*|revolv\w*)\b", "orbit"),
    (r"\b(compares?|versus|contrast\w*|differ\w*|larger|smaller|increases?|decreases?|compares?)\b", "compare"),
    (r"\b(transfers?|flows?|moves?|push\w*|pull\w*|collect\w*|travel\w*|spread\w*|pass\w*|sends?)\b", "flow"),
    (r"\b(stages?|steps?|divide\w*|splits?|merg\w*|sort\w*|process\w*|build\w*|connect\w*|transform\w*|causes?|depends)\b", "diagram"),
]


class Planner(Protocol):
    def illustrate(self, script: str, title: str, concept: str | None) -> list[dict]: ...


def words(s):
    return WORDS.findall(s)


def narrations(script):
    # Extract exact slices. No generated prose replaces the user's narration.
    chunks = re.split(r"(?<=[.!?])(?=\s)|(?<=\n)(?=\S)", script)
    chunks = [s for s in chunks if s.strip()]
    if not chunks:
        raise ValueError("Enter a narration script.")
    if len(chunks) > 14:
        target = (len(chunks)+11)//12
        chunks = ["".join(chunks[i:i+target]) for i in range(0, len(chunks), target)]
    return chunks


def labels(text, count=3):
    terms = [word for word in words(text) if word.casefold() not in STOP and len(word) > 2]
    return list(dict.fromkeys(terms))[:count]


def actor(identifier, asset, x, y, *, role="", size=.3, layer="stage", depth=1, motion="static",
          path=None, parent=None, mask="none"):
    return Actor(id=identifier, asset=asset, role=role, size=size, layer=layer, depth=depth,
                 motion=motion, keyframes=path or [Pose(t=0, x=x, y=y)], parent=parent, mask=mask)


def build_stage(asset, narrative, index, seed=0, *, route=None):
    landscape = {"tree":"landscape", "terrain":"mountains", "orbit":"starfield"}.get(asset, "laboratory")
    stations = {"junction": .17, "left": .10, "dead": .085, "right": .25, "goal": .29}
    positions = [stations.get(node, .17) for node in route] if route else [.17, .17]
    gesture = "walk" if len(set(positions)) > 1 else "point"
    guide_path = [Pose(t=i/max(1,len(positions)-1), x=x, y=.83) for i,x in enumerate(positions)]
    actors = [
        actor("backdrop", landscape, .5, .48, layer="background", depth=.15, size=1),
        actor("ground", "trail", .50, .81, layer="background", depth=1.35, size=1),
        actor("subject", asset, .64, .52, size=.58, motion="reveal", mask="progressive"),
        actor("guide", "explorer", positions[0], .83, role="demonstrator", size=.27, motion=gesture, depth=1.18,
              path=guide_path),
        actor("atmosphere", "particle_field", .53, .5, layer="foreground", depth=1.42, size=1, motion="orbit"),
    ]
    if asset == "size_filter":
        actors = [actor("backdrop", "laboratory", .5, .5, layer="background", depth=.15, size=1),
                  actor("subject", asset, .50, .54, size=.72, motion="reveal")]
    transition = "cut" if index == 0 or asset == "tree" else "dissolve"
    pan = .036 + (seed % 5)*.002
    camera = [Pose(t=0,x=0,y=0,scale=1)]
    if asset == "tree" and gesture == "walk":
        # A short push-in draws attention to the action and returns to shared framing at the cut.
        camera.extend([Pose(t=.5, x=pan*.45, y=-.008, scale=1.035), Pose(t=1, x=0, y=0)])
    elif asset != "tree":
        camera.append(Pose(t=1,x=pan,y=-.01,scale=1.06))
    if asset == "size_filter":
        camera = camera[:1]
        transition = "cut"
    return Stage(actors=actors, camera=camera,
                 lighting="twilight" if landscape == "starfield" else "dawn" if landscape != "laboratory"
                 else "laboratory", transition=transition).model_dump()


def search_beat(text, last):
    text = text.casefold()
    if re.search(r"\b(remember|takeaway|in summary|to sum up|the pattern)\b", text) or (
            last == "goal" and re.search(r"\b(successful route|successful path)\b", text)):
        return "recap", [last]
    if re.search(r"\b(backtrack\w*|return\w*|undo\w*|retrac\w*|rewind\w*)\b", text):
        if re.search(r"\b(goal|alternative|right|second|next branch|another branch)\b", text):
            return "return", ["dead", "junction", "right", "goal"] if "goal" in text else ["dead", "junction", "right"]
        return "return", [last, "left", "junction"] if last == "dead" else [last,"junction"]
    if re.search(r"\b(dead[ -]end|fails?|blocked|branch ends|no exit)\b", text):
        return "obstacle", ["left","dead"]
    if re.search(r"\b(goal|solution|succeed\w*|exit|treasure)\b", text):
        return "arrival", ["junction","right","goal"] if last in {"left", "dead", "junction"} else [last,"goal"]
    if re.search(r"\b(right|alternative|next branch|another branch)\b", text):
        return "explore", ["junction","right"]
    if re.search(r"\b(left|choose|try|follow|descend)\b", text):
        return "choose", ["junction","left"]
    return "establish", [last]


def connected_route(previous, planned):
    lineage = {"junction":["junction"],"left":["junction","left"],"dead":["junction","left","dead"],
               "right":["junction","right"],"goal":["junction","right","goal"]}
    route=[previous]
    for target in planned:
        start, end=lineage[route[-1]],lineage[target]
        split=next((index for index,(a,b) in enumerate(zip(start,end)) if a!=b),min(len(start),len(end)))
        route.extend(reversed(start[split-1:-1]))
        route.extend(end[split:])
    return route


def terrain_beat(text, last):
    lower = text.casefold()
    if re.search(r"\b(descend\w*|leeward|dry|rain shadow|sinks?)\b", lower):
        return "descend", 3
    if re.search(r"\b(condens\w*|cloud\w*|rain\w*|precipitat\w*|snow\w*)\b", lower):
        return "condense", 2
    if re.search(r"\b(rises?|lift\w*|ascent|climb\w*|cools?|windward)\b", lower):
        return "rise", 1
    return "establish", last


def concept_frame(concept, position, total):
    steps = BUILDERS[concept]()
    if total == 1:
        return steps[-1]["diagram"]
    return steps[round(position*(len(steps)-1)/(total-1))]["diagram"]


class LocalPlanner:
    def __init__(self, seed=0):
        self.seed = seed

    def illustrate(self, script, title, concept):
        chunks = narrations(script)
        filtering = filter_narrative(chunks)
        if filtering:
            return [self.filter_shot(chunk, beat, index) for index, (chunk, beat) in enumerate(zip(chunks, filtering))]
        document = title+" "+script
        branching = SEARCH.search(document) and (
            re.search(r"\b(backtrack\w*|maze|search tree)\b", document, re.I) or
            re.search(r"\bbranch\w*\b", document, re.I) and re.search(r"\b(junction|choice|return)\b", document, re.I)
        )
        domain = "tree" if concept == "backtracking" or branching else "terrain" if TERRAIN.search(document) and re.search(
            r"\b(wind\w*|rain\w*|leeward|moist\w*|air)\b", document, re.I
        ) else ""
        steps, previous, terrain = [], "junction", 0
        last_relation, relation_terms = None, set()
        for index, chunk in enumerate(chunks):
            phase = "establish"
            if domain == "tree":
                phase, route = search_beat(chunk, previous)
                route=connected_route(previous,route)
                previous = route[-1]
                diagram = {"kind": "object", "mode": "translate", "semantic": {"route": route}}
                asset = "tree"
            elif domain == "terrain":
                phase, state = terrain_beat(chunk, terrain)
                diagram = {"kind": "object", "mode": "translate", "semantic": {"from": terrain, "to": state}}
                terrain = state
                asset = "terrain"
            elif concept:
                asset = "diagram"
                diagram = concept_frame(concept, index, len(chunks))
            else:
                terms = {term.casefold() for term in labels(chunk, 12)}
                asset = next((kind for pattern, kind in RELATIONS if re.search(pattern, chunk, re.I)), None)
                if last_relation and terms & relation_terms and re.search(r"\b(same|then|continues?|again|circuit)\b", chunk, re.I):
                    asset = last_relation
                if not asset:
                    raise ValueError(f"Local planning could not identify a supported concept or relationship in beat {index+1}. "
                                     "Name the actors and action, supply a storyboard, or choose a planning provider.")
                last_relation, relation_terms = asset, terms
                diagram = {"kind": "object", "mode": "translate", "semantic": {"labels": labels(chunk)}}
            titles = {"choose":"Commit to a branch","return":"Return to the choice","explore":"Try the alternative",
                      "arrival":"Reach the goal","obstacle":"A branch ends","recap":"Choose, test, undo",
                      "rise":"Air rises on the windward side",
                      "condense":"Moisture condenses","descend":"Dry air descends"}
            scene_name = titles.get(phase) or ("The choice point" if asset == "tree" else
                         "Wind crosses a ridge" if asset == "terrain" else " ".join(labels(chunk, 6)).capitalize())
            steps.append({"title": scene_name[:85] or title, "narration": chunk, "diagram": diagram,
                          "graph": build_stage(asset, phase, index, self.seed,
                                               route=route if asset == "tree" else None), "intent": phase,
                          "terms": labels(chunk, 8), "weight": max(.5, len(words(chunk))/7)})
        return steps

    def filter_shot(self, chunk, beat, index):
        return {"title": FILTER_PHASES[beat.phase], "narration": chunk,
                "diagram": {"kind": "object", "mode": "translate", "semantic": {"filter_phase": beat.phase,
                            "small_crossed": beat.small_crossed, "large_stopped": beat.large_stopped}},
                "graph": build_stage("size_filter", beat.phase, index, self.seed), "intent": beat.phase,
                "terms": labels(chunk, 8), "weight": max(.5, len(words(chunk))/7),
                "planning_evidence": {"mechanism": "size-selective barrier", "narration_matches": list(beat.evidence)}}


SHOT_INSTRUCTION = (
    "Design one visual shot per narration fragment, in exact order. Return a JSON object with a shots array. "
    "Each shot has an asset (flow, orbit, compare or diagram) and labels (up to four short, concrete terms "
    "supported by that fragment). Do not add narration, facts, code or external asset URLs."
)


def model_steps(chunks, result, title, seed):
    shots = result.get("shots") if isinstance(result,dict) else None
    if not isinstance(shots,list) or len(shots)!=len(chunks):
        raise ValueError("The planner must return one visual shot per narration beat.")
    steps=[]
    for index,(chunk,shot) in enumerate(zip(chunks,shots)):
        if not isinstance(shot,dict) or set(shot)!={"asset","labels"}:
            raise ValueError("The planner returned unsupported shot fields.")
        asset=shot["asset"]
        labels=shot["labels"]
        if (asset not in ("flow","orbit","compare","diagram") or not isinstance(labels,list) or
                len(labels)>4 or any(not isinstance(term,str) or len(term)>80 for term in labels)):
            raise ValueError("The planner used unsupported visualization data.")
        terms=[" ".join(term.split())[:28] for term in labels if term.strip()]
        steps.append({"title":" · ".join(terms)[:85] or title,"narration":chunk,
                      "diagram":{"kind":"object","mode":"translate","semantic":{"labels":terms}},
                      "graph":build_stage(asset,"establish",index,seed),"intent":"establish",
                      "terms":terms,"weight":max(.5,len(words(chunk))/7)})
    return steps


class LocalModelPlanner:
    def __init__(self, seed=0):
        self.model = os.environ.get("STUDIO_LOCAL_PLANNER_MODEL")
        self.seed = seed

    def illustrate(self, script, title, concept):
        if not self.model:
            raise ValueError("Set STUDIO_LOCAL_PLANNER_MODEL to a model already installed in the local Ollama service.")
        chunks = narrations(script)
        data = json.dumps({"model": self.model, "stream": False, "format": "json",
                           "options": {"temperature": 0, "seed": self.seed},
                           "messages":[{"role":"system","content":SHOT_INSTRUCTION},
                                       {"role":"user","content":json.dumps(chunks)}]}).encode()
        request = Request("http://127.0.0.1:11434/api/chat", data=data, headers={"Content-Type":"application/json"})
        try:
            with build_opener(ProxyHandler({})).open(request, timeout=120) as response:
                result = json.loads(response.read(1_000_000))
            return model_steps(chunks,json.loads(result["message"]["content"]),title,self.seed)
        except (URLError, OSError, KeyError, TypeError, json.JSONDecodeError) as error:
            raise ValueError("The local planning service did not return a valid storyboard. Check the configured model and Ollama.") from error
