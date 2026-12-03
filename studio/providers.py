import importlib.util
import json
import os
import time

from . import upstream
from .media import run_media
from .store import atomic_json, db, dump, enqueue, one, path, rows, uid

MODEL = "gemini-3.5-flash-lite"
PRICING = "https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite"
BILLABLE_JOBS = ("gemini","gemini_plan")


def available():
    return bool(os.environ.get("GEMINI_API_KEY") and importlib.util.find_spec("google.genai")
                and importlib.util.find_spec("dotenv")) if importlib.util.find_spec("google") else False


def quote(target):
    if not available():
        raise ValueError("Set GEMINI_API_KEY and install google-genai and python-dotenv to request analysis.")
    reference = one("SELECT * FROM refs WHERE id=?", (target,))
    scenes = rows("SELECT idx,start,end,image FROM scenes WHERE ref=? ORDER BY idx LIMIT 8", (target,))
    file = path(f"refs/{target}/report.json")
    if not reference or not file.is_file() or not scenes:
        raise ValueError("Complete local reference processing before requesting Gemini analysis.")
    report = json.loads(file.read_text(encoding="utf-8"))
    audio = report["audio"]
    has_transcript = bool(audio.get("transcript", {}).get("segments"))
    seconds = min(60, reference["meta"]["duration"]) if audio.get("wav") else 0
    output_tokens = 2048 * (1 + int(bool(seconds)) + int(has_transcript))
    estimate = ((len(scenes)*1024 + int(has_transcript)*1600 + seconds*32)*.30 + output_tokens*2.5)/1e6
    key = uid()
    payload = {
        "id": key, "model": MODEL, "images": len(scenes), "audio_seconds": seconds,
        "transcript_chars": 4000 if has_transcript else 0, "estimated_usd": round(estimate, 5),
        "pricing": PRICING, "output_limit_per_call": 2048, "purpose": "gemini",
    }
    with db() as connection:
        connection.execute("DELETE FROM provider_quotes WHERE expires<?", (time.time(),))
        connection.execute("INSERT INTO provider_quotes VALUES(?,?,?,?,0)",
                           (key, target, dump(payload), time.time()+600))
    return payload


def consume_quote(target, key, kind):
    with db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        quote_row = connection.execute(
            "SELECT * FROM provider_quotes WHERE id=? AND target=? AND used=0 AND expires>?",
            (key, target, time.time()),
        ).fetchone()
        if not quote_row:
            raise ValueError("The quote expired or was already used. Request a new quote.")
        snapshot = json.loads(quote_row["snapshot"])
        if snapshot.get("model") != MODEL:
            raise ValueError("Provider pricing or model changed. Request a new quote.")
        if snapshot.get("purpose") != kind:
            raise ValueError("The approved quote is for a different operation.")
        job = enqueue(kind, target, snapshot, connection)
        connection.execute("UPDATE provider_quotes SET used=1 WHERE id=?", (key,))
    return {"id": job}


def approve(target, key):
    return consume_quote(target,key,"gemini")


def quote_plan(options):
    from .planning import SHOT_INSTRUCTION, narrations
    from .knowledge import current_version

    if not available():
        raise ValueError("Configure the Gemini API key and optional SDK before requesting cloud planning.")
    if options.planner!="gemini" or not options.script.strip() or options.scenes:
        raise ValueError("Gemini planning takes a lesson script and the Gemini planner selection.")
    chunks=narrations(options.script)
    if len(chunks)>options.duration:
        raise ValueError("Allow at least one second per storyboard scene.")
    prompt = json.dumps({"title":options.topic,"fragments":chunks},ensure_ascii=False)
    output_limit=2048
    budget_tokens = len(prompt.encode("utf-8")) + len(SHOT_INSTRUCTION.encode("utf-8")) + 128
    key=uid()
    public={"id":key,"model":MODEL,"characters":len(options.script),"beats":len(chunks),"requests":1,
            "output_limit_per_call":output_limit,"pricing":PRICING,
            "estimated_usd":round((budget_tokens*.30 + output_limit*2.5)/1e6,5)}
    snapshot={**public,"purpose":"gemini_plan","options":options.model_copy(update={"draft":True}).model_dump(),
              "prompt":prompt,"version":current_version()["id"]}
    with db() as connection:
        connection.execute("DELETE FROM provider_quotes WHERE expires<?",(time.time(),))
        connection.execute("INSERT INTO provider_quotes VALUES(?,?,?,?,0)",(key,key,dump(snapshot),time.time()+600))
    return public


def approve_plan(key):
    # The plan quote's target is the eventual draft id, separate from reference ids.
    result=consume_quote(key,key,"gemini_plan")
    return {**result,"generation":key}


