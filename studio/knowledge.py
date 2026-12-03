import hashlib
import json
import re
from statistics import median

import numpy as np

from . import upstream
from .hardware import SCENE_BATCH_SIZE
from .store import db, decode, dump, enqueue, now, one, rows
from .techniques import FAMILIES, active_ids, observations as cinematic_observations, specification

LABEL_TERMS = {
    "directional focus": "pan glide translate directional movement arrow tracking follow",
    "apparent zoom": "depth focus zoom scale enlarge shrink camera",
    "staged reveal": "reveal additive progressive diagram build sequence typography mask",
    "stable composition": "static hold steady still explain",
}


def encode(text):
    words = re.findall(r"\w{2,}", text.lower())
    counts = np.zeros(256)
    for term in [*words, *(f"{a} {b}" for a, b in zip(words, words[1:]))]:
        slot = hashlib.blake2s(term.encode(), digest_size=1).digest()[0]
        counts[slot] += 1
    return (counts / max(1, np.linalg.norm(counts))).round(5).tolist()


def index_scene(ref, start, end, palette, layout, motion, transcript):
    speed = motion["speed_p90"]
    affines = [item["affine"] for item in motion["samples"] if item["affine"] and item["affine"]["inliers"] >= 0.65]
    observations = [
        {"level": "Measured", "label": "Optical flow", "value": f"{speed:.3f} frame widths/second (90th percentile)"},
        {"level": "Measured", "label": "Tracked feature points", "value": len(motion["tracks"])},
    ]
    tags = ["stable composition"] if speed < 0.018 else []
    if speed >= 0.025 and max(map(abs, motion["direction"])) > 0.008 and motion["sample_count"] >= 5:
        tags.append("directional focus")
        observations.append({"level": "Inferred", "label": "Directional focus",
                             "value": "Coherent screen-space motion can guide attention."})
    zoom_samples = [a for a in affines if abs(a["scale"]-1) > 0.012]
    if len(zoom_samples) >= 3:
        tags.append("apparent zoom")
        observations.append({"level": "Estimate", "label": "Apparent zoom",
                             "value": "Coherent scale change in a subset of tracked points."})
    if len(motion["luma_peaks"]) >= 2:
        tags.append("staged reveal")
        observations.append({"level": "Estimate", "label": "Visual change windows", "value": motion["luma_peaks"]})
    if affines:
        observations.append({"level": "Estimate", "label": "Partial affine motion",
                             "value": f"{len(affines)} samples with ≥65% RANSAC inliers. Camera/object origin ambiguous."})
    temporal = motion.get("temporal", {})
    split = motion.get("motion_evidence", {})
    if split.get("local_runs"):
        tags.append("camera-compensated motion")
        observations.append({"level": "Estimate", "label": "Camera-compensated motion",
                             "value": [run["range"] for run in split["local_runs"]]})
    if temporal.get("apparent_cycle"):
        period = temporal["apparent_cycle"]
        observations.append({"level": "Estimate", "label": "Repeated screen motion",
                             "value": f"Approx. {period['seconds']} s recurrence, correlation {period['correlation']:.2f}."})
    if temporal.get("edge_build_estimate", 0) > .025:
        observations.append({"level": "Measured", "label": "Edge detail increased",
                             "value": f"+{temporal['edge_build_estimate']*100:.1f} percentage points across sampled frames."})
    if transcript:
        observations.append({"level": "Measured", "label": "Transcript overlap",
                             "value": f"{len(transcript)} timestamped speech segments intersect this scene."})
    text = " ".join([*ref["tags"].values(), *(LABEL_TERMS.get(tag, tag) for tag in tags),
                     *(line["text"] for line in transcript)])
    text_vector = encode(text)
    visual_vector = [
        min(speed * 5, 1), *[abs(value) for value in motion["direction"]],
        min(end - start, 15) / 15, layout["edge_density"] * 2,
        *[value * 2 for value in layout["edge_grid"]],
        *[int(palette[0]["hex"][offset:offset+2], 16) / 255 for offset in (1, 3, 5)],
    ]
    unexpected_motion = [point["time"] for point in motion["samples"] if point["luma_change"] > .08]
    alignment = [
        {"speech_start": segment["start"], "nearest_luma_event": event,
         "offset_seconds": round(event-segment["start"], 3)}
        for segment in transcript
        if start <= segment["start"] < end and unexpected_motion
        for event in [min(unexpected_motion, key=lambda value: abs(value-segment["start"]))]
    ]
    return {
        "palette": palette, "composition": layout, "motion": motion, "annotations": observations,
        "transcript": transcript, "tags": tags, "embedding": "Local hashed text + measured feature vector",
        "speech_visual_timing": alignment,
        "unsupported": ["Rig reconstruction", "Exact easing", "Layer separation", "Semantic object identity",
                        "Pose estimation", "Detailed typography", "Particle and mask attribution"],
    }, text_vector + visual_vector


