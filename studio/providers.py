import importlib.util
import json
import os
import time

from . import upstream
from .media import run_media
from .store import atomic_json, db, dump, enqueue, one, path, rows, uid

MODEL = "gemini-2.5-flash"
PRICING = "https://ai.google.dev/gemini-api/docs/pricing#gemini-2.5-flash"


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
    estimate = (len(scenes)*512*.3 + int(has_transcript)*1300*.3 + seconds*32 + output_tokens*2.5)/1e6
    key = uid()
    payload = {
        "id": key, "model": MODEL, "images": len(scenes), "audio_seconds": seconds,
        "transcript_chars": 4000 if has_transcript else 0, "estimated_usd": round(estimate, 5),
        "pricing": PRICING, "output_limit_per_call": 2048,
    }
    with db() as connection:
        connection.execute("DELETE FROM provider_quotes WHERE expires<?", (time.time(),))
        connection.execute("INSERT INTO provider_quotes VALUES(?,?,?,?,0)",
                           (key, target, dump(payload), time.time()+600))
    return payload


def approve(target, key):
    with db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        quote_row = connection.execute(
            "SELECT * FROM provider_quotes WHERE id=? AND target=? AND used=0 AND expires>?",
            (key, target, time.time()),
        ).fetchone()
        if not quote_row:
            raise ValueError("The quote expired or was already used. Request a new quote.")
        job = enqueue("gemini", target, json.loads(quote_row["snapshot"]), connection)
        connection.execute("UPDATE provider_quotes SET used=1 WHERE id=?", (key,))
    return {"id": job}


class CappedClient:
    """Use the upstream analysis functions with bounded SDK requests."""

    def __init__(self, limit):
        from google import genai
        from google.genai import types

        self.types = types
        self.config = types.GenerateContentConfig(max_output_tokens=limit, response_mime_type="application/json",
                                                  thinking_config=types.ThinkingConfig(thinking_budget=0))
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
    scenes = rows("SELECT start,end,image FROM scenes WHERE ref=? ORDER BY idx LIMIT ?", (target, payload["images"]))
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
