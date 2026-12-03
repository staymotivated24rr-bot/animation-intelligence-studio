"""Logical canvas and shared animation drawing instructions."""

import math
import textwrap

from .primitives import character, focus, transform

CANVASES = {"16:9": (960, 540), "9:16": (540, 960), "1:1": (720, 720)}
DEFAULT_THEME = {"background": "#141720", "surface": "#1d2230", "text": "#f5f1e8",
                 "muted": "#a2abbb", "line": "#41495a", "accent": "#ccf896", "secondary": "#9faeff"}


def lerp(a, b, t):
    return a + (b-a)*t


def transparent_color(background, color, opacity):
    components = [int(lerp(int(background[i:i+2], 16), int(color[i:i+2], 16), opacity)) for i in (1, 3, 5)]
    return "#" + "".join(f"{c:02x}" for c in components)


def arrow(canvas, a, b, color, weight=2):
    canvas.append(("line", *a, *b, color, weight))
    angle = math.atan2(b[1]-a[1], b[0]-a[0])
    for direction in (-1, 1):
        theta = angle + direction*.43
        canvas.append(("line", *b, b[0]-9*math.cos(theta), b[1]-9*math.sin(theta), color, weight))


def graph(canvas, data, changes, area, theme, seconds):
    x, y, w, h = area
    positions = {item["id"]: (x+w*item["x"], y+h*item["y"]) for item in data["objects"]}
    visited = data.get("path", [])
    for a, b in data["edges"]:
        canvas.append(("line", *positions[a], *positions[b],
                       theme["secondary"] if a in visited and b in visited else theme["line"], 3))
    before = positions[data.get("previous", data["focus"])]
    active = positions[data["focus"]]
    fx, fy = focus(before, active, seconds, changes)
    glow = transparent_color(theme["surface"], theme["accent"], changes["glow"])
    canvas.append(("circle", fx, fy, 32, glow, glow, 1))
    for node in data["objects"]:
        a, b = positions[node["id"]]
        highlighted = node["id"] == data["focus"]
        color = theme["accent"] if highlighted else theme["surface"]
        stroke = theme["secondary"] if node["id"] in visited else theme["line"]
        canvas.append(("circle", a, b, 24, color, stroke, 2))
        canvas.append(("text", a, b, node["label"], 15, theme["background"] if highlighted else theme["text"], "center"))
    path = "  /  ".join("Goal" if value == "G" else value for value in visited)
    if path:
        canvas.append(("text", x+w/2, y+h*.98, f"PATH   {path}", 15, theme["secondary"], "center"))


def arrays(canvas, data, area, theme, fraction):
    x, y, w, h = area
    rows = data["arrays"]
    box = min(54, (w-25) / (max(map(len, rows)) * 1.1), h/(len(rows)*1.4))
    for i, row in enumerate(rows):
        spacing = box*1.1
        start = x + (w-len(row)*spacing)/2
        top = y + (i+1)*h/(len(rows)+1) - box/2
        for j, value in enumerate(row):
            left = start + j*spacing
            limits = data.get("bounds")
            choose = (j == limits[1] if limits else i == len(rows)-1)
            fill = theme["accent"] if choose else theme["background"]
            if choose:
                fill = transparent_color(theme["surface"], fill, min(1, .36+fraction*2))
            canvas.append(("rect", left, top, box, box, 7, fill, theme["line"], 1.6))
            canvas.append(("text", left+box/2, top+box/2, str(value), min(24, box*.40),
                           theme["background"] if choose else theme["text"], "center"))


def grids(canvas, data, area, theme, fraction):
    x, y, w, h = area
    gap = 18
    matrices = data["grids"]
    largest = max(max(len(grid), len(grid[0])) for grid in matrices)
    tile = min(36, (w-gap*(len(matrices)+1))/(largest*len(matrices)), (h-52)/largest)
    offset = (w - len(matrices)*(tile*largest+gap) + gap)/2
    for index, matrix in enumerate(matrices):
        start = x+offset+index*(tile*largest+gap)
        top = y+(h-len(matrix)*tile)/2-12
        for i, row in enumerate(matrix):
            for j, value in enumerate(row):
                fill = theme["accent"] if value else theme["background"]
                if index:
                    fill = transparent_color(theme["background"], fill, min(1, fraction*3 + .22))
                canvas.append(("rect", start+j*tile, top+i*tile, tile-2, tile-2, 3, fill, theme["line"], 1))
                if data.get("kernel") and index == 0:
                    cursor = 1+int(fraction*3) % 3
                    if abs(i-2)+abs(j-cursor) <= 1:
                        canvas.append(("rect", start+j*tile, top+i*tile, tile-2, tile-2, 3,
                                       None, theme["secondary"], 2.5))
        canvas.append(("text", start+len(matrix[0])*tile/2, top+len(matrix)*tile+25,
                       data["labels"][index], min(17, tile*.8), theme["muted"], "center"))


