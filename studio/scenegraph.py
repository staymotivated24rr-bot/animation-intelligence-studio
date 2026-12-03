"""Validated, renderer-neutral scene data. Assets are names in a checked-in catalog."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Asset = Literal["landscape", "mountains", "laboratory", "starfield", "trail", "explorer",
                "tree", "terrain", "flow", "orbit", "compare", "diagram", "instrument",
                "cloud", "particle_field", "marker", "grid", "machine", "building", "sphere", "size_filter"]


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Pose(Data):
    t: float = Field(ge=0, le=1)
    x: float = Field(ge=-2, le=2)
    y: float = Field(ge=-2, le=2)
    scale: float = Field(default=1, ge=.05, le=4)
    angle: float = Field(default=0, ge=-720, le=720)
    ease: Literal["linear", "smooth", "settle"] = "smooth"


class Actor(Data):
    id: str = Field(pattern=r"^[\w-]{1,32}$")
    asset: Asset
    role: str = Field(default="", max_length=64)
    parent: str | None = None
    depth: float = Field(default=1, ge=0, le=2)
    layer: Literal["background", "stage", "foreground"] = "stage"
    size: float = Field(default=.28, ge=.035, le=2)
    motion: Literal["static", "walk", "run", "point", "think", "jump", "turn", "blink", "react",
                    "celebrate", "orbit", "pulse", "reveal"] = "static"
    entry: float = Field(default=0, ge=0, le=1)
    exit: float = Field(default=1, ge=0, le=1)
    keyframes: list[Pose] = Field(min_length=1, max_length=24)
    mask: Literal["none", "progressive"] = "none"

    @model_validator(mode="after")
    def ordered(self):
        if self.entry >= self.exit or any(a.t >= b.t for a, b in zip(self.keyframes, self.keyframes[1:])):
            raise ValueError("Actor visibility and keyframes must be strictly ordered.")
        return self


class Stage(Data):
    schema_version: Literal[2] = 2
    actors: list[Actor] = Field(min_length=1, max_length=30)
    camera: list[Pose] = Field(min_length=1, max_length=12)
    lighting: Literal["dawn", "laboratory", "twilight"] = "laboratory"
    transition: Literal["cut", "dissolve", "wipe", "match", "morph"] = "cut"
    transition_seconds: float = Field(default=.4, ge=0, le=1.25)
    renderer: Literal["native"] = "native"

    @model_validator(mode="after")
    def check_graph(self):
        processed = set()
        for actor in self.actors:
            if actor.id in processed or (actor.parent is not None and actor.parent not in processed):
                raise ValueError("Use unique actor IDs and place each parent before its children.")
            processed.add(actor.id)
        if any(a.t >= b.t for a, b in zip(self.camera, self.camera[1:])):
            raise ValueError("Camera keyframes must be strictly ordered.")
        return self