def gemini_plan(target,payload,progress):
    from .planning import SHOT_INSTRUCTION
    from .storyboard import GenerateInput, create

    if not available() or payload["model"]!=MODEL:
        raise ValueError("The approved Gemini configuration is unavailable.")
    options=GenerateInput.model_validate(payload["options"])
    progress(.18,"Submitting the approved script")
    try:
        client=CappedClient(payload["output_limit_per_call"])
        data=json.loads(client.request([SHOT_INSTRUCTION,payload["prompt"]]))
    except Exception as error:
        raise ValueError(f"Gemini storyboard request failed ({type(error).__name__}). A fresh approval is required to retry.") from None
    progress(.76,"Validating cinematic scenes locally")
    create(options,version_id=payload["version"],key=target,approved_shots=data)


class CappedClient:
    """Use the upstream analysis functions with bounded SDK requests."""

    def __init__(self, limit):
        from google import genai
        from google.genai import types

        self.types = types
        self.config = types.GenerateContentConfig(max_output_tokens=limit, response_mime_type="application/json",
                                                  thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"))
        self.client = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"],
            http_options=types.HttpOptions(timeout=75000, retry_options=types.HttpRetryOptions(attempts=1)),
        )

    def request(self, parts):
        response = self.client.models.generate_content(model=MODEL, contents=parts, config=self.config)
        return response.text or ""

    def analyze_images(self, images, prompt):
        return self.request([*(self.types.Part.from_bytes(data=image.read_bytes(), mime_type="image/jpeg")
                               for image in images), prompt])

    def analyze_text(self, text, prompt):
        return self.request([prompt, text[:4000]])

    def analyze_audio(self, audio_path, prompt):
        return self.request([self.types.Part.from_bytes(data=audio_path.read_bytes(), mime_type="audio/wav"), prompt])


def json_result(data):
    if isinstance(data, dict):
        return {key: json_result(value) for key, value in data.items()}
    if isinstance(data, list):
        return [json_result(value) for value in data]
    return data.model_dump(mode="json") if hasattr(data, "model_dump") else data


def gemini_analysis(target, payload, progress):
    if not available() or payload["model"] != MODEL:
        raise ValueError("The approved provider configuration is unavailable.")
    directory = path(f"refs/{target}")
    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    audio = report["audio"]
    scenes = rows("SELECT id,start,end,image,observations,vector FROM scenes WHERE ref=? ORDER BY idx LIMIT ?",
                  (target, payload["images"]))
    client = CappedClient(payload["output_limit_per_call"])
    result = {"mode": "AI-assisted estimates", "quote": payload, "data": {}, "incomplete": {}}

    def execute(label, function):
        try:
            result["data"][label] = json_result(function())
        except Exception as error:
            # Provider exceptions may echo request details. Store the class only.
            result["incomplete"][label] = type(error).__name__

    progress(.12, "Submitting approved keyframes to Gemini")
    execute("visual", lambda: upstream.module("gemini.visual").analyze_keyframes(
        client, [path(scene["image"]) for scene in scenes], [(scene["start"], scene["end"]) for scene in scenes]
    ))
    if payload["transcript_chars"] and audio.get("transcript"):
        progress(.47, "Submitting approved transcript excerpt")
        execute("transcript", lambda: upstream.module("gemini.text").analyze_transcript(
            client, upstream.module("models").Transcript.model_validate(audio["transcript"])
        ))
    if payload["audio_seconds"] and audio.get("wav"):
        progress(.68, "Submitting approved audio excerpt")
        sample = directory / "gemini-audio.wav"
        try:
            original = audio["stems"].get("no_vocals", audio["wav"])
            run_media("ffmpeg", ["-v", "error", "-y", "-i", path(original), "-t",
                                 payload["audio_seconds"], "-ar", "16000", "-ac", "1", sample])
            execute("audio_events", lambda: upstream.module("gemini.audio").analyze_audio(client, sample))
        finally:
            sample.unlink(missing_ok=True)
    atomic_json(directory / "gemini.json", result)
    if not result["data"]:
        raise ValueError("Gemini did not return a usable result. See the provider report.")
    index_visual_labels(target, scenes, result["data"].get("visual", {}).get("labels", []))


def index_visual_labels(target, scenes, labels):
    from .knowledge import LABEL_TERMS, encode, refresh_reference

    updated = False
    for label in labels:
        index = label.get("scene_index")
        if type(index) is not int or not 0 <= index < len(scenes):
            continue
        scene = scenes[index]
        terms = [label.get("caption"), label.get("shot_type")]
        if isinstance(label.get("objects"), list):
            terms.extend(label["objects"][:16])
        terms = [" ".join(term.split())[:240] for term in terms if isinstance(term, str) and term.strip()]
        if not terms:
            continue
        obs = scene["observations"]
        obs["ai_labels"] = {"terms": terms, "method": "Approved Gemini keyframe annotation",
                            "scope": "Sampled frame only", "range": [scene["start"], scene["end"]]}
        content = " ".join([*terms, *(LABEL_TERMS.get(tag, tag) for tag in obs["tags"]),
                            *(line["text"] for line in obs["transcript"])])
        vector = encode(content) + scene["vector"][256:]
        with db() as connection:
            connection.execute("UPDATE scenes SET vector=?,observations=? WHERE id=?",
                               (dump(vector), dump(obs), scene["id"]))
        updated = True
    if updated:
        refresh_reference(target)
