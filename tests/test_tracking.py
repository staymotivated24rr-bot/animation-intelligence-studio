import numpy as np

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
