import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = json.loads((ROOT / "upstream.json").read_text(encoding="utf-8"))
VENDOR = ROOT / "vendor" / "video-reverse-engineering"


def verify_upstream():
    revision = subprocess.check_output(
        ["git", "-C", str(VENDOR), "rev-parse", "HEAD"], text=True
    ).strip()
    dirty = subprocess.check_output(
        ["git", "-C", str(VENDOR), "status", "--porcelain", "--untracked-files=no"],
        text=True,
    ).strip()
    if revision != PIN["commit"] or dirty:
        raise RuntimeError("The upstream checkout must match the audited commit with no edits.")
    return revision


def main():
    if not (VENDOR / ".git").exists():
        if VENDOR.exists() and any(VENDOR.iterdir()):
            raise RuntimeError("The upstream checkout directory is occupied.")
        subprocess.run(["git", "init", str(VENDOR)], check=True)
        subprocess.run(
            ["git", "-C", str(VENDOR), "fetch", "--depth", "1", PIN["url"], PIN["commit"]],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(VENDOR), "checkout", "--detach", "FETCH_HEAD"], check=True
        )
    print(f"Verified upstream {verify_upstream()}")


if __name__ == "__main__":
    main()
