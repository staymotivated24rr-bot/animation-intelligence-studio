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
    if payload.get("training_rights_confirmed") is not True:
        raise ValueError("Confirm training rights for the selected footage before exporting the dataset.")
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
    selected.sort(key=lambda scene: scene["hash"] in validation)
    folder = path(f"datasets/{key}")
    folder.mkdir(parents=True, exist_ok=True)
    package = folder / "dataset.working.zip"
    manifest, duplicates, clip_hashes = [], [], set()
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
                    with target.open("rb") as clip:
                        clip_hash = hashlib.file_digest(clip, "sha256").hexdigest()
                    if clip_hash in clip_hashes:
                        duplicates.append(scene["id"])
                        continue
                    clip_hashes.add(clip_hash)
                    split = "validation" if scene["hash"] in validation else "train"
                    file = f"{split}/{target.name}"
                    archive.write(target, file)
                    obs=scene["observations"]
                    tags=obs["tags"]
                    speech=" ".join(item["text"] for item in obs["transcript"])
                    reviewed=obs.get("ai_labels",{}).get("terms",[])
                    motion=obs["motion"]
                    signals=[item for item in obs.get("techniques",[]) if item["confidence"]>=.60]
                    caption=" ".join(filter(None,[
                        "Sampled visual labels: " + "; ".join(reviewed[:6]) if reviewed else "",
                        "Screen-motion observations: " + ", ".join(tags) if tags else "",
                        ("Optical-flow 90th percentile: " + str(motion["speed_p90"]) + " frame widths per second."),
                        "Intersecting speech: " + speech if speech else "",
                    ]))
                    manifest.append({
                        "file": file, "split": split, "caption": caption, "scene": scene["id"],
                        "sha256": scene["hash"], "clip_sha256": clip_hash,
                        "source": scene["source"], "rights": scene["rights"],
                        "range": [scene["start"], scene["start"]+segment],
                        "caption_basis": {"speech":bool(speech),"approved_ai_keyframe_labels":bool(reviewed),
                                          "local_screen_motion":True},
                        "techniques":[{"family":item["family"],"support":item["confidence"],
                                       "measured":item["measured"]} for item in signals],
                    })
                finally:
                    target.unlink(missing_ok=True)
            archive.writestr("manifest.json", dump({"clips": manifest, "split": "Grouped by original reference",
                                                    "excluded_duplicate_scenes": duplicates,
                                                    "training_rights_confirmed": True}))
        package.replace(folder / "dataset.zip")
    finally:
        package.unlink(missing_ok=True)
