import sys

from .runner import update
from .store import one


def main(job_id):
    job = one("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not job:
        raise ValueError("Job no longer exists.")

    def progress(amount, stage):
        update(job_id, amount, stage)

    if job["kind"] == "analyze":
        from .analysis import process_reference

        process_reference(job["target"], progress)
    elif job["kind"] == "learn":
        from .knowledge import refresh_reference

        progress(.15, "Indexing scene evidence")
        refresh_reference(job["target"])
    elif job["kind"] == "candidate":
        from .render import test_candidate

        test_candidate(job["target"], progress)
    elif job["kind"] in {"preview", "render"}:
        from .render import produce

        produce(job["target"], job["kind"], progress)
    elif job["kind"] == "scene_preview":
        from .render import produce_scene

        generation,ordinal=job["target"].rsplit(":",1)
        produce_scene(generation,int(ordinal),progress)
    elif job["kind"] == "gemini":
        from .providers import gemini_analysis

        gemini_analysis(job["target"], job["payload"], progress)
    elif job["kind"] == "gemini_plan":
        from .providers import gemini_plan

        gemini_plan(job["target"],job["payload"],progress)
    elif job["kind"] == "renderer":
        from .render import renderer_check

        renderer_check(job["target"], progress)
    elif job["kind"] == "demo":
        from .render import primitive_demo

        primitive_demo(job["target"], job["payload"], progress)
    elif job["kind"] == "dataset":
        from .datasets import export_dataset

        export_dataset(job["target"], job["payload"], progress)
    else:
        raise ValueError("Unsupported job type.")


if __name__ == "__main__":
    main(sys.argv[1])
