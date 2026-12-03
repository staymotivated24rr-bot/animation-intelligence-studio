import json
import os
import shutil
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from .bootstrap import ROOT
from .cinematic import CATALOG, fingerprint
from .concepts import backtracking
from .drawing import DEFAULT_THEME
from .evaluation import inspect_video, semantics
from .media import probe, run_media, tool
from .native import dimensions, render_frame, render_native
from .primitives import FOCUS_BASE, SPECS, focus, run_checks
from .store import atomic_json, dump, one, path, relative, write


def manim_executable():
    return os.environ.get("STUDIO_MANIM_PYTHON") or str(
        ROOT / ".manim-venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )


def deck(title, scenes, duration, spec=None):
    return {
        "schema": 1, "title": title, "source": "Primitive demonstration", "concept": None, "aspect": "16:9",
        "fps": 30, "theme": DEFAULT_THEME, "duration": duration,
        "focus": {**FOCUS_BASE, **(spec or {})}, "scenes": scenes, "language": "en-US",
    }


def poster(output):
    image = output.with_suffix(".jpg")
    frame = image.with_suffix(".working.jpg")
    try:
        run_media("ffmpeg", ["-v", "error", "-y", "-ss", "0.4", "-i", output,
                             "-frames:v", 1, "-vf", "scale=640:-2", "-update", 1, frame])
        if frame.is_file():
            frame.replace(image)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Poster unavailable for {output.name}: {error}")
    finally:
        frame.unlink(missing_ok=True)


def clip(storyboard, scene, frames, quality, output, renderer, progress=lambda *_: None):
    if renderer == "manim":
        width, height = dimensions(storyboard["aspect"], quality)
        request = output.parent / (output.stem + ".request.json")
        atomic_json(request, {
            "storyboard": {**storyboard, "scenes": [{"ordinal": index+1}
                           for index in range(len(storyboard["scenes"]))]},
            "scene": scene, "frames": frames, "width": width, "height": height, "output": str(output),
        })
        result = subprocess.run([manim_executable(), "-m", "studio.manim_worker", str(request)],
                                cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=1200)
        if result.returncode or not output.is_file():
            raise RuntimeError("Manim could not render. " + result.stderr.strip()[-540:])
    else:
        render_native(storyboard, scene, frames, quality, output, tool("ffmpeg"), progress)
    metadata = probe(output)
    if metadata["frames"] is not None and metadata["frames"] != frames:
        raise RuntimeError(f"{renderer} rendered {metadata['frames']} frames instead of {frames}.")
    return metadata


def demo_scene(name, mode=None):
    params = SPECS[name][2]
    if name in {"subject_focus", "lesson_diagram"}:
        scene = backtracking()[2]
    else:
        kind = {"two_bone_gait": "character", "ballistic_jump": "character", "face_and_gesture": "character",
                "object_transform": "object", "camera_transform": "camera"}[name]
        available = params.get("mode", [])
        choice = mode if mode in available else available[0] if available else "jump"
        scene = {"title": choice.title(), "narration": SPECS[name][3], "diagram": {"kind": kind, "mode": choice}}
    return {**scene, "ordinal": 1, "start": 0, "duration": 2, "frames": 60}


def renderer_check(renderer, progress):
    if renderer not in {"manim", "native"}:
        raise ValueError("Renderer adapter not implemented.")
    progress(.1, f"Rendering {renderer} verification clip")
    scene = demo_scene("subject_focus")
    verify = {**scene, "duration": 1, "frames": 30}
    plan = deck("Renderer check", [verify], 1)
    output = path(f"checks/{renderer}.mp4")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(renderer + ".working.mp4")
    status = {"renderer": renderer, "available": False}
    try:
        clip(plan, verify, 30, 480, temporary, renderer, lambda value: progress(.1+.75*value, "Rendering frames"))
        evaluation = inspect_video(temporary, plan, 1)
        if not all(evaluation["checks"].values()):
            raise RuntimeError("The demonstration failed the frame and stream checks.")
        temporary.replace(output)
        poster(output)
        status.update({"available": True, "demo": relative(output), "evaluation": evaluation})
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        status["error"] = str(error)
        raise RuntimeError(str(error)) from error
    finally:
        temporary.unlink(missing_ok=True)
        atomic_json(path(f"checks/{renderer}.json"), status)


def renderer_status(renderer):
    file = path(f"checks/{renderer}.json")
    if file.exists():
        return json.loads(file.read_text(encoding="utf-8"))
    return {"renderer": renderer, "available": False, "error": "Run a demonstration to verify this adapter."}


def ensure_native(progress):
    if not renderer_status("native")["available"]:
        renderer_check("native", progress)


def primitive_demo(target, payload, progress):
    if target not in SPECS:
        raise ValueError("Primitive not found.")
    ensure_native(lambda *_: None)
    scene = demo_scene(target, payload.get("mode"))
    plan = deck(SPECS[target][0], [scene], 2)
    output = path(f"demos/{target}-{scene['diagram'].get('mode', 'default')}.mp4")
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(".working.mp4")
    clip(plan, scene, 60, 480, temp, "native", lambda v: progress(.08+.88*v, "Drawing animation"))
    temp.replace(output)
    poster(output)


def test_candidate(key, progress):
    candidate = one("SELECT * FROM candidates WHERE id=?", (key,))
    if not candidate or candidate["status"] != "proposed":
        return
    if candidate["spec"].get("schema") == 2:
        test_cinematic_candidate(candidate, progress)
        return
    progress(.12, "Testing candidate motion endpoints and foot contact")
    spec = {**FOCUS_BASE, **candidate["spec"]}
    checks = run_checks(spec)
    limits = SPECS["subject_focus"][2]
    checks["parameters in reviewed ranges"] = all(lo <= spec[param] <= hi for param, (lo, hi) in limits.items())
    if "feedback" in candidate["evidence"]:
        baseline = candidate["evidence"].get("baseline_seconds", FOCUS_BASE["ease_seconds"])
        checks["feedback regression: settle time increased"] = spec["ease_seconds"] > baseline
    result = {"passed": False, "checks": checks}
    if all(checks.values()):
        ensure_native(lambda *_: None)
        scene = demo_scene("subject_focus")
        plan = deck("Focus movement", [scene], 2, spec)
        directory = path(f"demos/{key}")
        directory.mkdir(parents=True, exist_ok=True)
        previous = deck("Focus movement", [scene], 2)
        baseline = directory / "baseline.mp4"
        demo = directory / "candidate.mp4"
        for label, clip_plan, output, start in (
            ("baseline", previous, baseline, .20), ("candidate", plan, demo, .53),
        ):
            pending = output.with_suffix(".working.mp4")
            clip(clip_plan, scene, 60, 480, pending, "native",
                 lambda fraction: progress(start+.28*fraction, f"Rendering {label} demonstration"))
            pending.replace(output)
            poster(output)
        clip_checks = inspect_video(demo, plan, 2)
        baseline_checks = inspect_video(baseline, previous, 2)
        result.update({
            "passed": all(clip_checks["checks"].values()) and all(baseline_checks["checks"].values()),
            "video": relative(demo), "baseline": relative(baseline), "render": clip_checks,
            "baseline_render": baseline_checks, "focus_trace": [
                [time, *focus((0, 0), (1, 1), time, spec)] for time in (0, .15, .3, .45, .6, .75, 1)
            ],
        })
    write("UPDATE candidates SET status=?, result=? WHERE id=? AND status='proposed'",
          ("tested" if result["passed"] else "failed", dump(result), key))


def test_cinematic_candidate(candidate, progress):
    from copy import deepcopy

    from PIL import ImageChops

    from .planning import build_stage
    from .techniques import DEFAULTS, FAMILIES

    family = candidate["family"]
    spec = candidate["spec"]
    item = FAMILIES[family]
    if family == "camera_movement" and candidate["evidence"].get("defect_class") == "camera abruptness":
        return test_camera_feedback(candidate, item, progress)
    asset = {"scientific_visualisation":"terrain", "object_motion":"flow", "object_easing":"flow",
             "shape_transformation":"flow"}.get(family,"tree")
    intent = "choose" if family=="character_movement" else "condense" if asset=="terrain" else "return"
    semantic={"from":0,"to":2} if asset=="terrain" else {"labels":["Inlet","Outlet"]} if asset=="flow" else {
        "route":["dead","left","junction","right"]
    }
    schema=build_stage(asset,intent,1,route=semantic.get("route"))
    if family == "scene_transition":
        schema["transition"] = "dissolve"
    scene={"title":item.label,"chapter":"Capability test","ordinal":2,"start":1.5,"duration":1.5,"frames":45,
           "narration":"","diagram":{"kind":"object","semantic":semantic},"graph":schema,"controls":DEFAULTS.copy()}
    before={**deepcopy(scene),"ordinal":1,"title":"Capability baseline","start":0}
    before["graph"]["transition"]="cut"
    baseline=deck("Reference technique demonstration",[before,scene],3)
    modified=deepcopy(baseline)
    after=modified["scenes"][1]
    after["controls"][item.control]=spec["value"]
    if family=="scene_transition":
        after["graph"]["transition_seconds"]=spec["value"]
    samples=(.08,.18,.3,.54,.81,1.2)
    old=render_frame(baseline,before,1.5,480,270)
    changes=[ImageChops.difference(render_frame(baseline,scene,t,480,270,old),
                                  render_frame(modified,after,t,480,270,old)).getbbox() is not None for t in samples]
    checks={"bounded checked-in control":spec["control"]==item.control and item.low<=spec["value"]<=item.high,
            "changed rendered pixels":any(changes)}
    if candidate["evidence"].get("feedback"):
        evidence=candidate["evidence"]
        checks["feedback adjustment follows requested direction"] = (
            (spec["value"]-evidence["baseline_value"])*evidence["direction"]>.02
        )
    result={"passed":False,"checks":checks}
    if all(checks.values()):
        ensure_native(lambda *_:None)
        directory=path(f"demos/{candidate['id']}")
        directory.mkdir(parents=True,exist_ok=True)
        keys=[]
        for name,plan,shot,start in [("baseline",baseline,scene,.1),("candidate",modified,after,.5)]:
            file=directory/f"{name}.mp4"
            pending=file.with_suffix(".working.mp4")
            clip(plan,shot,45,480,pending,"native",lambda v:progress(start+v*.38,f"Rendering {name} capability"))
            pending.replace(file)
            poster(file)
            evaluation=inspect_video(file,plan,1.5)
            result[f"{name}_render"]=evaluation
            keys.append(all(evaluation["checks"].values()))
        result.update({"passed":all(keys),"baseline":relative(directory/"baseline.mp4"),
                       "video":relative(directory/"candidate.mp4"),"changed_sample_frames":sum(changes)})
    write("UPDATE candidates SET status=?,result=? WHERE id=? AND status='proposed'",
          ("tested" if result["passed"] else "failed",dump(result),candidate["id"]))


def test_camera_feedback(candidate, capability, progress):
    from .critique import camera_peak_speed, scene_review

    evidence, spec = candidate["evidence"], candidate["spec"]
    run = one("SELECT storyboard FROM generation WHERE id=?", (evidence["generation"],))
    plan = run["storyboard"] if run else None
    scene = plan["scenes"][evidence["scene_ordinal"]-1] if plan else None
    result = {"passed": False, "checks": {"original camera scene exists": bool(scene and scene.get("graph"))}}
    if result["checks"]["original camera scene exists"]:
        frames = min(scene["frames"], plan["fps"] * 3)
        revised = {**scene, "controls": {**scene.get("controls", {}), capability.control: spec["value"]}}
        speeds = [camera_peak_speed(plan, shot, frames) for shot in (scene, revised)]
        result["camera_peak_transform_per_second"] = {"baseline": round(speeds[0], 5), "candidate": round(speeds[1], 5)}
        result["checks"].update({"bounded reviewed control": capability.low <= spec["value"] <= capability.high,
                                 "peak camera transform speed reduced": speeds[0] > .002 and speeds[1] < speeds[0] * .95})
        if all(result["checks"].values()):
            ensure_native(lambda *_: None)
            directory = path(f"demos/{candidate['id']}")
            directory.mkdir(parents=True, exist_ok=True)
            for index, (label, shot) in enumerate((("baseline", scene), ("candidate", revised))):
                output = directory / f"{label}.mp4"
                temporary = output.with_suffix(".working.mp4")
                render_cached(plan, shot, frames, 480, temporary, "native",
                              lambda value: progress(.1 + (index+value)*.4, f"Testing {label} camera motion"))
                temporary.replace(output)
                measure = scene_review(output, plan, shot, frames, 480)
                result[f"{label}_render"] = measure
                result["checks"][f"{label} samples decode"] = measure["requested_samples"] == measure["decoded_samples"]
                result["baseline" if index == 0 else "video"] = relative(output)
            result["passed"] = all(result["checks"].values())
    write("UPDATE candidates SET status=?,result=? WHERE id=? AND status='proposed'",
          ("tested" if result["passed"] else "failed", dump(result), candidate["id"]))


def timestamp(seconds):
    milliseconds = round(1000*seconds)
    hours, rem = divmod(milliseconds, 3600000)
    minutes, rem = divmod(rem, 60000)
    secs, rem = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{rem:03d}"


def choose_renderer(options, scene):
    requested = options["renderer"]
    if scene.get("graph"):
        if requested == "manim":
            raise ValueError("Cinematic scene graphs currently require the verified native renderer.")
        return "native"
    manim = renderer_status("manim")["available"]
    if requested == "manim" and not manim:
        raise ValueError("Manim requires a successful verification clip. See Settings for its current status.")
    if requested == "native" or not manim:
        return "native"
    if requested == "mixed" and scene["diagram"]["kind"] in {"character", "object", "card", "camera"}:
        return "native"
    return "manim"


def synthesize(text, language, output):
    if os.name == "nt":
        request = output.with_suffix(".json")
        atomic_json(request, {"text": text, "language": language, "output": str(output)})
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(ROOT/"studio/speak.ps1"),
             "-Request", str(request)], capture_output=True, text=True, timeout=45,
            encoding="utf-8", errors="replace",
        )
        return result.returncode == 0 and output.is_file()
    binary = shutil.which("espeak-ng") or shutil.which("espeak")
    if binary:
        result = subprocess.run([binary, "-v", language.lower(), "-w", str(output), "--stdin"],
                                input=text, text=True, encoding="utf-8", capture_output=True, timeout=45)
        return result.returncode == 0 and output.is_file()
    return False


