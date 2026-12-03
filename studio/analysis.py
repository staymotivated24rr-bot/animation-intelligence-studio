import json
import math
import wave
from collections import Counter
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from . import upstream
from .bootstrap import PIN
from .hardware import MOTION_WINDOW_SECONDS, SCENE_BATCH_SIZE, cpu_threads
from .motion import FrameReader, extract_motion, palette_and_layout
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


def analysis_windows(beats, preserve=False):
    """Split long shots for local analysis while keeping their original edit boundaries."""
    windows = []
    for source, (start,end) in enumerate(beats):
        count = 1 if preserve else max(1, math.ceil((end-start)/MOTION_WINDOW_SECONDS))
        edges = [start + (end-start)*i/count for i in range(count)] + [end]
        windows.extend({"start":a,"end":b,"source_scene":source,"source_range":[start,end]}
                       for a,b in zip(edges,edges[1:]))
    return windows


def missing_keyframes(video, keyframes, batch):
    missing = [(index, item) for index, item in batch
               if not (keyframes / f"keyframe_{index+1:03}.jpg").is_file()]
    if missing:
        with TemporaryDirectory(prefix="studio-keyframes-", dir=keyframes) as staging:
            extracted = upstream.module("keyframes").extract_keyframes(
                video, [(item["start"],item["end"]) for _,item in missing], staging
            )
            for (index,_),file in zip(missing,extracted):
                if file.is_file():
                    file.replace(keyframes / f"keyframe_{index+1:03}.jpg")


def process_windows(key, ref, video, directory, windows, audio, progress):
    from .knowledge import index_scene

    transcript = audio.get("transcript", {}).get("segments", [])
    keyframes = directory / "keyframes"
    keyframes.mkdir(exist_ok=True)
    total_batches = math.ceil(len(windows)/SCENE_BATCH_SIZE)
    for offset in range(0, len(windows), SCENE_BATCH_SIZE):
        end_index = offset + SCENE_BATCH_SIZE
        existing = {row["idx"] for row in rows(
            "SELECT idx FROM scenes WHERE ref=? AND idx>=? AND idx<?", (key,offset,end_index)
        )}
        pending = [(offset+index,item) for index,item in enumerate(windows[offset:end_index])
                   if offset+index not in existing]
        if not pending:
            continue
        batch_number = offset//SCENE_BATCH_SIZE+1
        missing_keyframes(video,keyframes,pending)
        with FrameReader(video) as reader:
            for index, window in pending:
                start,end = window["start"],window["end"]
                sample_dir = directory / "frames" / f"{index:04}"
                motion = extract_motion(video,start,end,sample_dir,reader=reader)
                for sample in motion["frames"]:
                    sample["path"] = relative(sample_dir / sample.pop("name"))
                image = keyframes / f"keyframe_{index+1:03}.jpg"
                frame = cv2.imread(str(image)) if image.is_file() else None
                if frame is None and motion["frames"]:
                    image = path(motion["frames"][0]["path"])
                    frame = cv2.imread(str(image))
                if frame is None:
                    raise ValueError(f"Analysis window {index+1} has no usable keyframe.")
                palette, layout = palette_and_layout(frame)
                overlapping = [{"start":line["start"],"end":line["end"],"text":line["text"]}
                               for line in transcript if line["start"]<end and line["end"]>start]
                observations,vector = index_scene(ref,start,end,palette,layout,motion,overlapping)
                observations["analysis_window"] = window
                write("INSERT INTO scenes VALUES(?,?,?,?,?,?,?,?)", (
                    f"{key}-{index:04}",key,index,start,end,relative(image),dump(observations),dump(vector),
                ))
                progress(.26 + .62*(index+1)/len(windows),
                         f"Batch {batch_number}/{total_batches} · analyzed window {index+1}/{len(windows)}")


def process_reference(key, progress):
    cv2.setNumThreads(cpu_threads())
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
        boundaries = {"beats": beats, "fps": fps or meta["fps"], "commit": PIN["commit"]}
        atomic_json(checkpoint, boundaries)
    beats = boundaries["beats"]
    checkpoint = directory / "analysis-windows.json"
    if checkpoint.is_file():
        windows = json.loads(checkpoint.read_text(encoding="utf-8"))
    else:
        # Older partial jobs already use the original shot indices as resume keys.
        legacy = bool(one("SELECT id FROM scenes WHERE ref=? LIMIT 1",(key,)))
        windows = analysis_windows(beats,preserve=legacy)
        atomic_json(checkpoint,windows)

    analysis_file = directory / "audio-analysis.json"
    if analysis_file.exists():
        audio = json.loads(analysis_file.read_text(encoding="utf-8"))
    else:
        progress(0.22, "Analyzing reference audio")
        audio = process_audio(video, directory, meta["audio"])
        atomic_json(analysis_file, audio)

    progress(0.26, "Sampling motion and composition in batches")
    process_windows(key,ref,video,directory,windows,audio,progress)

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
    from .knowledge import learn_reference

    learn_reference(ref)
    extracted = rows(
        "SELECT start,end,json_extract(observations,'$.palette') AS palette_json,"
        "json_extract(observations,'$.motion.speed_p90') AS speed,"
        "json_extract(observations,'$.composition.luma_contrast') AS contrast,"
        "json_extract(observations,'$.composition.edge_density') AS edge_density,"
        "json_extract(observations,'$.motion.motion_evidence.supported_samples') AS camera_support,"
        "json_array_length(observations,'$.motion.motion_evidence.local_runs') AS residual_runs,"
        "json_array_length(observations,'$.speech_visual_timing') AS speech_events FROM scenes WHERE ref=?",
        (key,),
    )
    palette_counts = Counter()
    for scene in extracted:
        for color in json.loads(scene["palette_json"]):
            palette_counts[color["hex"]] += color["share"] * (scene["end"] - scene["start"])
    profile = {
        "palette": [color for color, _ in palette_counts.most_common(5)],
        "cuts_per_minute": round(max(0, len(beats)-1) / meta["duration"] * 60, 2),
        "median_seconds": round(float(np.median([end-start for start, end in beats])), 2),
        "median_motion_widths_per_second": round(float(np.median(
            [scene["speed"] for scene in extracted]
        )), 4),
        "median_luma_contrast": round(float(np.median(
            [scene["contrast"] for scene in extracted]
        )), 2),
        "evidence": {
            "analyzed_windows": len(extracted),
            "median_edge_density": round(float(np.median([scene["edge_density"] or 0 for scene in extracted])), 4),
            "windows_with_broad_transform": sum((scene["camera_support"] or 0) > 0 for scene in extracted),
            "local_residual_runs": sum(scene["residual_runs"] or 0 for scene in extracted),
            "speech_event_pairs": sum(scene["speech_events"] or 0 for scene in extracted),
        },
        "origin": {"name": ref["name"], "reference": key, "sha256": ref["hash"], "commit": PIN["commit"]},
        "status": "Measured palette and cut rhythm",
    }
    write("INSERT INTO styles VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
          (key, ref["name"].rsplit(".", 1)[0], dump(profile), now()))
    atomic_json(directory / "report.json", {"audio": audio,"scene_count":len(windows),
                                           "source_scene_count":len(beats),"batch_size":SCENE_BATCH_SIZE,
                                           "upstream": PIN["commit"], "mode": "local", "video_profile": profile})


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
