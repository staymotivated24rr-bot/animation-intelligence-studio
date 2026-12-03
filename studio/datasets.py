import hashlib
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from zipfile import ZIP_STORED, ZipFile

from .media import run_media
from .store import dump, path, rows


@dataclass(frozen=True)
class LoRASettings:
    base_model: str
    rank: int
    validation_split: str = "validation"


@dataclass(frozen=True)
class TrainingArtifacts:
    checkpoint: Path
    log: Path
    metrics: dict[str, float]


class VideoTrainingAdapter(Protocol):
    """External trainers can consume a prepared dataset and write checkpoints and metrics."""

    def prepare(self, manifest_path: Path, output_path: Path) -> Path: ...

    def train(self, dataset_path: Path, output_path: Path, settings: LoRASettings) -> TrainingArtifacts: ...

    def evaluate(self, checkpoint_path: Path, validation_path: Path) -> dict[str, float]: ...


def gpu_status():
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=3, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    devices = []
    for line in result.stdout.splitlines():
        values = [item.strip() for item in line.split(",")]
        if len(values) == 3:
            devices.append({"name": values[0], "memory_mib": values[1], "driver": values[2]})
    return devices


def export_dataset(key, payload, progress):
    ids = payload["scenes"]
    if not 1 <= len(ids) <= 30:
        raise ValueError("Select up to 30 analyzed scenes.")
    selected = rows(
        "SELECT scenes.*,refs.hash,refs.file,refs.source,refs.rights FROM scenes "
        "JOIN refs ON scenes.ref=refs.id WHERE scenes.id IN (" + ",".join("?" for _ in ids) + ") "
        "ORDER BY refs.hash,scenes.idx", ids,
    )
    if len(selected) != len(set(ids)):
        raise ValueError("One of the requested scenes no longer exists.")
    references = sorted({scene["hash"] for scene in selected}, key=lambda value: hashlib.sha256(value.encode()).hexdigest())
    validation = set(references[:max(1, round(len(references)*.2))]) if len(references) >= 2 else set()
    folder = path(f"datasets/{key}")
    folder.mkdir(parents=True, exist_ok=True)
    package = folder / "dataset.working.zip"
    manifest = []
    try:
        with ZipFile(package, "w", ZIP_STORED) as archive:
            for index, scene in enumerate(selected):
                progress((index+.15)/len(selected), f"Exporting captioned clip {index+1} of {len(selected)}")
                segment = min(8, scene["end"]-scene["start"])
                target = folder / f"clip-{index:03d}.mp4"
                try:
                    run_media("ffmpeg", ["-v", "error", "-y", "-ss", scene["start"], "-i", path(scene["file"]),
                                         "-t", segment, "-vf", "scale=-2:480", "-an", "-c:v", "libx264",
                                         "-threads", 2, "-pix_fmt", "yuv420p", target])
                    split = "validation" if scene["hash"] in validation else "train"
                    file = f"{split}/{target.name}"
                    archive.write(target, file)
                    tags = scene["observations"]["tags"]
                    caption = " ".join(item["text"] for item in scene["observations"]["transcript"])
                    if not caption:
                        caption = "Estimated visual patterns: " + ", ".join(tags) if tags else "Uncaptioned reference segment"
                    manifest.append({
                        "file": file, "split": split, "caption": caption, "scene": scene["id"],
                        "sha256": scene["hash"], "source": scene["source"], "rights": scene["rights"],
                        "range": [scene["start"], scene["start"]+segment],
                        "caption_basis": "Speech transcript" if scene["observations"]["transcript"] else "Local estimates",
                    })
                finally:
                    target.unlink(missing_ok=True)
            archive.writestr("manifest.json", dump({"clips": manifest, "split": "Grouped by original reference"}))
        package.replace(folder / "dataset.zip")
    finally:
        package.unlink(missing_ok=True)
