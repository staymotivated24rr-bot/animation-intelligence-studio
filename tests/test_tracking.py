import numpy as np

from studio.cinematic import relation
from studio.drawing import DEFAULT_THEME
from studio.techniques import DEFAULTS, observations
from studio.tracking import motion_evidence, separate_motion


def test_broad_translation_is_separated_from_a_coherent_foreground():
    background = [[x, y] for x in (20, 100, 180) for y in (15, 65, 115)]
    foreground = [[46, 50], [53, 48], [57, 52]]
    before = np.array(background + foreground, dtype=np.float32)
    predicted = before + [6, -3]
    after = predicted.copy()
    after[-3:] += [8, 0]
    inliers = np.array([1] * len(background) + [0] * len(foreground))
    result = separate_motion(before, after, predicted, inliers, 200, 140, .2)
    assert result["background_points"] == 9
    assert result["local"]["points"] == 3
    assert result["local"]["velocity"] == [.2, 0]
    assert separate_motion(before, predicted, predicted, np.ones(len(before)), 200, 140, .2)["local"] is None
    narrow = before * [.2, .2]
    assert separate_motion(narrow, after, predicted, inliers, 200, 140, .2) is None


def test_local_runs_break_on_unsupported_intervals():
    local = {"center": [.3, .6], "velocity": [.2, 0], "speed": .2, "points": 4}
    times_and_motion = [(n / 10, local if n != 7 else None) for n in range(11)]
    result = motion_evidence([{"time": time, "motion_layers": {"local": point} if point else None}
                              for time, point in times_and_motion])
    assert result["supported_samples"] == 10
    assert [run["range"] for run in result["local_runs"]] == [[0, .6], [.8, 1]]


def test_supported_residual_cadence_compiles_to_a_different_travel_curve():
    speed = [.03, .06, .13, .07, .04]
    run = {"range": [.2, .8], "sample_count": 5, "samples": [{"speed": value} for value in speed]}
    motion = {"motion_evidence": {"local_runs": [run]}, "samples": [], "tracks": [], "frames": [],
              "luma_peaks": [], "speed_p90": .01}
    scene = {"id": "calibration", "image": "sample.jpg", "start": 0, "end": 1,
             "observations": {"motion": motion, "composition": {}, "tags": []},
             "diagram": {"semantic": {"labels": ["Supply", "Tank"]}}}
    evidence = next(item for item in observations(scene) if item["family"] == "object_easing")
    assert evidence["spec"]["value"] > .6
    baseline, adjusted = [], []
    relation(baseline, "flow", 200, 180, 280, .21, scene, DEFAULTS, DEFAULT_THEME)
    relation(adjusted, "flow", 200, 180, 280, .21, scene,
             {**DEFAULTS, "object_ease": evidence["spec"]["value"]}, DEFAULT_THEME)
    assert baseline != adjusted