def table(canvas, data, area, theme):
    x, y, w, h = area
    grid = [data["headers"], *data["rows"]]
    rows, columns = len(grid), len(grid[0])
    col_w = min(w*.9/columns, 215)
    row_h = min(h*.7/rows, 53)
    left, top = x+(w-col_w*columns)/2, y+(h-row_h*rows)/2
    for i, row in enumerate(grid):
        for j, value in enumerate(row):
            a, b = left+j*col_w, top+i*row_h
            canvas.append(("rect", a, b, col_w-3, row_h-3, 4,
                           theme["line"] if not i else theme["background"], theme["line"], 1))
            size = min(19, col_w/(max(len(value), 6)*.65), row_h*.44)
            canvas.append(("text", a+col_w/2, b+row_h/2, value, size,
                           theme["secondary"] if not i else theme["text"], "center"))


def cycle(canvas, data, area, theme):
    x, y, w, h = area
    n = len(data["stages"])
    points = [(x+w*.5+math.cos(i*math.tau/n-math.pi/2)*w*.34,
               y+h*.5+math.sin(i*math.tau/n-math.pi/2)*h*.33) for i in range(n)]
    for index, a in enumerate(points):
        b = points[(index+1)%n]
        arrow(canvas, (lerp(a[0], b[0], .2), lerp(a[1], b[1], .2)),
              (lerp(a[0], b[0], .76), lerp(a[1], b[1], .76)), theme["line"], 2.5)
    for i, (a, b) in enumerate(points):
        active = i == data["selected"]
        color = theme["accent"] if active else theme["background"]
        canvas.append(("rect", a-43, b-16, 86, 32, 7, color, theme["line"], 2))
        canvas.append(("text", a, b, data["stages"][i], 14,
                       theme["background"] if active else theme["text"], "center"))


def mascot(canvas, data, area, theme, seconds):
    x, y, w, h = area
    floor = y+h*.84
    mode = data.get("mode", "walk")
    pose = character(seconds, mode)
    hx, hy = pose["hip"]
    scale = min(h/225, w/560, 1.32)
    dx = x+w*.2 if mode in {"walk", "run"} else x+w*.5
    dy = floor-158*scale

    def point(a, b):
        return dx+a*scale, dy+b*scale

    canvas.append(("line", x+w*.06, floor+3, x+w*.94, floor+3, theme["line"], 2))
    for index, (knee, foot, planted) in enumerate(reversed(pose["feet"])):
        ink = theme["secondary"] if index == 0 else theme["accent"]
        canvas.append(("line", *point(hx, hy), *point(*knee), ink, 8))
        canvas.append(("line", *point(*knee), *point(*foot), ink, 8))
        canvas.append(("line", *point(foot[0]-5, foot[1]), *point(foot[0]+13, foot[1]), ink, 6))
        if planted:
            canvas.append(("circle", *point(*foot), 3, theme["text"], theme["text"], 1))
    torso = point(hx, hy-27)
    top = point(hx+5, hy-64)
    canvas.append(("line", *point(hx, hy), *torso, theme["accent"], 19))
    swing = math.sin(seconds*math.tau/1.05)*21 if mode in {"walk", "run"} else 8
    hand = pose.get("hand") or (swing, -8)
    canvas.append(("line", *torso, *point(hx+hand[0]/2, hy+hand[1]/2-7), theme["secondary"], 6))
    canvas.append(("line", *point(hx+hand[0]/2, hy+hand[1]/2-7), *point(hx+hand[0], hy+hand[1]),
                   theme["secondary"], 6))
    canvas.append(("circle", *top, 21*scale*pose.get("turn", 1), theme["accent"], theme["line"], 2))
    eye = 2 if pose.get("blink") else 4
    canvas.append(("rect", top[0]+6*scale, top[1]-2*scale, 8*scale, eye*scale,
                   1, theme["background"], theme["background"], 1))


