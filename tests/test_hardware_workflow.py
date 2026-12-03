import json
from types import SimpleNamespace

import pytest

from studio import providers, store
from studio.analysis import process_reference
from studio.knowledge import encode, search_many
from studio.media import run_media
from studio.references import ingest
from studio.render import prune_clip_cache
from studio.storyboard import GenerateInput, create


def test_long_shot_windows_resume_and_keep_original_cut_range(tmp_path, monkeypatch):
    monkeypatch.setattr(store,"DATA",tmp_path/"library")
    store.init()
    source=tmp_path/"long-shot.mp4"
    run_media("ffmpeg",["-v","error","-y","-f","lavfi","-i","color=c=navy:s=160x120:r=6:d=64",
                        "-c:v","libx264","-threads",2,"-pix_fmt","yuv420p",source])
    with source.open("rb") as file:
        ref=ingest(SimpleNamespace(filename=source.name,file=file),"Synthetic fixture","Owned",{})
    key=ref["id"]

    def interrupt(_, stage):
        if "analyzed window 1/" in stage:
            raise RuntimeError("Simulated process interruption")

    with pytest.raises(RuntimeError,match="Simulated"):
        process_reference(key,interrupt)
    first=store.one("SELECT * FROM scenes WHERE ref=?",(key,))
    frame=store.path(first["image"])
    first_write=frame.stat().st_mtime_ns
    original=store.path(f"refs/{key}/analysis-windows.json").read_bytes()
    process_reference(key,lambda *_: None)
    scenes=store.rows("SELECT * FROM scenes WHERE ref=? ORDER BY idx",(key,))
    assert len(scenes)==3 and scenes[0]["id"]==first["id"]
    assert scenes[0]["observations"]["motion"]==first["observations"]["motion"]
    assert frame.stat().st_mtime_ns==first_write
    assert store.path(f"refs/{key}/analysis-windows.json").read_bytes()==original
    assert all(scene["end"]-scene["start"]<=30 for scene in scenes)
    edit=json.loads(store.path(f"refs/{key}/timeline.json").read_text(encoding="utf-8"))
    assert len(edit["scenes"])==1 and edit["scenes"][0]==[0,64]


def test_cloud_storyboard_job_requires_single_use_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(store,"DATA",tmp_path)
    monkeypatch.setattr(providers,"available",lambda: True)
    store.init()
    calls=[]

    class FakeClient:
        def __init__(self, limit):
            assert limit==2048

        def request(self, parts):
            calls.append(parts)
            return json.dumps({"shots":[{"asset":"flow","labels":["Water","Inlet"]}]})

    monkeypatch.setattr(providers,"CappedClient",FakeClient)
    options=GenerateInput(topic="Liquid transport",script="Water enters the inlet.",
                          planner="gemini",narration=False)
    with pytest.raises(ValueError,match="approve"):
        create(options)
    quote=providers.quote_plan(options)
    assert not calls and store.one("SELECT id FROM jobs") is None
    approved=providers.approve_plan(quote["id"])
    assert not calls and approved["generation"]==quote["id"]
    with pytest.raises(ValueError,match="already used"):
        providers.approve_plan(quote["id"])
    job=store.one("SELECT * FROM jobs WHERE id=?",(approved["id"],))
    providers.gemini_plan(job["target"],job["payload"],lambda *_:None)
    saved=store.one("SELECT * FROM generation WHERE id=?",(approved["generation"],))
    assert len(calls)==1 and len(calls[0])==2
    assert "Water enters the inlet." in calls[0][1]
    assert saved["storyboard"]["scenes"][0]["narration"]==options.script
    assert not saved["preview"]


def test_clip_cache_budget_preserves_current_clip(tmp_path):
    import os

    first=tmp_path/"old.mp4"
    keep=tmp_path/"current.mp4"
    work=tmp_path/"key.working.mp4"
    for item in (first,keep,work):
        item.write_bytes(b"test")
    os.utime(first,(1234,1234))
    prune_clip_cache(tmp_path,keep,budget=4)
    assert not first.exists() and keep.is_file() and work.is_file()


def test_storyboard_search_merges_bounded_batches(tmp_path, monkeypatch):
    monkeypatch.setattr(store,"DATA",tmp_path)
    store.init()
    with store.db() as connection:
        connection.execute("INSERT INTO refs VALUES(?,?,?,?,?,?,?,?,?)",
                           ("r","hash","Fixture","unused","Synthetic","Owned","{}","{}",store.now()))
        for index in range(150):
            word = {0:"backtracking",149:"gravity"}.get(index,"sunlight")
            connection.execute("INSERT INTO scenes VALUES(?,?,?,?,?,?,?,?)",(
                str(index),"r",index,0,1,"unused","{}",store.dump(encode(word)),
            ))
    results = search_many(["backtracking","gravity"],limit=1,references=["r"])
    assert [group[0]["id"] for group in results]==["0","149"]
    assert search_many(["gravity"],references=[])==[[]]
