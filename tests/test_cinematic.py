from io import BytesIO
import re
from types import SimpleNamespace

import pytest
from PIL import ImageChops

from studio import store
from studio.cinematic import action_progress, fingerprint, graph_checks, world_transform
from studio.knowledge import add_candidate, review, rollback, search
from studio.native import render_frame
from studio.narration import prepare
from studio.render import test_candidate as render_candidate
from studio.revisions import SceneRevision, revise
from studio.storyboard import GenerateInput, create, storyboard
from studio.techniques import specification

SCRIPT = ("An explorer begins at the junction of a maze. Try the left branch. "
          "The branch ends at a wall. Backtrack to the last choice. "
          "Try the right branch and find the goal.")


@pytest.fixture
def studio_data(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA", tmp_path)
    store.init()
    return tmp_path


def approve_fixture(key, family, value, ref):
    add_candidate(key,specification(family,value),{"reference":ref,"references":[ref],"confidence":.8},family=family)
    store.write("UPDATE candidates SET status='tested',result=? WHERE id=?",(store.dump({"passed":True}),key))
    return review(key,"approve")


def test_reference_conditioning_changes_motion_and_preserves_versioning(studio_data):
    for key in ("reference-a","reference-b"):
        store.write("INSERT INTO refs VALUES(?,?,?,?,?,?,?,?,?)",
                    (key,key,key,"unused","Fixture","Owned","{}","{}",store.now()))
    v2=approve_fixture("test-a","camera_movement",.8,"reference-a")
    v3=approve_fixture("test-b","camera_movement",.16,"reference-b")
    assert v3>v2
    assert set(store.one("SELECT * FROM versions WHERE id=?",(v3,))["active"]["camera_movement"])=={"test-a","test-b"}
    options=GenerateInput(topic="Backtracking",script=SCRIPT,seed=12,duration=12,
                          narration=False,reference_mode="selected",references=["reference-a"])
    left=storyboard(options)
    right=storyboard(options.model_copy(update={"references":["reference-b"]}))
    assert left["theme"]==right["theme"]
    assert "".join(shot["narration"] for shot in left["scenes"])==SCRIPT
    a,b=left["scenes"][1],right["scenes"][1]
    assert a["controls"]["camera"]>b["controls"]["camera"]
    assert {item["candidate"] for scene in left["scenes"] for item in scene["techniques"]}=={"test-a"}
    difference=ImageChops.difference(render_frame(left,a,1,320,180),render_frame(right,b,1,320,180))
    assert difference.getbbox() is not None
    metrics=graph_checks(a,left)
    assert metrics["camera_moves"] and metrics["planted_foot_delta"]==0 and metrics["leg_length_error"]<1e-5
    restored=rollback(v2)
    assert store.one("SELECT * FROM versions WHERE id=?",(restored,))["active"]["camera_movement"]==["test-a"]
    assert search("junction",references=[])==[]


def test_unknown_topic_and_revision_cache(studio_data):
    lesson=GenerateInput(topic="Rain shadows",script="Moist wind flows toward the ridge. Air rises along the mountain. "
                         "Water condenses into clouds. Dry air descends on the leeward slope.",
                         duration=20,fps=24,narration=False,draft=True)
    run=create(lesson)
    row=store.one("SELECT * FROM generation WHERE id=?",(run["id"],))
    revised=revise(row,2,SceneRevision(title="Windward ascent",regenerate=True))
    assert revised["storyboard"]["revision_of"]==run["id"]
    old,new=run["storyboard"],revised["storyboard"]
    assert sum(scene["frames"] for scene in new["scenes"])==480
    assert all(any(actor["asset"]=="terrain" for actor in scene["graph"]["actors"]) for scene in new["scenes"])
    key=lambda plan,index:fingerprint(plan,plan["scenes"][index],48,480,"native")
    assert key(old,0)==key(new,0)
    assert key(old,1)!=key(new,1)
    assert key(old,3)==key(new,3)
    with pytest.raises(ValueError,match="could not identify"):
        storyboard(GenerateInput(topic="Lemma",script="Idempotence is a useful abstraction."))


def test_timed_audio_extends_instead_of_accelerating(studio_data):
    import wave

    data=BytesIO()
    with wave.open(data,"wb") as output:
        output.setparams((1,2,8000,0,"NONE","not compressed"))
        output.writeframes(b"\0\0"*8000*12)
    run=create(GenerateInput(topic="Backtracking",script=SCRIPT,duration=8,narration_speed=.8,draft=True))
    from studio.narration import store_uploaded

    audio = store_uploaded(run["id"],SimpleNamespace(filename="test.wav",file=BytesIO(data.getvalue())))
    original=store.one("SELECT * FROM generation WHERE id=?",(run["id"],))
    original["options"].update(narration_input=audio,narration_boundaries=[0,2,5,7,10,12])
    plan,track,status=prepare(run["id"],original,lambda *args:False)
    assert abs(plan["duration"]-15)<2/30 and track.is_file()
    assert "user-supplied" in status
    assert abs(plan["scenes"][-1]["speech"][-1]["end"]-plan["duration"])<.00001


def test_walk_starts_on_action_cue_and_preserves_position_between_scenes(studio_data):
    plan = storyboard(GenerateInput(topic="Backtracking", script=SCRIPT, narration=False))
    shots = plan["scenes"]
    for first, second in zip(shots, shots[1:]):
        assert world_transform(first["graph"], 1)["guide"] == world_transform(second["graph"], 0)["guide"]
    walk = shots[1]
    start = walk["start"]
    walk["speech"] = [{"text": "Watch the guide.", "start": start, "end": start + .6},
                      {"text": "Try the left branch.", "start": start + .6, "end": start + 2}]
    cue = re.compile("Try")
    before = action_progress(walk, .4, cue)
    during = action_progress(walk, 1.4, cue)
    after = action_progress(walk, 2.1, cue)
    assert before == 0 and 0 < during < 1 and after == 1
    guide_x = [world_transform(walk["graph"], .5, progress)["guide"][0] for progress in (before, during, after)]
    assert guide_x[0] > guide_x[1] > guide_x[2]


def test_regenerated_backtracking_scene_keeps_camera_endpoints(studio_data):
    run = create(GenerateInput(topic="Backtracking", script=SCRIPT, narration=False, draft=True))
    row = store.one("SELECT * FROM generation WHERE id=?", (run["id"],))
    original = run["storyboard"]["scenes"][1]["graph"]
    changed = revise(row, 2, SceneRevision(regenerate=True))["storyboard"]["scenes"][1]["graph"]
    assert changed["camera"][0] == original["camera"][0]
    assert changed["camera"][-1] == original["camera"][-1]
    assert changed["camera"][1] != original["camera"][1]
    assert world_transform(changed, 1)["guide"] == world_transform(original, 1)["guide"]


@pytest.mark.parametrize(("family", "value"), [("character_movement", .8), ("camera_movement", .7),
                                               ("scene_transition", .65)])
def test_candidate_demonstration_exercises_the_behavior(studio_data, family, value):
    key = add_candidate(family, specification(family, value), {}, family=family)
    render_candidate(key, lambda *_: None)
    result = store.one("SELECT * FROM candidates WHERE id=?", (key,))
    assert result["status"] == "tested", result["result"]
    assert result["result"]["changed_sample_frames"] > 0