def position_store(scenes, part="mixed"):
    def select(vector):
        if part == "text":
            return vector[:256]
        if part == "visual":
            return vector[256:]
        return vector
    store = upstream.module("embeddings_store").EmbeddingStore
    return store.from_embeddings([
        {"scene_index": index, "vector": select(scene["vector"]), "dimensions": len(select(scene["vector"])),
         "modalities": [part]} for index, scene in enumerate(scenes)
    ])


def search(q, limit=8, references=None):
    return search_many([q],limit,references)[0]


def search_many(queries, limit=8, references=None):
    matches = [[] for _ in queries]
    vectors = [encode(query) for query in queries]
    if (references is not None and not references) or not any(any(vector) for vector in vectors):
        return matches
    clause = " WHERE ref IN (" + ",".join("?" for _ in references) + ")" if references else ""
    with db() as connection:
        cursor = connection.execute(
            "SELECT id,ref,idx,start,end,image,vector FROM scenes" + clause +
            " ORDER BY rowid DESC LIMIT 6000", references or ()
        )
        while batch := cursor.fetchmany(128):
            scenes = [decode(row) for row in batch]
            store = position_store(scenes,"text")
            for index,vector in enumerate(vectors):
                if not any(vector):
                    continue
                matches[index].extend({
                    **{key:value for key,value in scenes[hit["scene_index"]].items() if key!="vector"},
                    "score":hit["score"],
                } for hit in store.search(vector,top_k=limit) if hit["score"]>0)
                matches[index].sort(key=lambda item:(-item["score"],item["id"]))
                del matches[index][limit:]
    for hits in matches:
        for hit in hits:
            hit["score"] = round(hit["score"],4)
    return matches


def learned_references(query, selected):
    ready = rows(
        "SELECT refs.id, refs.name, refs.tags FROM refs WHERE EXISTS ("
        "SELECT 1 FROM jobs WHERE jobs.target=refs.id AND kind='analyze' AND status='done') "
        "AND EXISTS (SELECT 1 FROM scenes WHERE scenes.ref=refs.id) ORDER BY refs.id"
    )
    if selected:
        available = {ref["id"] for ref in ready}
        if any(key not in available for key in selected):
            raise ValueError("Wait for all selected references to finish analysis in the Reference library.")
        chosen = selected
    else:
        terms = set(re.findall(r"\w{3,}", query.casefold()))
        ids = [ref["id"] for ref in ready]
        hits = search(query, limit=24, references=ids)
        scores = {
            ref["id"]: len(terms & set(re.findall(r"\w{3,}", " ".join([
                ref["name"], *ref["tags"].values(),
            ]).casefold()))) for ref in ready
        }
        for match in hits:
            scores[match["ref"]] = max(scores[match["ref"]], match["score"])
        chosen = sorted(ids, key=lambda key: (-scores[key], key))[:3]

    library = {}
    for key in chosen:
        groups = {}
        for item in rows(
            "SELECT id, json_extract(observations,'$.techniques') AS techniques FROM scenes WHERE ref=? "
            "AND idx % MAX(1, (SELECT COALESCE(MAX(idx),0)/240 + 1 FROM scenes WHERE ref=?))=0 "
            "ORDER BY idx LIMIT 240", (key, key),
        ):
            for signal in json.loads(item["techniques"] or "[]"):
                if signal["family"] in FAMILIES and signal["confidence"] >= .50:
                    # Older observations lack a reference ID. The indexed row owns the provenance.
                    example = {**signal, "reference": key, "scene": item["id"]}
                    groups.setdefault(signal["family"], []).append(example)
        for family, evidence in groups.items():
            spec = specification(family, median(item["spec"]["value"] for item in evidence))
            entry = {"id": f"measured:{key}:{family}", "spec": spec, "evidence": {
                "confidence": max(item["confidence"] for item in evidence), "examples": evidence[:8],
            }}
            library.setdefault(family, []).append((entry, {key}))
    return chosen, library


