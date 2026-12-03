"""Benchmark a fixed reference slice and a native render without writing to the Studio library."""

import argparse
import ctypes
import hashlib
import json
import os
import sys
import time
from pathlib import Path


def peak_mib():
    if os.name != "nt":
        import resource

        divisor = 1024**2 if sys.platform == "darwin" else 1024
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor, 2)
    from ctypes import wintypes

    class Memory(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("page_faults", wintypes.DWORD)] + [
            (field, ctypes.c_size_t) for field in (
                "peak_working_set", "working_set", "peak_paged", "paged",
                "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile",
            )
        ]

    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    getter = ctypes.WinDLL("psapi").GetProcessMemoryInfo
    getter.argtypes = [wintypes.HANDLE, ctypes.POINTER(Memory), wintypes.DWORD]
    memory = Memory()
    memory.size = ctypes.sizeof(memory)
    if not getter(kernel.GetCurrentProcess(), ctypes.byref(memory), memory.size):
        raise ctypes.WinError()
    return round(memory.peak_working_set / 1024**2, 2)


def run_analysis(args):
    import cv2
    from studio.motion import extract_motion, palette_and_layout

    bars = json.loads(args.boundaries.read_text(encoding="utf-8"))["beats"]
    summary = []
    for index, (start, end) in enumerate(bars[args.offset:args.offset+args.scenes], args.offset):
        directory = args.output / f"scene-{index}"
        observation = extract_motion(args.reference, start, end, directory)
        image = cv2.imread(str(directory / observation["frames"][0]["name"]))
        palette, layout = palette_and_layout(image)
        summary.append({
            "index": index,
            "range": [start, end],
            "sample_count": observation["sample_count"],
            "luma_events": observation["luma_peaks"],
            "flow_p90": observation["speed_p90"],
            "frame_sha256": [hashlib.sha256((directory / frame["name"]).read_bytes()).hexdigest()
                             for frame in observation["frames"]],
            "palette": palette,
            "layout": layout,
        })
    return {"scenes": summary, "footage_seconds": sum(s["range"][1]-s["range"][0] for s in summary)}


def run_render(args):
    from studio.media import probe, tool
    from studio.native import render_native

    plan = json.loads(args.storyboard.read_text(encoding="utf-8"))
    shot = plan["scenes"][args.offset]
    frames = min(shot["frames"], args.frames)
    output = args.output / "render.mp4"
    render_native(plan, shot, frames, args.quality, output, tool("ffmpeg"))
    return {"video": probe(output), "requested_frames": frames}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("analysis", "render"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--boundaries", type=Path)
    parser.add_argument("--storyboard", type=Path)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--scenes", type=int, default=12)
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--quality", type=int, default=720)
    args = parser.parse_args()
    if args.task == "analysis" and not (args.reference and args.boundaries):
        parser.error("analysis requires --reference and --boundaries")
    if args.task == "render" and not args.storyboard:
        parser.error("render requires --storyboard")
    args.output.mkdir(parents=True, exist_ok=True)
    timer = time.perf_counter()
    result = run_analysis(args) if args.task == "analysis" else run_render(args)
    result.update({"task": args.task, "wall_seconds": round(time.perf_counter()-timer, 3),
                   "python_peak_working_set_mib": peak_mib()})
    if args.task == "render":
        result["rendered_fps"] = round(result["video"]["frames"]/result["wall_seconds"], 2)
    (args.output / "metrics.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "scenes"}))


if __name__ == "__main__":
    main()
