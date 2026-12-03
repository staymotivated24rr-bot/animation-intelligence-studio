"""Measured scene checks and conservative corrections for native renders."""

import math

import cv2
import numpy as np

from .cinematic import caption_title, graph_checks, interpolate, scene_style
from .drawing import CANVASES
from .motion import FrameReader, read_frame
from .native import dimensions, font, raster_size


def title_layout(plan, scene, quality):
    width, height = CANVASES[plan["aspect"]]
    raster_width, _ = raster_size(scene, *dimensions(plan["aspect"], quality))
    scale = raster_width / width
    safe = min(width, height) * .046
    content, size = caption_title(scene, width)
    face = font(max(4, round(size * scale)))
    text_right = face.getbbox(content, anchor="lm")[2] / scale + safe * 1.3
    return {"text": content, "font_size": size, "available": width - safe * 2.6,
            "overflow": round(max(0, text_right - (width - safe * 1.3)), 3), "font_scale": scale}


def fitted_title(layout):
    content, size = layout["text"], layout["font_size"]
    scale = layout["font_scale"]
    available = layout["available"] - 1
    for reduced in range(int(size), round(size * .76) - 1, -1):
        face = font(max(4, round(reduced * scale)))
        if face.getbbox(content, anchor="lm")[2] <= available * scale:
            return {"text": content, "size": reduced}
    while content and face.getbbox(content + "…", anchor="lm")[2] > available * scale:
        content = content[:-1]
    return {"text": content.rstrip() + "…", "size": reduced}


def scene_review(file, plan, scene, frames, quality):
    cap = min(frames-1, max(0, round(scene["graph"]["transition_seconds"] * plan["fps"])))
    if scene["graph"]["transition"] == "cut":
        cap = 0
    samples = np.unique(np.linspace(cap, frames-1, min(10, frames), dtype=int))
    contrast, differences = [], []
    previous = None
    with FrameReader(file) as reader:
        for sample in samples:
            frame = read_frame(reader, float(sample) / plan["fps"])
            if frame is None:
                continue
            gray = cv2.cvtColor(cv2.resize(frame, (128, 96), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            body = gray[15:84, 8:120]
            contrast.append(float(np.std(body)))
            if previous is not None:
                differences.append(round(float(np.mean(cv2.absdiff(previous, body))), 3))
            previous = body
    title = title_layout(plan, scene, quality)
    flags = []
    if title["overflow"] > 0:
        flags.append("title exceeds safe area")
    if differences and max(differences) < .12:
        flags.append("low sampled motion outside the title area")
    if contrast and max(contrast) < 8:
        flags.append("low sampled body contrast")
    if differences and max(differences) > 18:
        flags.append("large luminance change between samples")
    return {"scene": scene["ordinal"], "decoded_samples": len(contrast), "requested_samples": len(samples),
            "body_changes": differences, "body_contrast": [round(value, 2) for value in contrast],
            "graph": graph_checks(scene, plan), "title": title, "flags": flags}


def accept_fit(before, after):
    a, b = before["body_changes"], after["body_changes"]
    return (before["title"]["overflow"] > 0 and after["title"]["overflow"] == 0
            and after["decoded_samples"] == before["decoded_samples"] == before["requested_samples"]
            and len(a) == len(b) and all(abs(first-second) <= .15 for first, second in zip(a, b)))


def camera_peak_speed(plan, scene, frames):
    style = scene_style(scene, plan)
    scale = .55 + style["camera"] * 2.3
    seconds = min(scene["duration"], frames / plan["fps"])
    poses = [interpolate(scene["graph"]["camera"], sample * seconds / scene["duration"] / 30)[:3]
             for sample in range(31)]
    return max(math.dist(first, second) for first, second in zip(poses, poses[1:])) * scale * 30 / seconds
