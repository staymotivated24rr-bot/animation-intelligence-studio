import os
import signal
import subprocess
import sys
import threading
import time

from .bootstrap import ROOT
from .isolation import windows_job
from .store import db, decode, now, one, path, write


def update(job_id, progress, stage):
    write("UPDATE jobs SET progress=MAX(progress,?),stage=?,updated=? WHERE id=? AND status='running'",
          (progress, stage, now(), job_id))


def stop_process(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                       capture_output=True, timeout=15)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


class Runner:
    def __init__(self):
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def start(self):
        write("UPDATE jobs SET status='cancelled',stage='Cancelled',updated=? WHERE status='cancelling'",
              (now(),))
        # A remote call may already have been billed before an interruption.
        write("UPDATE jobs SET status='failed',stage='Interrupted; new approval required',updated=? "
              "WHERE status='running' AND kind='gemini'", (now(),))
        write("UPDATE jobs SET status='queued',stage='Resuming from checkpoints',updated=? "
              "WHERE status='running'", (now(),))
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=25)

    def claim(self):
        with db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            job = decode(connection.execute(
                "SELECT * FROM jobs WHERE status='queued' ORDER BY created,id LIMIT 1"
            ).fetchone())
            if job:
                connection.execute("UPDATE jobs SET status='running',updated=? WHERE id=?",
                                   (now(), job["id"]))
        return job

    def loop(self):
        while not self.stop.is_set():
            job = self.claim()
            if not job:
                self.stop.wait(0.4)
                continue
            try:
                status, reason = self.run(job)
            except Exception as exc:
                status, reason = "failed", str(exc)[-1200:]
            stage = {"done": "Complete", "failed": "Failed", "cancelled": "Cancelled",
                     "queued": "Paused for restart"}[status]
            write("UPDATE jobs SET status=?,stage=?,error=?,updated=?,"
                  "progress=CASE WHEN ?='done' THEN 1 ELSE progress END WHERE id=?",
                  (status, stage, reason, now(), status, job["id"]))

    def run(self, job):
        file = path(f"logs/{job['id']}.log")
        file.parent.mkdir(parents=True, exist_ok=True)
        environment = dict(os.environ, OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="2",
                           MKL_NUM_THREADS="2", PYTHONUTF8="1")
        with file.open("wb") as log:
            process = subprocess.Popen(
                [sys.executable, "-m", "studio.work", job["id"]], cwd=ROOT, env=environment,
                stdout=log, stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            close_job = windows_job(process)
            deadline = time.monotonic() + (7200 if job["kind"] in {"analyze", "render"} else 1800)
            try:
                while process.poll() is None:
                    current = one("SELECT status FROM jobs WHERE id=?", (job["id"],))
                    if current["status"] == "cancelling":
                        return "cancelled", None
                    if self.stop.is_set():
                        if job["kind"] == "gemini":
                            return "failed", "Provider job interrupted. Request new approval to retry."
                        return "queued", None
                    if time.monotonic() > deadline:
                        return "failed", "Job exceeded its execution time limit."
                    self.stop.wait(0.35)
            finally:
                if close_job:
                    close_job()
                stop_process(process)
        if process.returncode:
            with file.open("rb") as log:
                log.seek(max(0, file.stat().st_size - 1800))
                message = log.read().decode("utf-8", errors="replace").strip().splitlines()
            return "failed", message[-1][-750:] if message else "Worker exited unexpectedly."
        return "done", None