def narration(plan, selected, directory, enabled):
    if not enabled:
        return None, "Captions requested"
    tracks = []
    for index, (scene, frames) in enumerate(selected):
        voice = directory / f"voice-{index:02}.wav"
        normalized = directory / f"audio-{index:02}.wav"
        seconds = frames/plan["fps"]
        script = scene["narration"]
        if frames < scene["frames"]:
            words = script.split()
            script = " ".join(words[:round(len(words)*frames/scene["frames"])])
        if script and not synthesize(script, plan["language"], voice):
            return None, f"Local voice unavailable for {plan['language']}. Captions exported."
        if not script:
            inputs = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono"]
        else:
            import wave
            with wave.open(str(voice), "rb") as wav:
                spoken = wav.getnframes() / wav.getframerate()
            speed = max(1, spoken/max(0.15, seconds-.10))
            if speed > 2.4:
                return None, "Narration exceeds the allotted scene time. Captions exported."
            af = f"atempo={speed:.5f},apad"
            inputs = ["-i", voice, "-af", af]
        run_media("ffmpeg", ["-v", "error", "-y", *inputs, "-ar", "44100", "-ac", "1", "-t",
                             f"{seconds:.8f}", normalized])
        tracks.append(f"file '{normalized.name}'")
    playlist = directory / "audio-list.txt"
    playlist.write_text("\n".join(tracks), encoding="ascii")
    output = directory / "narration.wav"
    run_media("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "1", "-i",
                         playlist, "-c:a", "pcm_s16le", output])
    return output, "Synchronized to scene ranges with local speech synthesis"


