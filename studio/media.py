import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
from fractions import Fraction
from functools import lru_cache

from .bootstrap import ROOT

VIDEO_TYPES = {".mp4": {"mp4", "mov"}, ".mov": {"mov"}, ".webm": {"webm"}}
UPLOAD_LIMIT = 2 * 1024**3


@lru_cache
def tool(name):
    override = os.environ.get(f"STUDIO_{name.upper()}")
    if override:
        return override
    available = shutil.which(name)
    if available:
        return available
    if name == "ffmpeg":
        from imageio_ffmpeg import get_ffmpeg_exe

        return get_ffmpeg_exe()
    operating_system = "win32" if os.name == "nt" else "linux"
    architecture = {"AMD64": "x64", "x86_64": "x64"}.get(platform.machine(), platform.machine())
    candidate = ROOT / "node_modules" / "@ffprobe-installer" / f"{operating_system}-{architecture}"
    candidate /= "ffprobe.exe" if os.name == "nt" else "ffprobe"
    if candidate.is_file():
        return str(candidate)
    raise RuntimeError("FFprobe is required. Install it or set STUDIO_FFPROBE.")


def run_media(name, args, timeout=60):
    result = subprocess.run(
        [tool(name), *map(str, args)], capture_output=True, timeout=timeout,
        encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise ValueError(f"{name} could not process the media. {result.stderr.strip()[-500:]}")
    return result.stdout


def probe(file, check_type=False):
    demuxer = []
    if check_type:
        demuxer = ["-f", "matroska" if file.suffix.lower() == ".webm" else "mov"]
    output = run_media(
        "ffprobe",
        ["-v", "error", "-protocol_whitelist", "file", *demuxer, "-show_format",
         "-show_streams", "-of", "json", file],
    )
    info = json.loads(output)
    streams = info.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    fmt = info.get("format", {})
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    if not video:
        raise ValueError("The file does not contain a video stream.")
    containers = set(fmt.get("format_name", "").split(","))
    if check_type:
        with file.open("rb") as source:
            header = source.read(64)
        is_webm = header.startswith(bytes.fromhex("1a45dfa3")) and b"webm" in header
        is_iso = header[4:8] in {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"}
        if not (containers & VIDEO_TYPES.get(file.suffix.lower(), set())) or not (
            is_webm if file.suffix.lower() == ".webm" else is_iso
        ):
            raise ValueError("The file container does not match a supported extension.")
    duration = float(video.get("duration") or fmt.get("duration") or 0)
    try:
        fps = float(Fraction(video.get("avg_frame_rate", "0/1")))
    except (ValueError, ZeroDivisionError):
        fps = 0
    if not fps:
        fps = float(Fraction(video.get("r_frame_rate", "0/1")))
    width, height = video.get("width", 0), video.get("height", 0)
    if not math.isfinite(duration) or not 0 < duration <= 7200 or not 0 < fps <= 240:
        raise ValueError("Video must have a valid duration up to two hours and frame rate up to 240 fps.")
    if not (0 < width <= 7680 and 0 < height <= 7680 and width * height <= 35_389_440):
        raise ValueError("Unsupported video dimensions.")
    return {
        "duration": duration, "fps": round(fps, 5), "width": width, "height": height,
        "codec": video.get("codec_name"), "audio": audio is not None,
        "audio_start": float(audio["start_time"]) if audio and audio.get("start_time") not in (None, "N/A") else None,
        "audio_duration": float(audio["duration"]) if audio and audio.get("duration") not in (None, "N/A") else None,
        "frames": int(video["nb_frames"]) if video.get("nb_frames", "").isdigit() else None,
        "container": fmt.get("format_name", ""), "bytes": file.stat().st_size,
    }


def copy_upload(source, destination, limit=UPLOAD_LIMIT, allow_empty=False):
    digest = hashlib.sha256()
    size = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as output:
        while chunk := source.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise ValueError("File exceeds the upload size limit.")
            digest.update(chunk)
            output.write(chunk)
    if not size and not allow_empty:
        raise ValueError("The file is empty.")
    return digest.hexdigest()
