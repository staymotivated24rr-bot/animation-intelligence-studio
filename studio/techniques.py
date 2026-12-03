"""Bounded, executable mappings from reference observations to cinematic controls."""

from dataclasses import dataclass
from statistics import median


@dataclass(frozen=True)
class Technique:
    label: str
    control: str
    baseline: float
    low: float
    high: float
    channel: str


FAMILIES = {
    "character_movement": Technique("Stride rhythm", "stride", 1, .75, 1.35, "motion"),
    "character_expression": Technique("Expression hold", "expression", .35, .15, .85, "motion"),
    "object_motion": Technique("Object travel", "travel", .42, .2, .85, "motion"),
    "object_easing": Technique("Object ease-in and settle", "object_ease", 0, 0, .85, "motion"),
    "camera_movement": Technique("Camera travel", "camera", .30, .15, .85, "motion"),
    "scene_transition": Technique("Transition softness", "transition", .34, .18, .82, "story"),
    "environment": Technique("Layer separation", "depth", .30, .12, .85, "visual"),
    "particles": Technique("Particle density", "particles", .24, .12, .80, "visual"),
    "shape_transformation": Technique("Shape stretch", "stretch", .18, .08, .55, "motion"),
    "scientific_visualisation": Technique("Scientific process cadence", "process", .42, .22, .82, "story"),
    "mathematical_visualisation": Technique("Geometric emphasis", "geometry", .35, .15, .80, "visual"),
    "algorithm_animation": Technique("Algorithm reveal cadence", "reveal", .45, .22, .78, "story"),
    "composition": Technique("Subject placement", "framing", .47, .29, .67, "visual"),
}
DEFAULTS = {item.control: item.baseline for item in FAMILIES.values()}
CONFIDENCE = (
    "Heuristic support from sample coverage, track agreement or an indexed semantic label. "
    "This is not a calibrated probability or recovery of a source rig."
)


def specification(family, value):
    item = FAMILIES[family]
    value = min(item.high, max(item.low, float(value)))
    return {"schema": 2, "kind": family, "control": item.control, "value": round(value, 3),
            "range": [item.low, item.high], "renderer": "native", "description": item.label}