def export_source(directory, plan):
    output = directory / "source.zip"
    with ZipFile(output.with_suffix(".tmp"), "w", ZIP_DEFLATED) as source:
        source.writestr("storyboard.json", dump(plan))
        source.writestr("requirements.txt", "pillow>=11\nimageio-ffmpeg>=0.6\n")
        source.writestr("studio/__init__.py", "")
        for file in ("native.py", "drawing.py", "cinematic.py", "primitives.py", "manim_worker.py", "standalone.py",
                     "hardware.py", "mechanisms.py"):
            source.write(ROOT/"studio"/file, f"studio/{file}")
        if plan.get("schema")==2:
            from .vector_export import svg_frame

            for scene in plan["scenes"]:
                source.writestr(f"artwork/scene-{scene['ordinal']:02}.svg",svg_frame(plan,scene))
        source.writestr("README.txt", "Install requirements.txt, then run python -m studio.standalone storyboard.json.\n"
                        "This produces silent scene clips. The Studio supplies the assembled and narrated MP4.\n")
    output.with_suffix(".tmp").replace(output)


def render_cached(plan, scene, count, quality, output, renderer, progress):
    if not scene.get("graph"):
        clip(plan,scene,count,quality,output,renderer,progress)
        return
    cache = path(f"renders/_cache/{fingerprint(plan,scene,count,quality,renderer)}.mp4")
    if not cache.is_file():
        cache.parent.mkdir(parents=True,exist_ok=True)
        temporary = cache.with_suffix(".working.mp4")
        clip(plan,scene,count,quality,temporary,renderer,progress)
        temporary.replace(cache)
    os.utime(cache,None)
    output.unlink(missing_ok=True)
    try:
        os.link(cache,output)
    except OSError:
        shutil.copyfile(cache,output)
    prune_clip_cache(cache.parent, keep=cache)


