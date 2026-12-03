from copy import deepcopy

import pytest

from studio import store
from studio.benchmarks import CINEMATIC
from studio.evaluation import semantics
from studio.planning import LocalPlanner, build_stage
from studio.storyboard import Diagram, GenerateInput, SceneInput, create, storyboard
from studio.render import produce


def test_held_out_script_compiles_to_checked_membrane_animation(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    store.init()
    topic, script = CINEMATIC["cinema-filtration"]
    plan = storyboard(GenerateInput(topic=topic, script=script))
    assert "".join(scene["narration"] for scene in plan["scenes"]) == script
    assert [scene["diagram"]["semantic"]["filter_phase"] for scene in plan["scenes"]] == [
        "setup", "pass", "block", "separate"]
    assert semantics(plan)["status"] == "Passed mechanism checks"
    wrong = deepcopy(plan)
    wrong["scenes"][2]["diagram"]["semantic"]["small_crossed"] = False
    assert semantics(wrong)["status"] == "Review needed"
    with pytest.raises(ValueError, match="conflicting"):
        LocalPlanner().illustrate(script + " Larger particles pass freely.", topic, None)
    with pytest.raises(ValueError, match="beat 2"):
        LocalPlanner().illustrate("Water flows down the pipe. Algebraic structures are idempotent.", "Lesson", None)


def test_backtracking_recap_keeps_the_successful_state():
    steps = LocalPlanner().illustrate("The maze explorer finds the goal. Remember the pattern: undo a failed choice.",
                                     "Backtracking", "backtracking")
    assert steps[-1]["intent"] == "recap"
    assert steps[-1]["diagram"]["semantic"]["route"] == ["goal"]


def test_portrait_review_corrects_title_and_exports_reproducible_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    store.init()
    title = "W" * 62
    run = create(GenerateInput(topic="Test shot", duration=8, fps=24, quality=480, aspect="9:16",
                               narration=False, draft=True, renderer="native", scenes=[
        SceneInput(title=title, diagram=Diagram(kind="object", mode="translate", semantic={"labels": ["A", "B"]}),
                   graph=build_stage("flow", "establish", 0))]))
    produce(run["id"], "render", lambda *_: None)
    finished = store.one("SELECT * FROM generation WHERE id=?", (run["id"],))
    scene = finished["storyboard"]["scenes"][0]
    record = finished["evaluation"]["scene_reviews"][0]
    assert finished["video"] and finished["evaluation"]["frames_decoded"] == 192
    assert scene["title"] == title
    assert record["baseline"]["title"]["overflow"] > 0
    assert record["selected"] == "corrected", record
    assert record["attempts"][0]["measurement"]["title"]["overflow"] == 0
