import math

import cv2
import numpy as np

WIDTH = 320


def read_frame(capture, seconds):
    capture.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
    ok, frame = capture.read()
    if not ok:
        return None
    width = min(frame.shape[1], WIDTH)
    height = max(2, round(frame.shape[0] * width / frame.shape[1]))
    return cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)


def palette_and_layout(frame):
    pixels = frame.reshape(-1, 3)
    buckets = pixels // 32
    _, inverse, counts = np.unique(buckets, axis=0, return_inverse=True, return_counts=True)
    palette = []
    for index in np.argsort(counts)[-5:][::-1]:
        actual = pixels[inverse == index].mean(axis=0).astype(int)[::-1]
        palette.append({"hex": "#" + "".join(f"{value:02x}" for value in actual),
                        "share": round(float(counts[index] / len(pixels)), 3)})
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 45, 130)
    h, w = gray.shape
    composition = [round(float(np.mean(edges[y:y + h // 3, x:x + w // 3] > 0)), 4)
                   for y in (0, h // 3, h * 2 // 3) for x in (0, w // 3, w * 2 // 3)]
    softened = cv2.GaussianBlur(gray, (0, 0), 6)
    gradient = float(np.median(np.abs(cv2.Sobel(softened, cv2.CV_32F, 0, 1)))) / 8
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    shapes = {"closed_contours": 0, "quadrilateral_candidates": 0, "round_candidates": 0}
    for contour in contours:
        area = cv2.contourArea(contour)
        perimeter = cv2.arcLength(contour, True)
        if area < 40 or perimeter < 25:
            continue
        shapes["closed_contours"] += 1
        polygon = cv2.approxPolyDP(contour, 0.035 * perimeter, True)
        if len(polygon) == 4:
            shapes["quadrilateral_candidates"] += 1
        elif 4 * math.pi * area / perimeter ** 2 > 0.72:
            shapes["round_candidates"] += 1
    return palette, {
        "edge_density": round(float(np.mean(edges > 0)), 4), "edge_grid": composition,
        "luma_gradient": round(gradient, 3), "shapes": shapes,
        "luma_contrast": round(float(np.std(gray)), 2), "analysis_dimensions": [w, h],
    }


def temporal_pattern(samples, frames, affines):
    if len(samples) < 3:
        return {"length": len(samples)}
    times = np.array([sample["time"] for sample in samples])
    speeds = np.array([sample["speed"] for sample in samples])
    activity = [sample["active_fraction"] for sample in samples]
    moving = speeds > max(.015, float(np.max(speeds))*.27)
    continuous_motion = []
    start = None
    for index, enabled in enumerate(moving):
        if enabled and start is None:
            start = index
        if start is not None and (not enabled or index == len(moving)-1):
            stop = index if enabled else index-1
            if stop-start >= 2:
                continuous_motion.append([float(times[start]), float(times[stop])])
            start = None
    period = None
    if times[-1] - times[0] >= 2 and len(times) >= 12:
        regular = np.linspace(times[0], times[-1], min(240, int((times[-1]-times[0])*12)))
        signal = np.interp(regular, times, speeds)
        signal -= signal.mean()
        step = regular[1] - regular[0]
        if np.linalg.norm(signal) > .035:
            corr = np.correlate(signal, signal, mode="full")[len(signal)-1:]
            corr /= corr[0]
            start_lag = max(2, round(.45/step))
            stop_lag = min(len(corr)//3, round(4/step))
            if start_lag < stop_lag:
                peaks = [lag for lag in range(start_lag, stop_lag)
                         if corr[lag] > .52 and corr[lag] >= corr[lag-1] and corr[lag] >= corr[lag+1]]
                if peaks:
                    best = max(peaks, key=lambda lag: corr[lag])
                    period = {"seconds": round(float(best*step), 2), "correlation": round(float(corr[best]), 3)}
    return {
        "length": len(samples), "motion_windows": continuous_motion[:18],
        "activity_p90": round(float(np.percentile(activity, 90)), 4),
        "edge_density_range": [min(frame["edge_density"] for frame in frames),
                               max(frame["edge_density"] for frame in frames)],
        "edge_build_estimate": round(frames[-1]["edge_density"] - frames[0]["edge_density"], 4),
        "screen_translation_px": [
            round(float(np.median([a[k] for a in affines])), 3) if affines else None for k in ("dx", "dy")
        ],
        "median_scale_per_sample": round(float(np.median([a["scale"] for a in affines])), 5) if affines else None,
        "median_rotation_deg": round(float(np.median([a["rotation"] for a in affines])), 3) if affines else None,
        "apparent_cycle": period,
    }


def extract_motion(video, start, end, folder):
    cv2.setNumThreads(2)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError("OpenCV could not decode a reference.")
    samples, tracks, frames = [], [], []
    previous, points, tracked = None, None, []
    timestamp = start
    max_samples = 240
    minimum_step = max(0.10, (end - start) / (max_samples - 2))
    folder.mkdir(parents=True, exist_ok=True)
    try:
        while timestamp < end and len(samples) < max_samples:
            frame = read_frame(cap, timestamp)
            if frame is None:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            height, width = gray.shape
            time = round(timestamp, 4)
            interval = min(0.5, max(minimum_step, 0.22))
            if previous is None or len(frames) < 12 and time - frames[-1]["time"] >= (end-start)/10:
                file = folder / f"frame-{len(frames):02}.jpg"
                if cv2.imwrite(str(file), frame):
                    edges = cv2.Canny(gray, 45, 130)
                    edge_density = round(float(np.mean(edges > 0)), 4)
                    frames.append({"time": time, "name": file.name, "edge_density": edge_density})
            if previous is not None:
                dt = timestamp - last
                flow = cv2.calcOpticalFlowFarneback(previous, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                magnitudes = np.linalg.norm(flow, axis=2)
                moving = magnitudes > 0.65
                activity = float(np.mean(moving))
                vector = np.median(flow[moving], axis=0) if activity else np.zeros(2)
                transform = None
                residual = None
                if points is not None and len(points) >= 4:
                    new, status, _ = cv2.calcOpticalFlowPyrLK(previous, gray, points, None)
                    back, back_status, _ = cv2.calcOpticalFlowPyrLK(gray, previous, new, None)
                    reliable = ((status.ravel() > 0) & (back_status.ravel() > 0)
                                & (np.linalg.norm(back.reshape(-1, 2) - points.reshape(-1, 2), axis=1) < 1.5))
                    before, after = points.reshape(-1, 2)[reliable], new.reshape(-1, 2)[reliable]
                    selected = [track for track, good in zip(tracked, reliable) if good]
                    for track, (x, y) in zip(selected, after):
                        track.append([time, round(float(x / width), 4), round(float(y / height), 4)])
                    if len(before) >= 5:
                        matrix, inliers = cv2.estimateAffinePartial2D(before, after)
                        if matrix is not None and inliers is not None:
                            a, b, _ = matrix[0]
                            transform = {
                                "dx": round(float((matrix @ [width / 2, height / 2, 1])[0] - width / 2), 3),
                                "dy": round(float((matrix @ [width / 2, height / 2, 1])[1] - height / 2), 3),
                                "scale": round(float(math.hypot(a, b)), 5),
                                "rotation": round(float(math.degrees(math.atan2(-b, a))), 3),
                                "inliers": round(float(inliers.mean()), 3),
                            }
                            predicted = cv2.transform(before[None], matrix)[0]
                            residual = round(float(np.median(np.linalg.norm(predicted-after, axis=1))), 3)
                    points = after.reshape(-1, 1, 2)
                    tracked = selected
                samples.append({
                    "time": time, "interval": round(dt, 4), "active_fraction": round(activity, 4),
                    "flow_x": round(float(vector[0] / dt / width), 4),
                    "flow_y": round(float(vector[1] / dt / height), 4),
                    "speed": round(float(np.percentile(magnitudes, 90) / dt / width), 4),
                    "affine": transform, "residual_px": residual,
                    "luma_change": round(float(np.mean(cv2.absdiff(previous, gray))) / 255, 4),
                })
                interval = minimum_step if activity > 0.055 else max(minimum_step, 0.65)
            if points is None or len(points) < 8:
                points = cv2.goodFeaturesToTrack(gray, 24, 0.01, 7)
                tracked = []
                if points is not None:
                    for x, y in points.reshape(-1, 2):
                        track = [[time, round(float(x / width), 4), round(float(y / height), 4)]]
                        tracks.append(track)
                        tracked.append(track)
            previous, last = gray, timestamp
            timestamp += interval
    finally:
        cap.release()
    if previous is None:
        raise ValueError("The scene has no decodable frames.")
    speeds = [point["speed"] for point in samples]
    direction = [round(float(np.median([s[key] for s in samples])), 4) if samples else 0.0
                 for key in ("flow_x", "flow_y")]
    affine = [s["affine"] for s in samples if s["affine"] and s["affine"]["inliers"] >= 0.65]
    cut_peaks = [s["time"] for s in samples if s["luma_change"] > 0.13]
    return {
        "samples": samples, "frames": frames, "tracks": sorted(
            (track for track in tracks if len(track) >= 3), key=len, reverse=True
        )[:20],
        "sample_count": len(samples) + 1, "direction": direction,
        "speed_p90": round(float(np.percentile(speeds, 90)), 4) if speeds else 0.0,
        "reliable_affine_samples": len(affine), "luma_peaks": cut_peaks,
        "temporal": temporal_pattern(samples, frames, affine) if frames else {},
        "estimators": ["Farneback optical flow", "Forward-backward Lucas–Kanade", "RANSAC partial affine"],
    }