def prune_clip_cache(directory, keep, budget=1024**3):
    files = []
    for file in directory.glob("*.mp4"):
        if not file.stem.endswith(".working"):
            stat = file.stat()
            files.append((stat.st_mtime,stat.st_size,file))
    total = sum(size for _,size,_ in files)
    for _,size,file in sorted(files):
        if total<=budget:
            break
        if file!=keep:
            file.unlink(missing_ok=True)
            total-=size


def render_review(plan, scene, output, frames, quality, iterations, materialize):
    from .critique import accept_fit, fitted_title, scene_review

    baseline = scene_review(output, plan, scene, frames, quality)
    result = {"baseline": baseline, "baseline_clip": relative(output), "attempts": [], "selected": "baseline"}
    if baseline["title"]["overflow"] == 0:
        return scene, output, result
    for attempt in range(iterations):
        layout = baseline["title"].copy()
        layout["available"] *= 1 - .05 * attempt
        proposal = {**scene, "fitted_title": fitted_title(layout)}
        edited = materialize(proposal)
        measured = scene_review(edited, plan, proposal, frames, quality)
        passed = accept_fit(baseline, measured)
        result["attempts"].append({"correction": "Fit shot title within safe area", "accepted": passed,
                                   "clip": relative(edited), "measurement": measured})
        if passed:
            result["selected"] = "corrected"
            return proposal, edited, result
    return scene, output, result


