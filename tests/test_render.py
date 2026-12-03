from studio import store
from studio.benchmarks import Rating, rate
from studio.concepts import CONCEPTS
from studio.evaluation import semantics
from studio.knowledge import add_candidate, review, rollback
from studio.primitives import FOCUS_BASE, gait
from studio.render import produce, test_candidate as run_candidate
from studio.storyboard import GenerateInput, create, storyboard


def test_concept_scope_and_motion(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    store.init()
    for name, (title, _, duration) in CONCEPTS.items():
        plan = storyboard(GenerateInput(topic=title, duration=duration), benchmark=name)
        assert semantics(plan)["status"] == "Passed"
        assert sum(scene["frames"] for scene in plan["scenes"]) == duration*30
    assert gait(.1)["feet"][0][1] == gait(.2)["feet"][0][1]
    assert gait(.2)["feet"][1][1][1] < 158


def test_candidate_preview_render_feedback_and_rollback(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    store.init()
    key = add_candidate("diagnostic-focus", {**FOCUS_BASE, "ease_seconds": .9}, {"fixture": True})
    run_candidate(key, lambda *_: None)
    assert store.one("SELECT * FROM candidates WHERE id=?", (key,))["result"]["passed"]
    version = review(key, "approve")
    gen = create(GenerateInput(topic="Backtracking", duration=8, quality=480, narration=False, renderer="native"))
    assert gen["storyboard"]["learned_candidate"] == key
    for kind in ("preview", "render"):
        produce(gen["id"], kind, lambda *_: None)
    saved = store.one("SELECT * FROM generation WHERE id=?", (gen["id"],))
    assert saved["evaluation"]["semantic"]["status"] == "Passed"
    assert store.path(f"renders/{saved['id']}/render/source.zip").exists()
    response = rate(gen["id"], Rating(clarity=8, visual=8, smoothness=6, movement=6, transitions=7,
                                     narration=6, consistency=8, seconds=3, note="Motion is abrupt."))
    assert response["candidate"]
    run_candidate(response["candidate"], lambda *_: None)
    assert review(response["candidate"], "approve") > version
    rollback(1)
    assert not store.one("SELECT * FROM versions ORDER BY id DESC LIMIT 1")["active"]
