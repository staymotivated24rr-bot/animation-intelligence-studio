import argparse
import json
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe

from .native import render_native


def main():
    parser = argparse.ArgumentParser(description="Render the exported Studio storyboard into scene clips.")
    parser.add_argument("storyboard", type=Path)
    parser.add_argument("--output", type=Path, default=Path("clips"))
    args = parser.parse_args()
    plan = json.loads(args.storyboard.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)
    for index, scene in enumerate(plan["scenes"], 1):
        render_native(plan, scene, scene["frames"], plan["quality"],
                      args.output / f"scene-{index:02}.mp4", get_ffmpeg_exe())


if __name__ == "__main__":
    main()
