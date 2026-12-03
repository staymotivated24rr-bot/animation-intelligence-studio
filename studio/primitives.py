"""Reusable functions that emit renderer-independent drawing commands."""

import math

FOCUS_BASE = {"kind": "subject_focus", "ease_seconds": .62, "travel": .3, "glow": .32}
SPECS = {
    "subject_focus": ("Subject focus", "Motion", {"ease_seconds": [0.25, 1.4], "travel": [0.1, 0.65],
                                                  "glow": [0.15, 0.7]}, "Focus motion uses a normalized stage."),
    "two_bone_gait": ("Two-bone gait", "Character", {"mode": ["walk", "run"], "cycles": [1, 4]},
                      "Procedural side view with fixed limb lengths and planted stance."),
    "ballistic_jump": ("Ballistic jump", "Character", {"height": [30, 130]}, "One stylized side-view arc."),
    "face_and_gesture": ("Face and gesture", "Character",
                         {"mode": ["blink", "breathe", "point", "think", "react", "celebrate", "turn"]},
                         "Turn is a planar silhouette change."),
    "object_transform": ("Object transform", "Object",
                         {"mode": ["translate", "rotate", "scale", "morph", "squash", "elastic",
                                   "collision", "orbit", "particles", "mask", "exploded"]},
                         "Morph uses matching polygon vertices."),
    "camera_transform": ("Camera transform", "Camera",
                         {"mode": ["pan", "zoom", "track", "focus", "depth", "parallax"]},
                         "Camera coordinates represent a 2D layer transform."),
    "lesson_diagram": ("Lesson diagrams", "Education",
                          {"diagram": ["graph", "arrays", "grids", "table", "cycle", "card", "matrix",
                                       "derivation", "architecture"]},
                          "Built-in traces cover six concepts. Custom lessons use supplied diagram data."),
}


def easing(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def focus(before, after, seconds, spec):
    u = easing(seconds / spec["ease_seconds"])
    if u == 0:
        return before
    if u == 1:
        return after
    bend = math.sin(math.pi * u) * spec["travel"] * 34
    return (
        before[0] + (after[0]-before[0]) * u,
        before[1] + (after[1]-before[1]) * u - bend,
    )


def joint(a, b, first, second, side=1):
    dx, dy = b[0]-a[0], b[1]-a[1]
    d = max(.001, math.hypot(dx, dy))
    d2 = min(d, first + second - .001)
    midpoint = (first ** 2 - second ** 2 + d2 ** 2)/(2*d2)
    bend = math.sqrt(max(0, first ** 2 - midpoint ** 2))*side
    return (a[0] + dx/d*midpoint - dy/d*bend, a[1] + dy/d*midpoint + dx/d*bend)


def gait(seconds, mode="walk", stride_scale=1):
    period = .70 if mode == "run" else 1.05
    stride = (100 if mode == "run" else 66)*stride_scale
    stance = .42 if mode == "run" else .59
    clock = seconds / period
    center = clock * stride
    hip = (center, (76 if mode=="run" else 71) - math.cos(clock * math.tau * 2) * 4)
    feet = []
    for offset in (0, .5):
        tick = clock + offset
        cycle = math.floor(tick)
        phase = tick - cycle
        planted = (cycle - offset + stance/2)*stride
        if phase <= stance:
            point = (planted, 158)
        else:
            u = (phase-stance)/(1-stance)
            point = (planted+stride*easing(u), 158 - math.sin(math.pi*u)*(32 if mode == "run" else 22))
        feet.append((joint(hip, point, 53, 53, -1), point, phase <= stance))
    return {"hip": hip, "feet": feet}


def character(seconds, mode):
    if mode in {"walk", "run"}:
        return gait(seconds, mode)
    bounce = math.sin(math.tau * seconds)
    height = 0
    if mode == "jump":
        u = min(1, seconds / 1.3)
        height = 95 * 4 * u * (1-u)
    if mode == "breathe":
        height = (1+bounce) * 2.5
    hip = (0, 71-height)
    feet = [((-16, 111-height), (-23, 158-height), height == 0),
            ((16, 111-height), (23, 158-height), height == 0)]
    return {"hip": hip, "feet": feet, "blink": mode == "blink" and .45 < seconds % 1.5 < .61,
            "hand": {"point": (66, -33), "think": (16, -49), "react": (45, -55),
                     "celebrate": (42, -62)}.get(mode),
            "turn": .65 + .35*math.cos(seconds*math.tau) if mode == "turn" else 1}


def transform(t, mode, x, y):
    angle, scale_x, scale_y = 0, 1, 1
    if mode in {"translate", "track", "pan"}:
        x += (easing(t)-.5)*160
    elif mode in {"rotate", "orbit"}:
        angle = math.tau * t
        if mode == "orbit":
            x += 80 * math.cos(angle)
            y += 50 * math.sin(angle)
    elif mode in {"scale", "zoom", "depth", "focus"}:
        scale_x = scale_y = .55 + easing(t)*.9
    elif mode in {"squash", "collision"}:
        scale_x, scale_y = 1+.25*math.sin(math.tau*t), 1-.3*math.sin(math.tau*t)
    elif mode == "elastic":
        y += 70*math.exp(-4*t)*math.sin(t*math.tau*2.5)
    return x, y, angle, scale_x, scale_y


def run_checks(spec):
    tests = {
        "focus starts on source": focus((0, 0), (10, 0), 0, spec) == (0, 0),
        "focus ends on target": focus((0, 0), (10, 0), spec["ease_seconds"], spec)[0] == 10,
        "horizontal position increases without overshoot": all(
            0 <= focus((0, 0), (10, 0), spec["ease_seconds"]*i/20, spec)[0] <= 10 for i in range(21)
        ),
        "walk has a planted foot": gait(.1)["feet"][0][1] == gait(.2)["feet"][0][1],
        "walk has alternating swing": gait(.2)["feet"][1][1][1] < 158
                                      and gait(.8)["feet"][0][1][1] < 158,
        "jump returns to ground": character(1.3, "jump")["hip"][1] == 71,
    }
    return tests
