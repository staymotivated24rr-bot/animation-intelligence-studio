"""Manim renderer entry point. Reads approved storyboard data and writes a clip."""

import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from manim import Circle, Line, Polygon, Rectangle, RoundedRectangle, Scene, Text, VGroup
from manim import ValueTracker, linear, tempconfig

from .drawing import CANVASES, drawing


@lru_cache(maxsize=256)
def glyph(text, size, color):
    return Text(text, font_size=size * .76, color=color, disable_ligatures=True)


def build(commands, width, height, factor):
    def point(x, y):
        return np.array([(x-width/2)*factor, (height/2-y)*factor, 0])

    group = VGroup()
    for kind, *items in commands:
        if kind == "text":
            x, y, text, size, color, align = items
            if not text:
                continue
            obj = glyph(text, size * 540 / height, color).copy()
            direction = .5 if align == "left" else -.5 if align == "right" else 0
            obj.move_to(point(x, y) + np.array([obj.width*direction, 0, 0]))
        elif kind == "line":
            a, b, c, d, color, weight = items
            if abs(a-c)+abs(b-d) < .001:
                continue
            obj = Line(point(a, b), point(c, d), color=color, stroke_width=weight)
        else:
            if kind == "rect":
                x, y, width_, height_, radius, fill, stroke, weight = items
                if width_ < .05 or height_ < .05:
                    continue
                size = {"width": width_*factor, "height": height_*factor}
                if radius:
                    obj = RoundedRectangle(corner_radius=min(radius, width_/2, height_/2)*factor, **size)
                else:
                    obj = Rectangle(**size)
                obj.move_to(point(x+width_/2, y+height_/2))
            elif kind == "circle":
                x, y, radius, fill, stroke, weight = items
                obj = Circle(radius=radius*factor, num_components=8).move_to(point(x, y))
            elif kind == "polygon":
                coordinates, fill, stroke, weight = items
                obj = Polygon(*(point(x, y) for x, y in coordinates))
            obj.set_fill(fill or stroke, opacity=1 if fill else 0)
            obj.set_stroke(stroke, width=weight)
        group.add(obj)
    return group


def render_clip(request):
    storyboard, scene = request["storyboard"], request["scene"]
    w, h = CANVASES[storyboard["aspect"]]
    factor = 8/h
    fps = storyboard["fps"]
    output = Path(request["output"]).resolve()

    def frame(seconds):
        return build(drawing(storyboard, scene, seconds), w, h, factor)

    class StudioClip(Scene):
        def construct(self):
            tracker = ValueTracker(0)
            diagram = frame(0)
            diagram.add_updater(lambda group: group.become(frame(tracker.get_value())))
            self.add(diagram)
            self.play(tracker.animate.set_value(request["frames"]/fps),
                      run_time=request["frames"]/fps, rate_func=linear)

    with tempconfig({
        "media_dir": str(output.parent / "manim-cache"), "output_file": str(output),
        "pixel_width": request["width"], "pixel_height": request["height"], "frame_width": w*factor,
        "frame_height": 8, "frame_rate": fps, "background_color": storyboard["theme"]["background"],
        "format": "mp4", "disable_caching": True, "renderer": "cairo", "progress_bar": "none",
        "verbosity": "ERROR",
    }):
        StudioClip().render()
    if not output.is_file():
        raise RuntimeError("Manim did not produce the requested MP4.")


if __name__ == "__main__":
    render_clip(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
