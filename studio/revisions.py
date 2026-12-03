from copy import deepcopy

from pydantic import BaseModel, ConfigDict, Field

from .planning import build_stage
from .scenegraph import Stage
from .store import db, dump, now, uid


class SceneRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None,max_length=100,min_length=1)
    graph: Stage | None = None
    regenerate: bool = False


def revise(generation, ordinal, change):
    plan = deepcopy(generation["storyboard"])
    if not 1<=ordinal<=len(plan["scenes"]):
        raise ValueError("Scene not found.")
    scene = plan["scenes"][ordinal-1]
    graph = scene.get("graph")
    if change.regenerate:
        if not graph:
            raise ValueError("Regeneration needs a cinematic scene graph. Basic scenes support editing the title.")
        asset = next((actor["asset"] for actor in graph["actors"] if actor["id"]=="subject"),None)
        if not asset:
            raise ValueError("Choose or edit a valid subject in the scene graph.")
        attempt=scene.get("revision",0)+1
        scene["graph"]=build_stage(asset,scene.get("intent","establish"),ordinal-1,plan.get("seed",0)+attempt,
                                   route=scene.get("diagram", {}).get("semantic", {}).get("route"))
        shift = (-.09,.085,-.045)[(attempt-1)%3]
        camera = scene["graph"]["camera"]
        for frame in (camera[1:-1] if asset == "tree" else camera[1:]):
            frame["x"] += shift
            frame["scale"] += (.055,.02,.09)[(attempt-1)%3]
        for actor in scene["graph"]["actors"]:
            if actor["id"]=="subject":
                for frame in actor["keyframes"]:
                    frame["x"] -= shift*.45
        if scene.get("controls",{}).get("transition") is not None:
            scene["graph"]["transition_seconds"]=scene["controls"]["transition"]
        scene["revision"]=attempt
    if change.graph:
        scene["graph"]=change.graph.model_dump()
    if change.title:
        scene["title"]=change.title
        scene.pop("fitted_title",None)
    if scene.get("graph"):
        scene["camera"]=scene["graph"]["camera"]
        scene["transition"]=scene["graph"]["transition"]
    if any(item.get("graph") for item in plan["scenes"]):
        plan["schema"]=2
    plan["revision_of"]=generation["id"]
    plan["revised_scene"]=ordinal
    key=uid()
    with db() as connection:
        connection.execute("INSERT INTO generation VALUES(?,?,?,?,?,NULL,NULL,NULL,NULL,?)",
                           (key,plan["title"],generation["version"],dump(plan),dump(generation["options"]),now()))
    return {"id":key,"storyboard":plan}
