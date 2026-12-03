from types import SimpleNamespace

import cv2
import numpy as np

from studio import store
from studio.analysis import process_reference
from studio.knowledge import cluster, search
from studio.media import run_media
from studio.references import ingest
from studio.storyboard import GenerateInput, storyboard


def make_reference(directory):
    raw = directory / "source.avi"
    mp4 = directory / "source.mp4"
    writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"MJPG"), 24, (320, 180))
    assert writer.isOpened()
    for frame_number in range(144):
        if frame_number < 96:
            frame = np.full((180, 320, 3), (31, 38, 42), dtype=np.uint8)
            x = 18 + frame_number * 2
            cv2.rectangle(frame, (x, 46), (x + 75, 128), (190, 237, 113), thickness=-1)
            for dx in range(10, 70, 12):
                for dy in range(10, 75, 12):
                    cv2.circle(frame, (x+dx, 46+dy), 2, (27, 36, 39), -1)
        else:
            frame = np.full((180, 320, 3), (24, 75, 181), dtype=np.uint8)
            cv2.circle(frame, (164, 85), 48, (255, 218, 185), -1)
        writer.write(frame)
    writer.release()
    run_media("ffmpeg", ["-v", "error", "-y", "-i", raw, "-f", "lavfi", "-i",
                         "sine=frequency=440:sample_rate=44100", "-shortest", "-c:v",
                         "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", mp4])
    return mp4


def test_real_reference_analysis_and_resumption(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path / "db")
    store.init()
    media = make_reference(tmp_path)
    with media.open("rb") as file:
        ref = ingest(SimpleNamespace(filename=media.name, file=file), "Test fixture", "Owned",
                     {"subject": "backtracking", "style": "", "purpose": ""})
    progress = []
    process_reference(ref["id"], lambda amount, step: progress.append((amount, step)))
    scenes = store.rows("SELECT * FROM scenes WHERE ref=? ORDER BY idx", (ref["id"],))
    assert len(scenes) == 2 and abs(scenes[0]["end"] - 4) < .15
    motion = scenes[0]["observations"]["motion"]
    assert motion["sample_count"] > 10 and motion["direction"][0] > 0.01
    assert len(motion["tracks"]) >= 3
    assert store.path(f"refs/{ref['id']}/audio.wav").exists()
    assert store.path(f"refs/{ref['id']}/timeline.json").exists()
    assert search("backtracking")[0]["ref"] == ref["id"]
    assert sum(map(len, cluster().values())) == 2
    assert store.one("SELECT * FROM candidates WHERE family='subject_focus'")["evidence"]["scene"] == scenes[0]["id"]
    candidates = store.rows("SELECT id,family FROM candidates ORDER BY id")
    assert {"subject_focus","object_motion"} <= {item["family"] for item in candidates}
    assert scenes[0]["observations"]["techniques"]
    process_reference(ref["id"], lambda *_: None)
    assert len(store.rows("SELECT id FROM scenes")) == 2
    assert store.rows("SELECT id,family FROM candidates ORDER BY id") == candidates
    assert progress[-1][0] >= .9

    options = GenerateInput(topic="Backtracking", script="At the maze junction, try the left branch.")
    assert storyboard(options)["conditioning"]["reference_ids"] == []
    store.write("UPDATE jobs SET status='done' WHERE id=?", (ref["job"],))
    learned = storyboard(options)
    assert learned["conditioning"]["reference_ids"] == [ref["id"]]
    assert learned["theme"] != storyboard(options.model_copy(update={"reference_mode":"none"}))["theme"]
    traces = learned["scenes"][0]["techniques"]
    assert traces and all(item["source"] == "Indexed footage" and ref["id"] in item["reference_ids"] for item in traces)
    for scene in store.rows("SELECT id, observations FROM scenes WHERE ref=?", (ref["id"],)):
        observations = scene["observations"]
        for technique in observations["techniques"]:
            technique.pop("reference", None)
        store.write("UPDATE scenes SET observations=? WHERE id=?", (store.dump(observations), scene["id"]))
    assert storyboard(options) == learned