def object_demo(canvas, data, area, theme, fraction):
    x, y, w, h = area
    mode = data.get("mode", "rotate")
    a, b, angle, sx, sy = transform(fraction, mode, x+w/2, y+h/2)
    if mode == "parallax":
        for index in range(3):
            offset = (fraction-.5)*80*(index+.6)
            canvas.append(("rect", a-130+index*64+offset, b-54+index*12, 90, 85, 9,
                           theme["line"] if index < 2 else theme["secondary"], theme["muted"], 1))
        return
    if mode in {"particles", "exploded"}:
        for index in range(12 if mode == "particles" else 5):
            theta = index*math.tau/(12 if mode == "particles" else 5)
            r = (24+(index % 3)*20) * fraction*2
            canvas.append(("circle", a + math.cos(theta)*r, b + math.sin(theta)*r,
                           5 if mode == "particles" else 19, theme["accent"], theme["secondary"], 2))
        return
    if mode == "mask":
        canvas.append(("rect", a-70, b-40, 140, 80, 0, theme["background"], theme["line"], 2))
        canvas.append(("rect", a-68, b-38, 136*max(.01, fraction), 76, 0, theme["accent"], theme["accent"], 1))
        return
    spokes = []
    for index in range(4):
        theta = index * math.pi/2 + angle
        radius = 45*(1+fraction*.45*(index % 2)) if mode == "morph" else 45
        spokes.append((a+math.cos(theta)*radius*sx, b+math.sin(theta)*radius*sy))
    canvas.append(("polygon", spokes, theme["accent"], theme["secondary"], 2))


def wrap_lines(text, count, max_chars):
    lines = textwrap.wrap(text, width=max_chars, break_long_words=True, break_on_hyphens=False)
    if len(lines) > count:
        lines = lines[:count]
        lines[-1] = lines[-1][:max_chars-1].rstrip() + "…"
    return lines


def drawing(storyboard, scene, seconds):
    if scene.get("graph"):
        from .cinematic import cinematic_commands

        return cinematic_commands(storyboard, scene, seconds)
    width, height = CANVASES[storyboard["aspect"]]
    theme = storyboard["theme"]
    boundary = 29 if width < 700 else 47
    heading_size = 34 if width < 700 else 39
    title = wrap_lines(scene["title"], 2, int((width-boundary*2)/(heading_size*.61)))
    stage_top = 112 + (len(title)-1)*43
    stage_height = height-stage_top-(128 if height > 600 else 115)
    canvas = [
        ("text", boundary, 32, storyboard["title"].upper()[:42], 12, theme["secondary"], "left"),
        ("text", width-boundary, 32, f"{scene['ordinal']:02d} / {len(storyboard['scenes']):02d}", 12,
         theme["muted"], "right"),
        ("rect", boundary, stage_top, width-2*boundary, stage_height, 13,
         theme["surface"], theme["line"], 1),
    ]
    for index, line in enumerate(title):
        canvas.append(("text", boundary, 73+index*43, line, heading_size, theme["text"], "left"))
    area = (boundary+18, stage_top+13, width-2*boundary-36, stage_height-26)
    data = scene["diagram"]
    kind = data["kind"]
    fraction = min(1, max(0, seconds/scene["duration"]))
    if kind in {"graph", "architecture"}:
        graph(canvas, data, storyboard["focus"], area, theme, seconds)
    elif kind == "arrays":
        arrays(canvas, data, area, theme, fraction)
    elif kind == "grids":
        grids(canvas, data, area, theme, fraction)
    elif kind in {"table", "matrix", "derivation"}:
        table(canvas, data, area, theme)
    elif kind == "cycle":
        cycle(canvas, data, area, theme)
    elif kind == "character":
        mascot(canvas, data, area, theme, seconds)
    elif kind in {"object", "camera"}:
        object_demo(canvas, data, area, theme, fraction)
    else:
        lines = wrap_lines(data.get("text", scene["narration"]), 5, 36 if width < 700 else 50)
        for i, line in enumerate(lines):
            canvas.append(("text", width/2, stage_top+stage_height/2 + (i-(len(lines)-1)/2)*34,
                           line, 23, theme["text"], "center"))
    caption = wrap_lines(scene["narration"], 2, int((width-boundary*2)/(17*.58)))
    for index, line in enumerate(caption):
        canvas.append(("text", boundary, height-72+index*23, line, 17, theme["muted"], "left"))
    canvas.append(("line", boundary, height-19, width-boundary, height-19, theme["line"], 2))
    elapsed = min(1, (scene["start"] + seconds)/storyboard["duration"])
    canvas.append(("line", boundary, height-19, boundary+(width-2*boundary)*elapsed,
                   height-19, theme["accent"], 2))
    return canvas
