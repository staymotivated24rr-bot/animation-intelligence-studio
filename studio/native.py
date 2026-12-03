import os
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .drawing import CANVASES, drawing


def dimensions(aspect, quality):
    w, h = CANVASES[aspect]
    scale = quality / min(w, h)
    return 2*round(w*scale/2), 2*round(h*scale/2)


@lru_cache(maxsize=72)
def font(size):
    candidates = [
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "segoeui.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default(size=size)


def render_frame(storyboard, scene, seconds, width, height):
    canvas_w, canvas_h = CANVASES[storyboard["aspect"]]
    sx, sy = width/canvas_w, height/canvas_h
    image = Image.new("RGB", (width, height), storyboard["theme"]["background"])
    brush = ImageDraw.Draw(image)
    for kind, *items in drawing(storyboard, scene, seconds):
        if kind == "text":
            x, y, text, size, color, align = items
            face = font(max(4, round(size*sx)))
            anchor = {"left": "lm", "center": "mm", "right": "rm"}[align]
            brush.text((x*sx, y*sy), text, fill=color, font=face, anchor=anchor)
        elif kind == "line":
            a, b, c, d, color, weight = items
            brush.line((a*sx, b*sy, c*sx, d*sy), fill=color, width=max(1, round(weight*sx)))
        elif kind == "rect":
            x, y, w, h, r, fill, stroke, weight = items
            if w > 0 and h > 0:
                brush.rounded_rectangle((x*sx, y*sy, (x+w)*sx, (y+h)*sy), r*sx,
                                        fill=fill, outline=stroke, width=max(1, round(weight*sx)))
        elif kind == "circle":
            x, y, radius, fill, stroke, weight = items
            brush.ellipse(((x-radius)*sx, (y-radius)*sy, (x+radius)*sx, (y+radius)*sy),
                          fill=fill, outline=stroke, width=max(1, round(weight*sx)))
        elif kind == "polygon":
            points, fill, stroke, weight = items
            brush.polygon([(x*sx, y*sy) for x, y in points],
                          fill=fill, outline=stroke, width=max(1, round(weight*sx)))
    return image


def render_native(storyboard, scene, frames, quality, output, ffmpeg, progress=lambda *_: None):
    width, height = dimensions(storyboard["aspect"], quality)
    fps = storyboard["fps"]
    args = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
        "-threads", "2", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(output),
    ]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as process:
        try:
            for index in range(frames):
                frame = render_frame(storyboard, scene, index/fps, width, height)
                process.stdin.write(frame.tobytes())
                if index % 15 == 0:
                    progress(index/frames)
            process.stdin.close()
            if process.wait(timeout=30):
                raise RuntimeError("FFmpeg failed to encode the animation.")
        finally:
            if process.poll() is None:
                process.kill()
