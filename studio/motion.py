import math

import cv2
import numpy as np

from .tracking import motion_evidence, separate_motion

from .hardware import cpu_threads

WIDTH = 320


def open_cpu_capture(video):
    params = [cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_NONE]
    if hasattr(cv2, "CAP_PROP_N_THREADS"):
        params += [cv2.CAP_PROP_N_THREADS, cpu_threads()]
    capture = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG, params)
    if capture.isOpened():
        return capture
    capture.release()
    return cv2.VideoCapture(str(video))


class FrameReader:
    def __init__(self, video):
        self.capture = open_cpu_capture(video)
        if not self.capture.isOpened():
            self.capture.release()
            raise ValueError("OpenCV could not decode a reference.")
        self.fps = self.capture.get(cv2.CAP_PROP_FPS)
        self.last_time = None
        self.sequential = self.capture.get(cv2.CAP_PROP_BACKEND) == cv2.CAP_FFMPEG and self.fps > 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.capture.release()

    def at(self, seconds):
        capture = self.capture
        target = int(seconds*self.fps+.5) if self.fps > 0 else 0
        skip = target - int(capture.get(cv2.CAP_PROP_POS_FRAMES))
        if (self.sequential and self.last_time is not None
                and 0 <= seconds-self.last_time <= 1.1 and 0 <= skip <= self.fps*1.2):
            if all(capture.grab() for _ in range(skip)):
                ok, frame = capture.read()
                stamp = capture.get(cv2.CAP_PROP_POS_MSEC)/1000
                if ok and abs(stamp-target/self.fps) < .45/self.fps:
                    self.last_time = seconds
                    return frame
            # A discontinuity or variable frame rate needs the decoder's timestamp seek.
            self.sequential = False
        capture.set(cv2.CAP_PROP_POS_MSEC, seconds*1000)
        ok, frame = capture.read()
        self.last_time = seconds
        return frame if ok else None


def read_frame(reader, seconds):
    frame = reader.at(seconds)
    if frame is None:
        return None
    width = min(frame.shape[1], WIDTH)
    height = max(2, round(frame.shape[0] * width / frame.shape[1]))
    return cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)


def palette_and_layout(frame):
    counts = np.zeros(512, dtype=np.int64)
    totals = np.zeros((3, 512), dtype=np.float64)
    # The quantizer has only 8³ bins. Counting stripes avoids sorting one row per pixel.
    for start in range(0, frame.shape[0], 96):
        pixels = frame[start:start+96].reshape(-1, 3)
        colors = pixels.astype(np.uint16) >> 5
        bins = (colors[:, 0] << 6) | (colors[:, 1] << 3) | colors[:, 2]
        counts += np.bincount(bins, minlength=512)
        for channel in range(3):
            totals[channel] += np.bincount(bins, weights=pixels[:, channel], minlength=512)
    palette = []
    populated = np.flatnonzero(counts)
    for index in populated[np.argsort(counts[populated])[-5:][::-1]]:
        actual = (totals[:, index] / counts[index]).astype(int)[::-1]
        palette.append({"hex": "#" + "".join(f"{value:02x}" for value in actual),
                        "share": round(float(counts[index] / (frame.shape[0]*frame.shape[1])), 3)})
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


def extract_motion(video, start, end, folder, reader=None):
    if reader is None:
        with FrameReader(video) as opened:
            return extract_motion(video, start, end, folder, opened)
    cv2.setNumThreads(cpu_threads())
    samples, tracks, frames = [], [], []
    previous, points, tracked = None, None, []
    timestamp = start
    max_samples = 240
    minimum_step = max(0.10, (end - start) / (max_samples - 2))
    folder.mkdir(parents=True, exist_ok=True)
    while timestamp < end and len(samples) < max_samples:
        frame = read_frame(reader, timestamp)
        if frame is None:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape
        time = round(timestamp, 4)
        interval = min(0.5, max(minimum_step, 0.22))
        if not frames or len(frames) < 12 and time - frames[-1]["time"] >= (end-start)/10:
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
            regions = cv2.resize(moving.astype(np.float32), (6, 4), interpolation=cv2.INTER_AREA)
            support = float(np.mean(regions > .18))
            vector = np.median(flow[moving], axis=0) if activity else np.zeros(2)
            transform = None
            residual = None
            layers = None
            luma_change = round(float(np.mean(cv2.absdiff(previous, gray))) / 255, 4)
            if points is not None and len(points) >= 4:
                new, status, _ = cv2.calcOpticalFlowPyrLK(previous, gray, points, None)
                reliable = np.zeros(len(points), dtype=bool)
                if new is not None and status is not None:
                    back, back_status, _ = cv2.calcOpticalFlowPyrLK(gray, previous, new, None)
                    if back is not None and back_status is not None:
                        reliable = ((status.ravel() > 0) & (back_status.ravel() > 0)
                                    & (np.linalg.norm(back.reshape(-1, 2) - points.reshape(-1, 2), axis=1) < 1.5))
                if new is None:
                    new = points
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
                        if luma_change <= .13:
                            layers = separate_motion(before, after, predicted, inliers, width, height, dt)
                points = after.reshape(-1, 1, 2)
                tracked = selected
            samples.append({
                "time": time, "interval": round(dt, 4), "active_fraction": round(activity, 4),
                "flow_x": round(float(vector[0] / dt / width), 4),
                "flow_y": round(float(vector[1] / dt / height), 4),
                "speed": round(float(np.percentile(magnitudes, 90) / dt / width), 4),
                "affine": transform, "residual_px": residual,
                "global_support": round(support, 3), "local_regions": int(np.sum(regions > .08)),
                "luma_change": luma_change, "motion_layers": layers,
            })
            interval = (minimum_step if activity > .055 or residual and residual > 1.5
                        else max(minimum_step, .25 if activity > .018 else .65))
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
        "motion_evidence": motion_evidence(samples),
        "estimators": ["Farneback optical flow", "Forward-backward Lucas–Kanade", "RANSAC partial affine"],
    }