def cluster():
    scenes = rows("SELECT id,vector FROM scenes ORDER BY rowid DESC LIMIT 1500")
    if not scenes:
        return {}
    count = min(6, max(1, int(len(scenes)**0.5)))
    unique = len({tuple(scene["vector"][256:]) for scene in scenes})
    vectors = position_store(scenes, "visual")
    try:
        groups = vectors.cluster(min(count, unique))
    except ImportError:
        groups = local_clusters(vectors.vectors, min(count, unique))
    return {key: [scenes[index]["id"] for index in group] for key, group in groups.items()}


def local_clusters(vectors, count):
    centers = [vectors[0]]
    for _ in range(count - 1):
        distances = np.linalg.norm(vectors[:, None] - np.array(centers), axis=2)
        centers.append(vectors[int(np.argmax(distances.min(axis=1)))])
    labels = np.zeros(len(vectors), dtype=int)
    for _ in range(16):
        labels = np.argmin(np.linalg.norm(vectors[:, None] - np.array(centers), axis=2), axis=1)
        updated = [vectors[labels == index].mean(axis=0) if np.any(labels == index) else center
                   for index, center in enumerate(centers)]
        if np.allclose(updated, centers):
            break
        centers = updated
    return {index: np.flatnonzero(labels == index).tolist() for index in sorted(set(labels.tolist()))}


def technique_id(seed):
    return hashlib.sha256(seed.encode()).hexdigest()[:24]


def legacy_focus(ref, scenes):
    known = rows("SELECT id,ref,vector FROM scenes WHERE ref<>? ORDER BY rowid DESC LIMIT 3000", (ref["id"],))
    store = position_store(known, "visual")
    for scene in scenes:
        obs = scene["observations"]
        motion = obs["motion"]
        if not ({"directional focus", "apparent zoom", "staged reveal"} & set(obs["tags"])):
            continue
        matches = store.search(scene["vector"][256:], top_k=3)
        similar = [{"scene": known[match["scene_index"]]["id"], "similarity": round(match["score"], 4)}
                   for match in matches]
        duration = max(0.45, min(1.2, 0.60 + motion["speed_p90"] * 2))
        spec = {
            "kind": "subject_focus", "ease_seconds": round(duration, 2), "travel": 0.30,
            "glow": 0.52 if "apparent zoom" in obs["tags"] else 0.32,
            "description": "Move a focus marker between educational diagram objects with a settled arrival.",
        }
        provenance = {"reference": ref["id"], "sha256": ref["hash"], "source": ref["source"], "scene": scene["id"],
                      "range": [scene["start"], scene["end"]], "observations": obs["tags"], "similar": similar,
                      "assessment": "Possible refinement" if similar and similar[0]["similarity"] >= 0.92
                      else "Distinct measured example"}
        add_candidate(technique_id(scene["id"]), spec, provenance)
        return