def observations(scene):
    obs = scene["observations"]
    motion = obs["motion"]
    layout = obs["composition"]
    temporal = motion.get("temporal", {})
    samples = motion["samples"]
    tags = set(obs["tags"])
    speed = motion["speed_p90"]
    peaks = motion["luma_peaks"]
    start, end = scene["start"], scene["end"]
    duration = max(.05, end - start)
    frames = motion["frames"]
    midpoint = (start + end) / 2
    strongest = sorted(samples, key=lambda point: point["speed"], reverse=True)[:3]
    evidence_frames = {scene["image"]}
    for time in [start, midpoint, *(point["time"] for point in strongest)]:
        if frames:
            closest = min(frames, key=lambda item: abs(item["time"] - time))
            if closest.get("path"):
                evidence_frames.add(closest["path"])
    result = []

    def add(family, value, confidence, measured, inference):
        result.append({
            "family": family, "spec": specification(family, value), "confidence": round(confidence, 2),
            "confidence_meaning": CONFIDENCE, "range": [start, end], "scene": scene["id"],
            "frames": sorted(evidence_frames), "measured": measured, "inferred": inference,
            "events": sorted(set(peaks[:8] + [point["time"] for point in strongest])),
        })

    grid = layout.get("edge_grid", [])
    if grid and sum(grid) > .02:
        center = sum(value * (index % 3 + .5)/3 for index, value in enumerate(grid))/sum(grid)
        add("composition", center, .82, {"edge_centroid_x": round(center, 3)},
            "Edge-weighted placement informs an original layout, not object identity.")
    activity = [point["active_fraction"] for point in samples]
    global_motion = [point for point in samples if point["affine"] and
                     point["affine"]["inliers"] >= .7 and point.get("global_support", 0) >= .28 and
                     (abs(point["affine"]["dx"]) + abs(point["affine"]["dy"]) > 1.5 or
                      abs(point["affine"]["scale"]-1) > .012)]
    legacy_zoom = [point for point in samples if point["affine"] and point["active_fraction"] > .25
                   and abs(point["affine"]["scale"]-1) > .015 and point["affine"]["inliers"] >= .7]
    if len(global_motion) >= 3 or len(legacy_zoom) >= 3:
        support = max(len(global_motion), len(legacy_zoom)) / len(samples)
        add("camera_movement", .25 + min(.6, speed * 2.5), .55 + .30*support,
            {"broad_affine_samples": len(global_motion), "legacy_scale_samples": len(legacy_zoom),
             "motion_support": round(support, 3)}, "Broad affine motion is compatible with a pan or zoom.")
    if speed > .024 and ("directional focus" in tags or motion["tracks"]) and len(samples) >= 4:
        residual = [point.get("residual_px") for point in samples if point.get("residual_px") is not None]
        accelerations = [(b["speed"]-a["speed"])/max(.01, b["time"]-a["time"])
                         for a, b in zip(samples, samples[1:])]
        add("object_motion", .28 + speed*1.8, .67,
            {"flow_p90_widths_per_second": speed, "direction": motion["direction"],
             "median_affine_residual_px": round(median(residual), 3) if residual else None,
             "sample_acceleration_range": [round(min(accelerations), 3), round(max(accelerations), 3)]},
            "Residual and directional flow can reflect moving shapes, occlusion or imperfect camera fit.")
    for run in motion.get("motion_evidence", {}).get("local_runs", []):
        points = run["samples"]
        speeds = [point["speed"] for point in points]
        if len(points) < 5 or run["range"][1] - run["range"][0] < .45:
            continue
        middle = max(speeds[1:-1])
        shoulder = max(speeds[0], speeds[-1])
        if middle <= .025 or shoulder >= middle * .78:
            continue
        add("object_easing", 1 - shoulder / middle, .64,
            {"range": run["range"], "samples": run["sample_count"], "mid_speed": middle,
             "boundary_speed": shoulder},
            "A coherent local residual speeds up and settles. This supports an authored easing curve.")
        break
    cycle = temporal.get("apparent_cycle")
    if cycle:
        add("character_movement", 1.45-cycle["seconds"]*.36, .45 + .30*cycle["correlation"],
            {"rhythm_seconds": cycle["seconds"], "autocorrelation": cycle["correlation"]},
            "A recurring screen rhythm sets an authored stride cadence. Character joints were not identified.")
    if len(peaks) >= 2 or "staged reveal" in tags:
        add("scene_transition", .25+min(.55, duration*.055), .62, {"change_peaks": peaks[:8]},
            "Luma events inform transition timing; the original transition type is ambiguous.")
    if global_motion and motion["tracks"]:
        local = sum((point.get("residual_px") or 0) > 1.5 for point in global_motion)
        if local:
            add("environment", .25+min(.58, local/len(global_motion)), .57,
                {"residual_motion_samples": local}, "Differential movement suggests authored depth cues.")
    shapes = layout.get("shapes", {})
    edge_rise = temporal.get("edge_build_estimate", 0)
    if shapes.get("closed_contours", 0) >= 3 and edge_rise > .018:
        add("mathematical_visualisation", .30+edge_rise*4, .58,
            {"closed_contours": shapes["closed_contours"], "edge_gain": edge_rise},
            "A growing structured edge pattern can guide geometric emphasis.")
    if edge_rise > .022:
        add("scientific_visualisation", .32+edge_rise*5, .63, {"edge_gain": edge_rise},
            "Increasing structure suggests a progressive visual explanation; topic is unverified.")
    if len(legacy_zoom) >= 3 and speed > .06:
        scale_span = max(abs(point["affine"]["scale"]-1) for point in legacy_zoom)
        add("shape_transformation", .12+scale_span*2, .55, {"scale_span": round(scale_span, 4)},
            "Apparent scaling informs a bounded authored shape transformation.")
    scattered = [point for point in samples if point.get("local_regions", 0) >= 5 and
                 .01 < point["active_fraction"] < .33 and point["affine"] is None]
    if len(scattered) >= 4:
        add("particles", .20+min(.55, len(scattered)/len(samples)), .52,
            {"scattered_flow_samples": len(scattered)}, "Sparse motion clusters can inspire authored particles.")
    caption = obs.get("ai_labels", {})
    words = " ".join([*(item["text"] for item in obs.get("transcript", [])), *caption.get("terms", [])]).lower()
    if any(word in words for word in ("backtrack", "algorithm", "search tree", "recursion", "sorting")):
        add("algorithm_animation", .40+min(.35, edge_rise*3), .64,
            {"indexed_semantic_cue": True, "edge_gain": edge_rise}, "An indexed semantic cue suggests staged traversal.")
    if any(word in words for word in ("blink", "smiles", "frown", "facial expression", "surprised")):
        add("character_expression", .55, .53, {"indexed_semantic_cue": True},
            "An indexed semantic cue suggests an authored expression hold. Face tracking was not verified.")
    return result


def active_ids(active, family):
    value = active.get(family, [])
    return [value] if isinstance(value, str) else value
