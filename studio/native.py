import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .drawing import CANVASES, drawing
from .hardware import cpu_threads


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


def paint(image, commands, sx, sy):
    brush = ImageDraw.Draw(image)
    for kind, *items in commands:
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


@lru_cache(maxsize=2)
def backdrop(width, height, color, commands, sx, sy):
    image = Image.new("RGB", (width,height), color)
    paint(image, commands, sx, sy)
    return image


def draw_frame(storyboard, scene, seconds, width, height):
    canvas_w, canvas_h = CANVASES[storyboard["aspect"]]
    sx, sy = width/canvas_w, height/canvas_h
    background = storyboard["theme"]["background"]
    commands = drawing(storyboard,scene,seconds)
    # Cinematic gradients are opaque, screen-wide bands. Cache only that prefix;
    # parallax, light, text and actor commands still execute at full precision.
    prefix = []
    for command in commands:
        if command[0] != "rect" or command[1] != 0 or command[3] != canvas_w or command[5] != 0:
            break
        prefix.append(command)
    if prefix and width*height*4 <= 24*1024**2:
        image = backdrop(width,height,background,tuple(prefix),sx,sy).copy()
    else:
        prefix = []
        image = Image.new("RGB", (width,height), background)
    paint(image,commands[len(prefix):],sx,sy)
    return image


def raster_size(scene, width, height):
    factor = 1.5 if height <= 720 else 1.25
    return (round(width*factor),round(height*factor)) if scene.get("graph") else (width,height)


def raster_frame(storyboard, scene, seconds, width, height, previous_frame=None):
    graph = scene.get("graph")
    if not graph:
        return draw_frame(storyboard,scene,seconds,width,height)
    width_, height_ = raster_size(scene,width,height)
    new = draw_frame(storyboard,scene,seconds,width_,height_)
    transition = graph["transition"]
    duration = graph["transition_seconds"]
    if previous_frame is not None and transition != "cut" and seconds < duration:
        from .primitives import easing

        old = (previous_frame if previous_frame.size==new.size
               else previous_frame.resize(new.size,Image.Resampling.BICUBIC))
        t = easing(seconds/duration)
        if transition == "wipe":
            boundary = round(width_*t)
            if boundary:
                old = old.copy()
                old.paste(new.crop((0,0,boundary,height_)),(0,0))
            new = old
        elif transition == "match":
            new = Image.blend(old,new,min(1,t*2))
        elif transition == "morph":
            crop = round(width_*.035*t)
            stretched = old.crop((crop,0,width_-crop,height_)).resize(new.size,Image.Resampling.BICUBIC)
            new = Image.blend(stretched,new,t)
        else:
            new = Image.blend(old,new,t)
    return new


def resize_frame(image, width, height):
    return image if image.size==(width,height) else image.resize((width,height),Image.Resampling.LANCZOS)


def render_frame(storyboard, scene, seconds, width, height, previous_frame=None):
    image = raster_frame(storyboard,scene,seconds,width,height,previous_frame)
    return resize_frame(image,width,height)


def frame_bytes(storyboard, scene, frames, width, height, previous):
    fps = storyboard["fps"]
    if not scene.get("graph") or cpu_threads() == 1:
        for index in range(frames):
            yield render_frame(storyboard,scene,index/fps,width,height,previous).tobytes()
        return

    def finish(image):
        return resize_frame(image,width,height).tobytes()

    # Keep at most one pending resize while the main thread draws the next frame.
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="studio-resize") as executor:
        pending = None
        for index in range(frames):
            image = raster_frame(storyboard,scene,index/fps,width,height,previous)
            if pending is not None:
                yield pending.result()
            pending = executor.submit(finish,image)
        if pending is not None:
            yield pending.result()


def render_native(storyboard, scene, frames, quality, output, ffmpeg, progress=lambda *_: None):
    width, height = dimensions(storyboard["aspect"], quality)
    fps = storyboard["fps"]
    previous = None
    if scene.get("graph") and scene["ordinal"] > 1 and scene["graph"]["transition"] != "cut":
        preceding = storyboard["scenes"][scene["ordinal"]-2]
        previous = draw_frame(storyboard,preceding,preceding["duration"],width,height)
        previous = previous.resize(raster_size(scene,width,height),Image.Resampling.BICUBIC)
    args = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
        "-threads", str(cpu_threads()), "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(output),
    ]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as process:
        try:
            for index, data in enumerate(frame_bytes(storyboard,scene,frames,width,height,previous)):
                process.stdin.write(data)
                if index % 15 == 0:
                    progress(index/frames)
            process.stdin.close()
            if process.wait(timeout=30):
                raise RuntimeError("FFmpeg failed to encode the animation.")
        finally:
            if process.poll() is None:
                process.kill()
