# Hardware optimization

## Measured workstation

Windows 11 Home build 26200, Ryzen 7 260 with 8 cores and 16 logical processors, and a GeForce RTX 5050 Laptop GPU. The device reported 8,151 MiB of dedicated VRAM, 7,910 MiB free in the snapshot, compute capability 12.0 and NVIDIA driver 610.60. The CUDA Driver API initialized with one device and reported 13.3. Windows reported 15,676 MiB of visible RAM, with 928 MiB available during one snapshot, and 280,540 MiB free on the workspace disk. A CUDA compiler, PyTorch, Diffusers and faster-whisper were absent from the Studio environment. Driver initialization verifies driver access. Model execution and training compatibility still require a separate runtime test.

## Before and after

Measurements used the same laptop, reference ranges and storyboard. Python peak working set is the Windows worker's resident high-water mark and excludes FFmpeg subprocesses and GPU memory. Elapsed time includes writing the output and, for rendering, waiting for FFmpeg to finish. These are individual matched runs.

| Local workload | Before | After | Python peak before → after |
| --- | ---: | ---: | ---: |
| Motion sampling and palette analysis across 12 shots, 156.7 seconds of the existing Neptune footage | 64.61 s | 35.43 s | 109.42 → 69.21 MiB |
| Native 720p cinematic render, 120 frames at 30 fps | 14.65 s / 8.19 fps | 11.72 s / 10.24 fps | 58.93 → 79.55 MiB |

All scene sample counts matched, totaling 1,047 adaptive samples. All **114 saved evidence-frame SHA-256 hashes**, the motion summaries used by the benchmark, and palette and composition results matched. The two native render MP4s were byte-for-byte identical. The render speedup uses about 21 MiB more Python working set for its bounded resize pipeline.

Requesting the same 120-frame clip through the scene cache took 11.07 seconds on a cold run and 2.5 milliseconds on a warm run. Both clip hashes matched the benchmark render. This measures scene-cache lookup and reuse, before narration and final video assembly.

FFmpeg successfully encoded and FFprobe verified a 360-frame 720p H.264 result using NVENC. In a separate 12-second transcode test, median times over three runs were 2.94 seconds with libx264 and 2.88 seconds with NVENC. Output sizes at the tested settings were 1.25 MB and 3.69 MB respectively. This encoder test used an existing video. Studio uses the CPU renderer and verified CPU encoding settings.

Local raw reports are in `.studio-tools/hardware/`. `tools/benchmark_hardware.py` records wall time, Python peak working set, analysis output signatures and video metadata. Use the same reference, scene boundaries, offsets and storyboard when comparing runs. Example commands from the project directory:

```powershell
$video = 'C:/path/to/reference.mp4'
$cuts = 'C:/path/to/boundaries.json'
$plan = 'C:/path/to/storyboard.json'
./.venv/Scripts/python.exe -m tools.benchmark_hardware analysis --reference $video --boundaries $cuts --offset 27 --scenes 12 --output .studio-tools/hardware/recheck-analysis
./.venv/Scripts/python.exe -m tools.benchmark_hardware render --storyboard $plan --offset 1 --frames 120 --quality 720 --output .studio-tools/hardware/recheck-render
```

## CPU workflow

- One worker processes jobs sequentially. The worker defaults to two CPU threads per numerical or codec stage. Set `STUDIO_CPU_THREADS=1` for a more conservative profile or choose up to four threads.
- The original cut scan remains continuous. After cut detection, long shots receive analysis windows of up to 30 seconds. Windows are processed in batches of 12 and completed windows are saved to SQLite. Timing exports retain the actual cut boundaries. Existing partially processed jobs keep their original index scheme.
- Motion analysis advances the CPU decoder when neighboring time requests permit it and falls back to timestamp seeks if the reported time disagrees. Palette calculation counts the same 512 RGB bins in bounded stripes. Frame sampling remains adaptive.
- Incremental learning reads scene batches, retains bounded evidence per technique, and runs approved deterministic animation capabilities locally. Storyboard planning scores the scene queries together while paging the vector store.
- Native rendering retains its antialiasing, FPS, composition and H.264 quality settings. It reuses stable background gradients and transition frames, overlaps one resize with the next draw, and emits ordered frames. A 1 GiB content-addressed scene cache reuses encodes. Cache pruning preserves finished renders and reference media.
- Optional faster-whisper uses one user-configured CPU INT8 model and handles longer WAV files in overlapping windows. This path requires an installed runtime and compatible local weights. Local Demucs uses CPU and its existing cached-checkpoint check.

## Providers and neural preflight

Gemini 3.5 Flash-Lite is available as a script-only storyboard planner and as optional visual analysis for references. Every billable job requires its own expiring quote and approval. Storyboard requests send the title and narration script. Returned shot data is constrained to supported templates, and the original narration and technical animation controls stay local. The storyboard request contains no reference media. No paid API request was sent during hardware verification. [Gemini pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) · [Gemini migration notice](https://aistudio.google.com/docs/deprecations#gemini-2.5-flash-models)

Neural video-model installation would require verifying the specific weights and license, CUDA runtime support for compute capability 12.0, peak VRAM for training and validation, RAM for CPU offload, and disk space for weights, preprocessing, checkpoints and outputs. Recheck available RAM and VRAM with the active workload before requesting approval. Quantization and mixed precision require compatible models and runtimes. CPU offloading trades VRAM for system RAM. No weights were downloaded and no training was started. The dataset export and trainer interface can support a future separately approved cloud GPU integration.

The existing Manim 0.22.1 environment was rechecked. Windows Application Control still blocked the ManimPango native module. There is no general-purpose WSL distribution installed. No security controls were changed. The native renderer remains available.
