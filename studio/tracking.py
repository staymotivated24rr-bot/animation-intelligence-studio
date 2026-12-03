"""Separate broadly supported screen transforms from coherent local flow."""

import cv2
import numpy as np


def seed_points(gray):
    """Limit strong textures in one part of the image from taking all track slots."""
    height, width = gray.shape
    points = []
    for row in range(3):
        y0, y1 = row*height//3, (row+1)*height//3
        for column in range(4):
            x0, x1 = column*width//4, (column+1)*width//4
            region = gray[y0:y1, x0:x1]
            if min(region.shape) < 7:
                continue
            corners = cv2.goodFeaturesToTrack(region, 3, .012, 7)
            if corners is not None:
                points.append(corners + np.array([x0, y0], dtype=np.float32))
    return np.concatenate(points) if points else None


def separate_motion(before, after, predicted, inliers, width, height, interval):
    support = inliers.ravel().astype(bool)
    background = before[support] / [width, height]
    tiles = {(int(x * 3), int(y * 3)) for x, y in background}
    if len(background) < 6 or support.mean() < .60 or len(tiles) < 4:
        return None
    if np.ptp(background, axis=0).min() < .35:
        return None
    residual = after - predicted
    lengths = np.linalg.norm(residual, axis=1)
    tolerance = max(1.75, float(np.median(lengths[support])) * 3)
    local = np.flatnonzero(lengths > tolerance)
    result = {"background_points": int(support.sum()), "background_tiles": len(tiles), "local": None}
    if len(local) < 3:
        return result
    origins = before[local] / [width, height]
    directions = residual[local] / lengths[local, None]
    same_motion = directions @ directions.T >= .82
    nearby = np.linalg.norm(origins[:, None] - origins, axis=2) <= .28
    groups = same_motion & nearby
    group = local[groups[groups.sum(axis=1).argmax()]]
    if len(group) >= 3:
        shift = np.median(residual[group], axis=0) / width / interval
        point = np.median(before[group], axis=0) / [width, height]
        result["local"] = {"center": [round(float(item), 4) for item in point],
                           "velocity": [round(float(item), 5) for item in shift],
                           "speed": round(float(np.linalg.norm(shift)), 5), "points": len(group)}
    return result


def motion_evidence(samples):
    runs = []
    previous = None
    supported = 0
    for sample in samples:
        split = sample.get("motion_layers")
        if split:
            supported += 1
        current = split["local"] if split else None
        if current is None:
            previous = None
            continue
        if (previous is None or np.linalg.norm(np.subtract(current["center"], previous["center"])) > .20
                or np.dot(current["velocity"], previous["velocity"]) <= 0):
            runs.append([])
        runs[-1].append({"time": sample["time"], **current})
        previous = current
    kept = sorted((run for run in runs if len(run) >= 3), key=len, reverse=True)[:4]
    return {"schema": 1, "supported_samples": supported, "engine": "Sparse LK and spatial RANSAC support",
            "scope": "Dominant screen transform and local residual clusters. Object identity is unverified.",
            "local_runs": [{"range": [run[0]["time"], run[-1]["time"]], "sample_count": len(run),
                            "speed_p90": round(float(np.percentile([p["speed"] for p in run], 90)), 5),
                            "speed_median": round(float(np.median([p["speed"] for p in run])), 5),
                            "samples": [run[i] for i in np.linspace(0, len(run) - 1, min(16, len(run)), dtype=int)]}
                           for run in kept]}