def produce_scene(key, ordinal, progress):
    from .narration import prepare

    generation=one("SELECT * FROM generation WHERE id=?", (key,))
    if not generation or not 1<=ordinal<=len(generation["storyboard"]["scenes"]):
        raise ValueError("Scene not found.")
    plan=generation["storyboard"]
    if plan["schema"]==2:
        progress(.04,"Measuring narration")
        plan,master,_=prepare(key,generation,synthesize)
    scene=plan["scenes"][ordinal-1]
    renderer=choose_renderer(generation["options"],scene)
    if renderer=="native":
        ensure_native(lambda *_:None)
    output=path(f"renders/{key}/scenes/scene-{ordinal:02}.mp4")
    output.parent.mkdir(parents=True,exist_ok=True)
    working=output.with_suffix(".working.mp4")
    frames=min(scene["frames"],12*plan["fps"])
    render_cached(plan,scene,frames,480,working,renderer,lambda v:progress(.12+v*.75,"Rendering selected scene"))
    if plan["schema"]==2 and master:
        narrated=output.with_suffix(".narrated.mp4")
        run_media("ffmpeg",["-v","error","-y","-i",working,"-ss",f"{scene['start']:.7f}","-i",master,
                             "-c:v","copy","-c:a","aac","-af","apad","-t",f"{frames/plan['fps']:.7f}",narrated])
        narrated.replace(output)
        working.unlink(missing_ok=True)
    else:
        working.replace(output)
    poster(output)