def learn_reference(ref):
    grouped = {}
    after = -1
    count = 0
    legacy = False
    while batch := rows("SELECT * FROM scenes WHERE ref=? AND idx>? ORDER BY idx LIMIT ?",
                        (ref["id"],after,SCENE_BATCH_SIZE)):
        after = batch[-1]["idx"]
        count += len(batch)
        if not legacy and any(
                {"directional focus","apparent zoom","staged reveal"} & set(scene["observations"]["tags"])
                for scene in batch):
            legacy_focus(ref,batch)
            legacy = True
        with db() as connection:
            for scene in batch:
                obs = scene["observations"]
                signals = cinematic_observations(scene)
                for signal in signals:
                    family = signal["family"]
                    control = FAMILIES[family]
                    width = (control.high-control.low)/5
                    bucket = min(4, int((signal["spec"]["value"]-control.low)/width))
                    signal["reference"] = ref["id"]
                    examples = grouped.setdefault(family,{}).setdefault(bucket,[])
                    examples.append(signal)
                    if len(examples)>12:
                        examples.sort(key=lambda item:item["confidence"], reverse=True)
                        del examples[12:]
                obs["techniques"] = signals
                connection.execute("UPDATE scenes SET observations=? WHERE id=?", (dump(obs),scene["id"]))
    with db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        for family, groups in grouped.items():
            control = FAMILIES[family]
            width = (control.high-control.low)/5
            for bucket, examples in groups.items():
                representative = max(examples, key=lambda item: item["confidence"])
                spec = representative["spec"]
                existing = [decode(row) for row in connection.execute(
                    "SELECT * FROM candidates WHERE family=? AND status IN ('approved','tested','proposed')", (family,)
                )]
                similar = next((item for item in existing if item["spec"].get("schema") == 2 and
                                abs(item["spec"]["value"]-spec["value"]) <= max(.04,width*.8)), None)
                samples = sorted(examples, key=lambda item: item["confidence"], reverse=True)[:12]
                if similar:
                    evidence = similar["evidence"]
                    by_scene = {item["scene"]: item for item in evidence.get("examples", []) + samples}
                    evidence["references"] = sorted({item["reference"] for item in by_scene.values()}
                                                    | set(evidence.get("references", [])))
                    evidence["examples"] = list(by_scene.values())[-160:]
                    connection.execute("UPDATE candidates SET evidence=? WHERE id=?", (dump(evidence), similar["id"]))
                    continue
                if abs(spec["value"]-control.baseline) < .035:
                    continue
                candidate_id = technique_id(f"v2:{ref['id']}:{family}:{bucket}")
                evidence = {**representative, "schema": 2, "references": [ref["id"]],
                            "source": ref["source"], "sha256": ref["hash"], "examples": samples,
                            "assessment": "Distinct control range" if not existing else "Complementary control range"}
                add_candidate(candidate_id, spec, evidence, connection, family)
    return {"scenes": count, "families": sorted(grouped)}


def refresh_reference(key):
    ref = one("SELECT * FROM refs WHERE id=?", (key,))
    if not ref:
        raise ValueError("Reference not found.")
    return learn_reference(ref)


def add_candidate(key, spec, evidence, connection=None, family="subject_focus"):
    if connection is None:
        with db() as owned:
            return add_candidate(key, spec, evidence, owned, family)
    cursor = connection.execute(
        "INSERT OR IGNORE INTO candidates VALUES(?,?,'proposed',?,?,NULL,?)",
        (key, family, dump(spec), dump(evidence), now()),
    )
    if cursor.rowcount:
        enqueue("candidate", key, connection=connection)
    return key


def review(key, action):
    with db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        candidate = decode(connection.execute("SELECT * FROM candidates WHERE id=?", (key,)).fetchone())
        if not candidate:
            raise ValueError("Candidate not found.")
        if action == "reject" and candidate["status"] in {"tested", "failed", "proposed"}:
            connection.execute("UPDATE candidates SET status='rejected' WHERE id=?", (key,))
            return None
        if action != "approve" or candidate["status"] != "tested" or not candidate["result"]["passed"]:
            raise ValueError("Only a candidate with passing implementation and render checks may be approved.")
        previous = decode(connection.execute("SELECT * FROM versions ORDER BY id DESC LIMIT 1").fetchone())
        family = candidate["family"]
        active = dict(previous["active"])
        active[family] = key if family == "subject_focus" else [*active_ids(active, family), key]
        cursor = connection.execute(
            "INSERT INTO versions(parent,active,note,created) VALUES(?,?,?,?)",
            (previous["id"], dump(active), f"Approved {candidate['family']} {key[:8]}", now()),
        )
        evidence = {**candidate["evidence"], "approved_version": cursor.lastrowid}
        connection.execute("UPDATE candidates SET status='approved',evidence=? WHERE id=?", (dump(evidence), key))
        return cursor.lastrowid


def rollback(version):
    with db() as connection:
        connection.execute("BEGIN IMMEDIATE")
        snapshot = decode(connection.execute("SELECT * FROM versions WHERE id=?", (version,)).fetchone())
        if not snapshot:
            raise ValueError("Knowledge version not found.")
        current = connection.execute("SELECT MAX(id) FROM versions").fetchone()[0]
        cursor = connection.execute(
            "INSERT INTO versions(parent,active,note,created) VALUES(?,?,?,?)",
            (current, dump(snapshot["active"]), f"Restored active library from v{version}", now()),
        )
        return cursor.lastrowid


def current_version():
    return one("SELECT * FROM versions ORDER BY id DESC LIMIT 1")
