import json
import wave
from collections import Counter

import cv2
import numpy as np

from . import upstream
from .bootstrap import PIN
from .motion import extract_motion, palette_and_layout
from .store import atomic_json, dump, now, one, path, relative, rows, write


def audio_events(file):
    events = []
    with wave.open(str(file), "rb") as source:
        rate = source.getframerate()
        channels = source.getnchannels()
        previous = None
        for index in range((source.getnframes() + rate - 1) // rate):
            waveform = np.frombuffer(source.readframes(rate), dtype="<i2")
            mono = waveform.reshape(-1, channels).mean(axis=1) / 32768
            rms = float(np.sqrt(np.mean(mono ** 2)))
            spectrum = np.abs(np.fft.rfft(mono[:4096] * np.hanning(len(mono[:4096])), n=4096))
            centroid = float(np.dot(np.fft.rfftfreq(4096, 1/rate), spectrum) / max(1e-9, spectrum.sum()))
            if rms < 0.003:
                label = "quiet"
            elif previous is not None and rms > max(0.04, previous * 3):
                label = "level onset"
            else:
                label = "audible"
            stop = round(index + len(mono) / rate, 3)
            if events and label == events[-1]["label"]:
                events[-1]["end"] = stop
            else:
                events.append({"start": index, "end": stop, "label": label,
                               "onset_rms": round(rms, 4), "onset_centroid_hz": round(centroid, 1)})
            previous = rms
    return events


def attempt(function, label, fallback):
    try:
        return function()
    except Exception as error:
        return fallback, f"{label} incomplete: {type(error).__name__}: {str(error)[-250:]}"


def process_reference(key, progress):
    ref = one("SELECT * FROM refs WHERE id=?", (key,))
    video = path(ref["file"])
    directory = video.parent
    meta = ref["meta"]
    checkpoint = directory / "boundaries.json"
    progress(0.04, "Detecting scene boundaries")
    if checkpoint.exists():
        boundaries = json.loads(checkpoint.read_text(encoding="utf-8"))
    else:
        beats, fps = upstream.scenes(video, meta["duration"])
        if len(beats) > 1800:
            raise ValueError("Analysis is capped at 1,800 scenes per reference. Split the video to continue.")
        boundaries = {"beats": beats, "fps": fps or meta["fps"], "commit": PIN["commit"]}
        atomic_json(checkpoint, boundaries)
    beats = boundaries["beats"]
    progress(0.16, "Extracting scene keyframes")
    keyframes = directory / "keyframes"
    expected = [keyframes / f"keyframe_{i+1:03}.jpg" for i in range(len(beats))]
    if not all(file.is_file() for file in expected):
        upstream.module("keyframes").extract_keyframes(video, beats, keyframes)

    analysis_file = directory / "audio-analysis.json"
    if analysis_file.exists():
        audio = json.loads(analysis_file.read_text(encoding="utf-8"))
    else:
        progress(0.22, "Analyzing reference audio")
        audio = process_audio(video, directory, meta["audio"])
        atomic_json(analysis_file, audio)

    progress(0.26, "Sampling motion and composition")
    from .knowledge import index_scene, learn_reference

    for index, ((start, end), image) in enumerate(zip(beats, expected)):
        scene_id = f"{key}-{index:04}"
        existing = one("SELECT id FROM scenes WHERE id=?", (scene_id,))
        if not existing:
            sample_dir = directory / "frames" / f"{index:04}"
            motion = extract_motion(video, start, end, sample_dir)
            for frame in motion["frames"]:
                frame["path"] = relative(sample_dir / frame.pop("name"))
            frame = cv2.imread(str(image))
            if frame is None and motion["frames"]:
                image = path(motion["frames"][0]["path"])
                frame = cv2.imread(str(image))
            if frame is None:
                raise ValueError(f"Scene {index + 1} has no usable keyframe.")
            palette, layout = palette_and_layout(frame)
            overlapping = [
                {"start": segment["start"], "end": segment["end"], "text": segment["text"]}
                for segment in audio.get("transcript", {}).get("segments", [])
                if segment["start"] < end and segment["end"] > start
            ]
            observations, vector = index_scene(ref, start, end, palette, layout, motion, overlapping)
            write("INSERT INTO scenes VALUES(?,?,?,?,?,?,?,?)", (
                scene_id, key, index, start, end, relative(image), dump(observations), dump(vector),
            ))
        progress(0.26 + 0.62 * (index+1) / len(beats), f"Processed scene {index+1} of {len(beats)}")

    progress(0.90, "Exporting timeline")
    audio_tracks = {name: path(item) for name, item in audio["stems"].items()}
    if not audio_tracks and audio.get("wav"):
        audio_tracks["mix"] = path(audio["wav"])
    try:
        timeline = upstream.module("timeline")
        edit = timeline.build_timeline(video, beats, audio_tracks, boundaries["fps"], meta["duration"])
        for track in edit.tracks:
            for clip in track:
                # Media URLs are relative to the timeline for portability.
                clip.media_reference.target_url = path_from(directory, clip.media_reference.target_url)
        timeline.otio.adapters.write_to_file(edit, str(directory / "timeline.otio"))
        timeline.export_fcp_xml(edit, directory / "timeline.xml")
    except (ImportError, RuntimeError, ValueError, KeyError) as error:
        audio["fcp_xml"] = f"Incomplete: {str(error)[-300:]}"
    else:
        audio["fcp_xml"] = "Complete"
    atomic_json(directory / "timeline.json", {
        "format": "Animation Intelligence Studio reference timeline 1",
        "video": video.name, "scenes": beats, "fps": boundaries["fps"],
        "audio_tracks": {name: file.relative_to(directory).as_posix() for name, file in audio_tracks.items()},
    })
    progress(0.95, "Updating technique candidates")
    extracted = rows("SELECT * FROM scenes WHERE ref=? ORDER BY idx", (key,))
    learn_reference(ref, extracted)
    palette_counts = Counter()
    for scene in extracted:
        for color in scene["observations"]["palette"]:
            palette_counts[color["hex"]] += color["share"] * (scene["end"] - scene["start"])
    profile = {
        "palette": [color for color, _ in palette_counts.most_common(5)],
        "cuts_per_minute": round(max(0, len(beats)-1) / meta["duration"] * 60, 2),
        "median_seconds": round(float(np.median([end-start for start, end in beats])), 2),
        "median_motion_widths_per_second": round(float(np.median(
            [scene["observations"]["motion"]["speed_p90"] for scene in extracted]
        )), 4),
        "median_luma_contrast": round(float(np.median(
            [scene["observations"]["composition"]["luma_contrast"] for scene in extracted]
        )), 2),
        "origin": {"name": ref["name"], "reference": key, "sha256": ref["hash"], "commit": PIN["commit"]},
        "status": "Measured palette and cut rhythm",
    }
    write("INSERT OR IGNORE INTO styles VALUES(?,?,?,?)",
          (key, ref["name"].rsplit(".", 1)[0], dump(profile), now()))
    atomic_json(directory / "report.json", {"audio": audio, "scene_count": len(beats),
                                           "upstream": PIN["commit"], "mode": "local"})


def path_from(directory, target):
    from pathlib import Path

    return Path(target).relative_to(directory).as_posix()


def process_audio(video, directory, has_audio):
    result = {"stems": {}, "stems_status": "No audio stream", "transcript_status": "No audio stream",
              "audio_classification": "No audio stream", "events": []}
    if not has_audio:
        return result
    wav = upstream.audio(video, directory)
    result["wav"] = relative(wav)
    stems, stems_status = attempt(lambda: upstream.local_stems(wav, directory), "Stem separation", {})
    transcript, transcript_status = attempt(
        lambda: upstream.local_transcript(stems.get("vocals", wav)), "Transcription", None
    )
    result.update({
        "stems": {name: relative(file) for name, file in stems.items()}, "stems_status": stems_status,
        "transcript_status": transcript_status, "events": audio_events(wav),
        "audio_classification": "Measured quiet, audible and onset spans. Speech and music labels unavailable locally.",
    })
    if transcript:
        result["transcript"] = transcript.model_dump(mode="json")
        upstream.module("report").export_srt(transcript, directory / "subtitles.srt")
    return result
