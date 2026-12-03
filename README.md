# Animation Intelligence Studio

[Phase 9 progress](PHASE_9_PROGRESS.md) records the latest results. The [integration audit](REPOSITORY_INTEGRATION_AUDIT.md) covers evaluated upstream projects and model feasibility.

Animation Intelligence Studio is an independent, loopback-only workspace for analyzing reference footage and rendering educational animations. Economy Mode stores and processes media on your machine.

## Start on Windows

Open PowerShell in this project folder and run the startup script.

```powershell
.\start.ps1
```

Open [Animation Intelligence Studio](http://127.0.0.1:8765/). Keep the terminal running and press **Ctrl+C** to stop. The first launch creates the Python environment, installs ordinary dependencies, checks out the pinned upstream if needed, and queues renderer verification. Python 3.13, Git, and either FFprobe on PATH or Node/npm on x64 are required. No provider key or model download is required.

On WSL2 or Linux, use `bash start.sh` with a Linux Python 3.13 environment. Use a Linux checkout or recreate the platform-specific virtual environment, and choose a separate data directory for concurrently running Studio instances. WSL2 was installed on the verification workstation, which had only the Docker Desktop distribution registered.

The Studio uses FFmpeg and FFprobe from PATH when available, with the imageio-ffmpeg wheel and pinned npm FFprobe binary as fallbacks. To specify binaries use `STUDIO_FFMPEG` and `STUDIO_FFPROBE`.

### Manim setup

Manim is the preferred renderer. Install it in a separate Python environment and run its demonstration in **Settings**.

```powershell
python -m venv .manim-venv
.\.manim-venv\Scripts\python.exe -m pip install manim==0.22.1
```

On Linux, Manim may also require Cairo and Pango system packages. Set `STUDIO_MANIM_PYTHON` to use an environment at another path. The Studio marks an adapter available after a verification MP4 decodes and passes stream checks. **Auto** prefers verified Manim and uses the verified Pillow/FFmpeg vector renderer when necessary. **Mixed** uses Manim for diagrams and the native renderer for selected card and character scenes.

Windows Application Control blocked native libraries required by ManimPango, OpenTimelineIO, and scikit-learn on the verification machine. This machine uses the native renderer, reference timeline JSON and NumPy clustering. OTIO and FCP XML are attempted when the upstream timeline adapter can load. WSL2 and a working Manim render remain unverified.

## Reference to animation

1. Open **Upload & import** to add MP4, MOV or WebM files. Record source and usage rights and optionally add subject, visual style and teaching-purpose categories. SHA-256 prevents duplicate ingestion.
2. Follow processing in **Reference library** or **Training history**. Cancel or retry incomplete jobs. The worker saves scene boundaries, completed scene observations, and individual render clips as checkpoints.
3. Open **Scene explorer** or **Motion analysis** to inspect keyframes, adaptive samples, optical flow, feature tracks, palette, composition and apparent affine changes. Observations distinguish measurements, estimates and inferences. **Style profiles** can combine reference-derived or user-supplied palettes.
4. Use **Training centre** to compare a tested motion candidate with its baseline. Approval creates a new active knowledge version. **Training history** restores earlier library snapshots as new versions.
5. Open **Video generator** and enter or upload a script, use a selectable-text PDF, or supply authored scene JSON. **Generate video** queues a full render. **Create storyboard** lets you edit or preview scenes first. The default uses completed local reference analyses to select a consistent palette and compatible motion, composition, and timing controls. Select specific indexed videos or switch to approved techniques in the reference controls. Output supports 24, 30 or 60 fps at 480p, 720p or 1080p.
6. Export the MP4, SRT, storyboard JSON and Python source bundle. Cinematic bundles include editable SVG poses. The Studio measures synthesized phrases and uses them to time compatible character and diagram actions. Timing within a phrase is estimated. Use an installed Windows System.Speech voice, eSpeak on Linux, uploaded audio with optional scene boundaries, or voiceless captions. The render checks report decoded frames, audio timing and sustained low motion. The narration speed control supports 0.8×.
7. Score the finished animation and enter a timestamp as seconds or `mm:ss`. Feedback matching a supported timing rule creates a reviewable adjustment and a regression check. Other comments remain stored for review.

The built-in traces cover backtracking search, merge sort, image erosion and dilation, NFA-to-DFA subset construction, the software development life cycle, and held-out binary search. The local cinematic planner also supports rain shadows and recognizable flow, orbit, comparison and process relationships. If the local rules cannot interpret a script, supply an authored scene graph or set `STUDIO_LOCAL_PLANNER_MODEL` to a model already installed in a loopback Ollama service. The planner preserves supplied narration. PDF extraction uses a bounded excerpt from the first twelve pages. Scanned pages require text or OCR from another tool.

### Benchmarks

The fixtures fix scope, duration, renderer, resolution and frame rate. Create a run for each knowledge version you want to compare, render both, then choose the runs in **Benchmarks**. The Studio checks concept traces against expected results and records decoded frames, duration, blank frames, continuity statistics, and typography-bound warnings. Review playback for perceived quality, pacing and legibility.

### Analysis and learning scope

PySceneDetect identifies cuts and OpenCV computes adaptive motion samples, Farneback flow, Lucas–Kanade feature trajectories and RANSAC partial affine motion. The Studio reports detected motion windows, recurring screen motion, local palette and composition summaries, and available speech timestamps. Feature tracks may include background or moving-object points. Detailed pose, parallax, deformation, particle, mask and typography identification are limited. Compressed video does not contain the original rig, layer stack, or exact easing controls.

The incremental engine analyzes all indexed scenes and groups similar evidence into versioned candidate controls for composition, timing, object and camera movement, transitions and other families. Approval promotes tested parameters into the versioned library. Each cinematic scene records which controls influenced playback. Neural-model training is a separate workflow.

## Upstream integration

The Studio clones [AndrewPopesku/video-reverse-engineering](https://github.com/AndrewPopesku/video-reverse-engineering) at `8edaff655aef9be77aea8b134f5929bf1bf3fd71`. Its README declares MIT. The pinned tree has no standalone license or copyright file. The application checks the pin and loads audited modules in `studio/upstream.py`.

| Capability | Integration |
| --- | --- |
| Scenes and keyframes | Upstream PySceneDetect and OpenCV functions with decode and no-cut handling |
| Audio extraction, stems and speech | Upstream FFmpeg, Demucs and faster-whisper hooks. Local RMS and onset measurements work without models. |
| Timelines | Upstream OpenTimelineIO and FCP XML when available, with a portable Studio JSON timeline |
| Visual, transcript and audio events | Upstream Gemini analysis functions through a capped, individually approved provider adapter |
| Embeddings, search and grouping | Local text and scene features, upstream cosine search and K-means, deterministic NumPy clustering fallback |

The upstream public function eagerly imports cloud and model packages and unconditionally calls Demucs. The Studio uses individual modules to keep the local path independent from those dependencies.

### Optional providers

- **faster-whisper**. Install `faster-whisper` into the analysis environment and set `STUDIO_WHISPER_MODEL` to an existing CTranslate2 model directory. The worker enables Hugging Face Hub offline mode for this stage.
- **Demucs**. An existing compatible Demucs/PyTorch installation and matching htdemucs checkpoint in the Torch Hub cache enable local CPU stem separation. The verification setup did not have weights for transcription or separation.
- **Gemini**. An existing `google-genai` and `python-dotenv` installation and `GEMINI_API_KEY` enable optional visual analysis and storyboard planning. Request a quote from the processed reference or select Gemini in the generator, review the payload and cost estimate, and approve the request. Billing depends on provider metering. [Gemini API pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)
- **Other adapters**. Cartesia, Motion Canvas, p5.js, D3.js, NetworkX, Mermaid, PlantUML and Blender are extension points and do not have implemented adapters in this release.

## Backup, import and dataset preparation

The default storage directory is `studio-data`. Set `STUDIO_DATA` to an absolute directory to open a separate workspace. Reference deletion removes original footage and direct extracts. Previously rendered movies and approved generalized components remain usable.

Place a training ZIP in `imports` for startup scanning or add it through **Upload & import**. The importer checks archive paths, files and checksums, preserves source attachments and annotations, and recognizes compatible style palettes. The expected training ZIP was absent from the initial workspace.

When the queue is idle, export a complete data ZIP from **Settings**. To restore it, start the Studio with a fresh `STUDIO_DATA` directory and import the ZIP. Restore validates checksums, preserves earlier jobs as history, and uses the receiving workspace's renderer verification.

Training centre can export a captioned clip ZIP with timing, rights, provenance and per-reference training/validation grouping. One source yields a training split only. `studio/datasets.py` exposes NVIDIA GPU detection and a Python adapter contract for external dataset preparation, training, checkpointing and evaluation.

## Architecture and verification

FastAPI serves the static ES-module frontend and the local API at `/docs`. SQLite uses WAL mode and a persistent single worker. Worker jobs have wall-time limits and process-tree cancellation. On Windows the Studio uses Job Objects with memory caps when assignment is available. Reference media and imported text are treated as data. Candidate execution is restricted to parameterized, checked-in animation components.

The storyboard model in `studio/storyboard.py` and drawing commands in `studio/drawing.py` are shared by both renderer adapters.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The verification workspace includes a labeled synthetic calibration clip, its approved candidate, two comparison runs and a narrated backtracking explainer. See [PROGRESS.md](PROGRESS.md) for the verification record.

Phase 8 includes separate narrated backtracking and rain-shadow demos, matched reference-conditioning comparisons, and local model-training feasibility findings. See [PHASE_8_PROGRESS.md](PHASE_8_PROGRESS.md).

The CPU profile, CUDA and NVENC checks, memory use and rendering comparisons on the RTX 5050 laptop are documented in [HARDWARE_OPTIMIZATION.md](HARDWARE_OPTIMIZATION.md).
