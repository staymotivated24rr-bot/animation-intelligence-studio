"""Narrow adapter for the pinned reverse_engine modules."""

import importlib
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from .bootstrap import ROOT, VENDOR
from .hardware import cpu_threads
from .media import tool

MODULES = {
    "scenes", "keyframes", "stems", "timeline", "transcript", "report", "models",
    "embeddings_store", "clips", "gemini.client", "gemini.visual", "gemini.audio",
    "gemini.text", "gemini.embeddings",
}
NAMESPACE = "_studio_reverse_engine"


def module(name):
    if name not in MODULES:
        raise ValueError("Upstream module is outside the adapter allowlist.")
    if NAMESPACE not in sys.modules:
        spec = importlib.machinery.ModuleSpec(NAMESPACE, loader=None, is_package=True)
        spec.submodule_search_locations = [str(VENDOR / "reverse_engine")]
        sys.modules[NAMESPACE] = importlib.util.module_from_spec(spec)
    return importlib.import_module(f"{NAMESPACE}.{name}")


def scenes(video, duration):
    detected, fps = module("scenes").detect_scenes(video)
    result = [(max(0.0, start), min(end, duration)) for start, end in detected if start < duration]
    return (result or [(0.0, duration)]), fps


def ffmpeg_path():
    ffmpeg = Path(tool("ffmpeg"))
    if ffmpeg.name.lower() not in {"ffmpeg", "ffmpeg.exe"}:
        directory = ROOT / ".studio-tools"
        directory.mkdir(exist_ok=True)
        shim = directory / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        if not shim.exists() or shim.stat().st_size != ffmpeg.stat().st_size:
            temporary = shim.with_suffix(".tmp")
            shutil.copy2(ffmpeg, temporary)
            temporary.replace(shim)
        ffmpeg = shim
    os.environ["PATH"] = str(ffmpeg.parent) + os.pathsep + os.environ.get("PATH", "")


def audio(video, output):
    ffmpeg_path()
    return module("stems").extract_audio(video, output)


def local_stems(wav, output):
    # Demucs defaults to htdemucs. Its pinned weight must already be in Torch's cache.
    home = Path(os.environ.get("TORCH_HOME", Path.home() / ".cache" / "torch"))
    weights = home / "hub" / "checkpoints" / "955717e8-8726e21a.th"
    if importlib.util.find_spec("demucs") is None or not weights.is_file():
        return {}, "Demucs and cached htdemucs weights are required."
    ffmpeg_path()
    previous = os.environ.get("CUDA_VISIBLE_DEVICES")
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    try:
        return module("stems").separate_stems(wav, output), "Complete · local CPU"
    finally:
        if previous is None:
            os.environ.pop("CUDA_VISIBLE_DEVICES",None)
        else:
            os.environ["CUDA_VISIBLE_DEVICES"] = previous


def local_transcript(wav):
    configured = os.environ.get("STUDIO_WHISPER_MODEL")
    if not configured:
        return None, "Set STUDIO_WHISPER_MODEL to an existing CTranslate2 model directory."
    model = Path(configured).expanduser().resolve()
    if importlib.util.find_spec("faster_whisper") is None or not (model / "model.bin").is_file():
        return None, "The local faster-whisper package or configured model files are unavailable."
    os.environ["HF_HUB_OFFLINE"] = "1"
    adapter = module("transcript")
    factory = adapter.WhisperModel
    whisper = factory(str(model), device="cpu", compute_type="int8",
                      cpu_threads=cpu_threads(), num_workers=1, local_files_only=True)
    # The pinned upstream function constructs its own model. Reuse one local,
    # bounded instance for this sequential analysis worker.
    adapter.WhisperModel = lambda *_args, **_kwargs: whisper
    try:
        transcript = transcribe_windows(adapter,wav,model)
    finally:
        adapter.WhisperModel = factory
    return transcript, "Complete · local CPU INT8"


def transcribe_windows(adapter, wav, model, seconds=120):
    with wave.open(str(wav),"rb") as source:
        rate, count = source.getframerate(), source.getnframes()
        if count <= seconds*rate:
            return adapter.transcribe(wav,model_size=str(model))
        segments = []
        first = None
        with TemporaryDirectory(prefix="speech-",dir=wav.parent) as directory:
            chunk = Path(directory)/"window.wav"
            for start in range(0,count,seconds*rate):
                stop = min(count,start+seconds*rate)
                before = max(0,start-2*rate)
                after = min(count,stop+2*rate)
                source.setpos(before)
                with wave.open(str(chunk),"wb") as output:
                    output.setparams(source.getparams())
                    output.writeframes(source.readframes(after-before))
                result = adapter.transcribe(chunk,model_size=str(model))
                first = first or result
                offset = before/rate
                for segment in result.segments:
                    center = (segment.start+segment.end)/2 + offset
                    if not start/rate <= center < stop/rate:
                        continue
                    updates = {"start":segment.start+offset,"end":segment.end+offset,"words":[
                        word.model_copy(update={"start":word.start+offset,"end":word.end+offset})
                        for word in segment.words
                    ]}
                    segments.append(segment.model_copy(update=updates))
        return first.model_copy(update={"segments":segments})
