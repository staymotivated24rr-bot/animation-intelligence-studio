import cv2
import numpy as np

from .drawing import CANVASES, drawing
from .mechanisms import (BARRIER_HALF_WIDTH, LARGE_RADIUS, PORE_RADIUS, SMALL_RADIUS, filter_narrative,
                         filter_positions)
from .media import probe
from .motion import open_cpu_capture
from .native import font
from .primitives import FOCUS_BASE, run_checks


def semantics(storyboard):
    drawings = [scene["diagram"] for scene in storyboard["scenes"]]
    concept = storyboard["concept"]
    if storyboard.get("schema")==2:
        phases = [diagram.get("semantic", {}).get("filter_phase") for diagram in drawings]
        if any(phases):
            return filter_semantics(storyboard, phases)
        routes=[diagram.get("semantic",{}).get("route") for diagram in drawings]
        if routes and all(routes):
            edges={frozenset(edge) for edge in [("junction","left"),("left","dead"),("junction","right"),("right","goal")]}
            checks={"routes follow consecutive tree edges":all(
                a==b or frozenset((a,b)) in edges for route in routes for a,b in zip(route,route[1:]))}
            checks["adjacent scenes share traversal state"]=all(a[-1]==b[0] for a,b in zip(routes,routes[1:]))
            if any(scene.get("intent") == "recap" for scene in storyboard["scenes"]):
                checks["recaps preserve traversal state"] = all(
                    len(set(route)) == 1 for route, scene in zip(routes, storyboard["scenes"]) if scene.get("intent") == "recap")
            return {"status":"Passed route checks" if all(checks.values()) else "Review needed","checks":checks,
                    "scope":"Illustrated route only; narration accuracy requires review."}
        return {"status":"Human review needed","checks":{}}
    if storyboard["source"] != "Checked local concept trace":
        return {"status": "Human review needed", "checks": {}}
    final = drawings[-1]
    checks = {}
    if concept == "backtracking":
        checks["starts at root"] = drawings[0]["path"] == ["A"]
        checks["dead end unwinds one level at a time"] = (
            drawings[2]["path"] == ["A", "B", "D"] and drawings[3]["path"] == ["A", "B"]
            and drawings[4]["path"] == ["A"]
        )
        checks["successful path connects to goal"] = final["path"] == ["A", "C", "G"]
    elif concept == "merge-sort":
        checks["merges sorted halves"] = final["arrays"][:2] == [[2, 7], [1, 5]]
        checks["output is sorted and keeps all input values"] = final["arrays"][-1] == [1, 2, 5, 7]
    elif concept == "morphology":
        erosion, source, dilation = [np.array(matrix) for matrix in final["grids"]]
        cross = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], dtype=np.uint8)
        checks["erosion matches binary cross"] = bool(np.array_equal(
            erosion, cv2.erode(source.astype(np.uint8), cross, borderType=cv2.BORDER_CONSTANT, borderValue=0)
        ))
        checks["dilation matches binary cross"] = bool(np.array_equal(
            dilation, cv2.dilate(source.astype(np.uint8), cross, borderType=cv2.BORDER_CONSTANT, borderValue=0)
        ))
    elif concept == "automata":
        checks["reachable subset transitions"] = final["rows"] == [
            ["{q0}", "{q0}", "{q0, q1} *"], ["{q0, q1} *", "{q0}", "{q0, q1} *"]
        ]
    elif concept == "sdlc":
        checks["covers all phases through maintenance"] = final["stages"] == [
            "Plan", "Design", "Build", "Test", "Release", "Maintain"
        ] and [item["selected"] for item in drawings] == list(range(6))
    elif concept == "binary-search":
        checks["ends with target at midpoint"] = final["arrays"][0][final["bounds"][1]] == 11
        checks["search bounds monotonically shrink"] = all(
            previous["bounds"][0] <= item["bounds"][0] <= item["bounds"][2] <= previous["bounds"][2]
            for previous, item in zip(drawings, drawings[1:])
        )
    return {"status": "Passed" if checks and all(checks.values()) else "Review needed", "checks": checks}


def filter_semantics(storyboard, phases):
    states = [scene["diagram"].get("semantic", {}) for scene in storyboard["scenes"]]
    try:
        expected = filter_narrative([scene["narration"] for scene in storyboard["scenes"]])
    except ValueError:
        expected = None
    checks = {
        "shot order follows narrated actions": bool(expected) and phases == [beat.phase for beat in expected],
        "particles retain previous outcomes": bool(expected) and all(
            state.get("small_crossed", False) == beat.small_crossed and
            state.get("large_stopped", False) == beat.large_stopped for state, beat in zip(states, expected)),
        "diagram and stage both use the filter": all(
            any(actor["asset"] == "size_filter" for actor in scene.get("graph", {}).get("actors", []))
            for scene in storyboard["scenes"]),
        "pore admits only the smaller particle": SMALL_RADIUS < PORE_RADIUS < LARGE_RADIUS,
        "larger particle remains upstream": all(
            filter_positions(phase, t)[1] + LARGE_RADIUS <= -BARRIER_HALF_WIDTH + 1e-8
            for phase in phases for t in (0, .25, .5, .75, 1)),
        "smaller particle exits in pass scenes": all(
            filter_positions(phase, 1)[0] - SMALL_RADIUS > BARRIER_HALF_WIDTH
            for phase in phases if phase in {"pass", "separate"}),
    }
    return {"status": "Passed mechanism checks" if all(checks.values()) else "Review needed", "checks": checks,
            "scope": "Size exclusion and narrated event order. Material-specific claims remain for review."}