def produce(key, kind, progress):
    generation = one("SELECT * FROM generation WHERE id=?", (key,))
    plan, options = generation["storyboard"], generation["options"]
    audio, status = None, None
    if plan["schema"] == 2:
        from .narration import prepare

        progress(.02,"Measuring narration")
        plan,audio,status=prepare(key,generation,synthesize)
    is_preview = kind == "preview"
    total = sum(scene["frames"] for scene in plan["scenes"])
    limit = min(8*plan["fps"],total) if is_preview else total
    quality = 480 if is_preview else plan["quality"]
    selected = []
    remaining = limit
    for scene in plan["scenes"]:
        if remaining <= 0:
            break
        frames = min(remaining, scene["frames"])
        selected.append((scene, frames))
        remaining -= frames
    directory = path(f"renders/{key}/{kind}")
    directory.mkdir(parents=True, exist_ok=True)
    outputs, adapters, reviews = [], [], []
    fallback = options["renderer"] in {"auto", "mixed"} and not renderer_status("manim")["available"]
    progress(.04, "Compiling storyboard")
    for index, (scene, frames) in enumerate(selected):
        renderer = choose_renderer(options, scene)
        if renderer == "native":
            ensure_native(lambda *_: None)
        def materialize(shot):
            tag = fingerprint(plan, shot, frames, quality, renderer) if shot.get("graph") else renderer
            file = directory / f"clip-{index:02}-{tag}.mp4"
            if not file.exists():
                temporary = file.with_suffix(".working.mp4")
                render_cached(plan, shot, frames, quality, temporary, renderer,
                              lambda v: progress(.08+.72*(index+v)/len(selected), f"Rendering scene {index+1} with {renderer}"))
                temporary.replace(file)
            return file

        progress(.08+.72*index/len(selected), f"Rendering scene {index+1} with {renderer}")
        output = materialize(scene)
        if scene.get("graph") and renderer == "native" and (iterations := options.get("review_iterations", 0)):
            progress(.08+.72*(index+1)/len(selected), f"Reviewing rendered scene {index+1}")
            scene, output, assessment = render_review(plan, scene, output, frames, quality, iterations, materialize)
            plan["scenes"][index] = scene
            selected[index] = (scene, frames)
            reviews.append(assessment)
        outputs.append(f"file '{output.name}'")
        adapters.append(renderer)
    playlist = directory / "clips.txt"
    playlist.write_text("\n".join(outputs), encoding="ascii")
    progress(.82, "Preparing local narration")
    if plan["schema"] == 1:
        audio, status = narration(plan, selected, directory, options["narration"])
    output = directory / f"{kind}.mp4"
    temporary = output.with_suffix(".working.mp4")
    audio_args = ["-i", audio, "-c:a", "aac", "-b:a", "128k", "-af", "apad"] if audio else []
    run_media("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "1", "-i", playlist,
                         *audio_args, "-c:v", "copy", "-t",f"{limit/plan['fps']:.7f}",
                         "-movflags", "+faststart", temporary], timeout=240)
    progress(.91, "Checking rendered output")
    evaluation = inspect_video(temporary, plan, limit/plan["fps"], expect_audio=audio is not None)
    evaluation.update({"semantic": semantics(plan), "narration": status, "renderers": adapters,
                       "fallback": "Manim verification unavailable. Used verified native renderer." if fallback else None})
    if reviews:
        evaluation["scene_reviews"] = reviews
    if plan.get("alignment"):
        evaluation["alignment"] = plan["alignment"]
    if not all(evaluation["checks"].values()):
        raise RuntimeError("The video failed a required render check. " + dump(evaluation["checks"]))
    temporary.replace(output)
    poster(output)
    atomic_json(directory / "evaluation.json", evaluation)
    if is_preview:
        write("UPDATE generation SET preview=? WHERE id=?", (relative(output), key))
        return
    subtitles = []
    for scene, frames in selected:
        start = scene["start"]
        captions=scene.get("speech") or [{"text":scene["narration"],"start":start,"end":start+frames/plan["fps"]}]
        for caption in captions:
            subtitles.append(f"{len(subtitles)+1}\n{timestamp(caption['start'])} --> {timestamp(caption['end'])}\n"
                             f"{caption['text'].strip()}\n")
    (directory / "subtitles.srt").write_text("\n".join(subtitles), encoding="utf-8")
    atomic_json(directory / "storyboard.json", plan)
    export_source(directory, plan)
    write("UPDATE generation SET video=?,evaluation=?,storyboard=? WHERE id=?",
          (relative(output), dump(evaluation), dump(plan), key))