def inspect_video(file, plan, expected_seconds, expect_audio=False):
    meta = probe(file)
    cap = open_cpu_capture(file)
    sampled, blank, differences, within_scene_jumps = 0, 0, [], []
    cuts = {round(scene["start"]*plan["fps"]) for scene in plan["scenes"]}
    aspect = (meta["width"], meta["height"])
    previous = None
    still_since, still_anchor, holds = 0, None, []
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            sampled += 1
            small = cv2.resize(frame, (96, 54), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            blank += int(float(np.std(gray)) < 2.0)
            body = gray[9:]
            index = sampled - 1
            new_scene = index in cuts
            if new_scene or still_anchor is None or np.count_nonzero(cv2.absdiff(body, still_anchor) > 8) >= 8:
                if index-still_since >= plan["fps"]:
                    holds.append([round(still_since/plan["fps"], 3), round(index/plan["fps"], 3)])
                still_since, still_anchor = index, body
            if previous is not None:
                difference = float(np.mean(cv2.absdiff(gray, previous)))
                differences.append(difference)
                if difference > 12.0 and sampled-1 not in cuts:
                    within_scene_jumps.append(round((sampled-1)/plan["fps"], 3))
            previous = gray
    finally:
        cap.release()
    if sampled-still_since >= plan["fps"]:
        holds.append([round(still_since/plan["fps"], 3), round(sampled/plan["fps"], 3)])
    expected_frames = round(expected_seconds * plan["fps"])
    canvas_w, canvas_h = CANVASES[plan["aspect"]]
    text = [item for scene in plan["scenes"] for item in drawing(plan, scene, 0) if item[0] == "text"]
    onscreen = all(0 < x < canvas_w and 0 < y-size/2 < y+size/2 < canvas_h for _, x, y, _, size, _, _ in text)
    sx, sy = aspect[0]/canvas_w, aspect[1]/canvas_h
    clipped = []
    for _, x, y, content, size, _, align in text:
        anchor = {"left": "lm", "center": "mm", "right": "rm"}[align]
        left, top, right, bottom = font(max(4, round(size*sx))).getbbox(content, anchor=anchor)
        if x*sx+left < 0 or x*sx+right > aspect[0] or y*sy+top < 0 or y*sy+bottom > aspect[1]:
            clipped.append(content)
    checks = {
        "duration within two frames": abs(meta["duration"]-expected_seconds) <= 2/plan["fps"],
        "all expected frames decode": sampled == expected_frames,
        "planned fps stream": abs(meta["fps"]-plan["fps"]) <= .05,
        "no near-uniform frames": sampled > 0 and blank == 0,
        "text anchors inside canvas": onscreen,
    }
    if expect_audio:
        checks["audio starts with video"] = meta["audio_start"] is not None and abs(meta["audio_start"]) <= 1/plan["fps"]
        checks["audio spans the rendered video"] = (meta["audio_duration"] is not None and
            abs(meta["audio_duration"]-expected_seconds) <= max(.05, 2/plan["fps"]))
    from .cinematic import graph_checks

    return {
        "checks": checks, "frames_decoded": sampled, "blank_frames": blank, "fps": meta["fps"],
        "duration": meta["duration"], "width": meta["width"], "height": meta["height"],
        "native_text_bounds_warnings": list(dict.fromkeys(clipped)),
        "within_scene_luma_jump_times": within_scene_jumps[:50],
        "low_motion_spans_seconds": holds[:50],
        "audio_stream_seconds": meta["audio_duration"],
        "primitive_checks": run_checks(plan.get("focus", FOCUS_BASE)),
        "continuity_mean_luma_change": round(float(np.mean(differences)), 4) if differences else None,
        "continuity_p95_luma_change": round(float(np.percentile(differences, 95)), 4) if differences else None,
        "fraction_within_motion_threshold": round(float(np.mean(np.asarray(differences)<.08)),4) if differences else None,
        "scene_graph": [graph_checks(scene,plan) for scene in plan["scenes"] if scene.get("graph")],
        "review": "Typography bounds use native font metrics. Review perceptual motion and visual quality in playback.",
    }
