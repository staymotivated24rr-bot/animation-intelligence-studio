# Phase 8 progress

## Phase 8A — Baseline

- Started from clean `main` at `2ea5828` with pinned upstream `8edaff655aef9be77aea8b134f5929bf1bf3fd71`. Read the setup guide, implementation history, and existing analysis, learning, storyboard, rendering, feedback, and API paths.
- Baseline tests passed, 6 in 74.45 seconds. Saved a read-only SQLite backup to `.studio-tools/phase8/baseline.sqlite3`.
- The live workspace had one uploaded Neptune reference, 98 indexed scenes, eight completed renders, and knowledge version 2.
- Rendered the existing script path with four text-card scenes at 480p. The eight-second baseline is at `.studio-tools/phase8/before/renders/4929da3346ee491cabaf51b905d6c0e5/preview/preview.mp4`.
- Rechecked the RTX 5050 Laptop GPU, 8,151 MiB VRAM, NVIDIA driver 610.60 with CUDA driver support reported as 13.3, approximately 15.3 GiB RAM and 274 GiB free on C:. No CUDA SDK or local model server executable was found on PATH. Windows still reports the ManimPango Application Control failure; the registered WSL2 distribution is Docker Desktop.

## Phase 8B — Learning and retrieval

- Added spatial motion support, motion-cluster counts, faster sampling when flow or affine residuals increase, and per-scene technique evidence with frames and timestamps. The support number reports heuristic evidence strength. Screen motion cannot establish original camera intent, precise joints, masks, depth layers, or easing functions.
- The learner scans every indexed scene, groups nearby technique parameters, retains complementary evidence and queues rendered candidate comparisons. It keeps the legacy focus primitive compatible. The active library can hold multiple candidates per newer family. SQLite keeps the existing tables and uses additive schema versions within JSON records.
- The 98-scene Neptune reference produced evidence in eight families in the verification workspace. Composition, camera movement, character cadence and transition timing passed baseline-versus-candidate render checks and were approved in the isolated copy for conditioning tests. The live library was reindexed into reviewable candidates without granting those approvals.
- Gemini keyframe labels enter retrieval and candidate evidence only after the existing quote/approval workflow and label validation. The production Gemini path was not exercised with a paid request.

## Phases 8C–8E — Script planning, scene graphs and rendering

- Local planning maps backtracking narration to a connected route, rain-shadow narration to air movement, condensation and rain, existing concepts to checked diagrams, and identifiable relationships to flow, orbit, comparison or progressive diagrams. Unrecognized scripts receive an actionable error. An explicit loopback Ollama adapter can select constrained visuals while keeping every narration fragment intact.
- Cinematic graphs execute bounded actor and camera keyframes, parent transforms, depth ordering, procedural terrain and starfields, a consistent vector explorer, visibly moving diagrams, camera offsets, parallax, particles, progressive reveals and transition blending. The native renderer supersamples frames. Scene artwork can be exported as editable SVG poses through the source bundle.
- Selecting references restricts both retrieval and eligible approved candidates. Separate motion, visual and storytelling strengths blend applied controls with the default values. The storyboard records the approved candidate, eligible reference IDs and resulting control values per shot.
- Verified 24 fps at 480 × 854 portrait, 30 fps at 1,280 × 720 landscape, and 60 fps at 1,080 × 1,080 square with decoded frame and rate checks. Manim 0.22.1 still fails to import ManimPango on Windows with the Application Control error. The available WSL2 distribution is Docker Desktop, so a separate Linux Manim render could not be verified. A Debian/Ubuntu environment with Cairo and Pango is the documented path. [Manim installation](https://docs.manim.community/en/stable/installation/uv.html)

## Phase 8F — Production and feedback

- The existing generator now accepts typed/uploaded scripts, optional uploaded audio, source selection, strength controls and draft storyboards. Review or edit an individual graph, regenerate that scene as a separate revision, request a scene preview, render an eight-second sequence preview, and then render and export the full video. A content-addressed clip cache can reuse unchanged scenes, with transition dependencies included in the key.
- Local speech is synthesized in phrases, measured from WAV output, and fit by allocating scene frames. The uploaded-audio path measures duration and accepts optional precise scene boundaries. Without manually supplied boundaries, scene allocation is proportional to narration word count and is labeled as estimated. 0.8× narration, voiceless output, captions, and SRT export are supported. Only English voices were available on the verification machine. Hindi and Telugu need installed compatible voices; Cartesia is not implemented.
- Timestamped feedback can produce bounded camera, stride, object motion, composition, or transition adjustments. Review notes and automated results remain separate. Human review is still required for overall cinematic quality, semantic accuracy outside recognized traces, and subjective feedback.

## Phase 8G — Model-training feasibility

- This environment has no PyTorch/Diffusers CUDA runtime or installed model checkpoint. The device reports 8,151 MiB (about 7.96 GiB), leaving little to no margin against Wan2.1 T2V-1.3B's published 8.19 GB inference figure, depending on units. CPU offloading is documented for inference, so the published figure alone cannot establish a compatibility limit. Wan declares Apache-2.0 for its weights. No fine-tuning memory figure for the target configuration was verified. [Wan2.1 model documentation](https://github.com/Wan-Video/Wan2.1)
- Hugging Face reports LTX-Video LoRA at 5 GB for the training stage under their tested constrained setup, with FP8 weights, gradient checkpointing, and precomputed conditions and latents. It excludes validation, and preprocessing can need more memory. Their CogVideoX-5B LoRA entry is 18 GB. This leaves a possible LTX trial, with uncertain preprocessing, validation and checkpoint inference fit on the laptop. Determine the exact LTX checkpoint and its separate model-weight license before adopting it. [Finetrainers support matrix](https://github.com/huggingface/finetrainers#support-matrix) · [Lightricks model licensing](https://github.com/Lightricks/LTX-Video#license)
- Dataset export includes richer motion captions, provenance and reference-grouped splits. Model installation, preprocessing, training, resumption, checkpoint inference and validation on this GPU remain unverified. No new external repositories, large dependency installs, model weights or training runs were initiated. A scoped LTX feasibility run requires approval for the exact dependencies and weights plus explicitly training-cleared material.

## Source map

| Area | Files |
| --- | --- |
| Analysis, evidence and versions | `motion.py`, `techniques.py`, `knowledge.py`, `providers.py`, `references.py` |
| Planner, scene graph and vector playback | `planning.py`, `scenegraph.py`, `storyboard.py`, `cinematic.py`, `drawing.py`, `primitives.py`, `native.py`, `vector_export.py` |
| Production, evaluation and workflow | `narration.py`, `render.py`, `revisions.py`, `work.py`, `routes.py`, `benchmarks.py`, `evaluation.py` |
| UI and persistence compatibility | `static/production.js`, `static/studio.js`, `static/library.js`, `datasets.py`, `archives.py` |
| Regression coverage | `tests/test_analysis.py`, `tests/test_cinematic.py` |

## Phase 8H — Verification and demonstrations

- The Studio suite passed nine tests, covering legacy render and archive behavior, timestamped observations, candidate deduplication, selected-reference scoping, multiple approvals, camera differences, gait checks, overlapping clip reuse and uploaded audio timing. Edge verified creation of a draft, previewing an individual scene, creating and previewing a scene revision, rendering the sequence preview, rendering the full MP4, and HTTP range downloads of the MP4 and source ZIP. The browser fixture rendered 192 frames at 24 fps.
- A reviewer-feedback fixture for the backtracking clip in the isolated workspace proposed a camera-control adjustment from 0.4484 to 0.328. Its regression and changed-frame checks passed. These test ratings are neither user ratings nor a quality assessment.
- Rendered and decoded a 30-frame shot from each of the seven cinematic benchmark programs. The smoke clips are in `.studio-tools/phase8/smoke`. Existing engineering fixtures and held-out binary search remain in the benchmark catalog.
- The live app has one reference with 98 scenes and eight prior completed renders. The Phase 8 extraction completed and the Training Centre has 23 tested candidates for review, including prior work, while the active live knowledge version remained v2.

| Demonstration | Workspace path | Verified result |
| --- | --- | --- |
| Unseen-script backtracking explainer | `.studio-tools/phase8/after/renders/a48c41b9072d482b9129170b9ddbdfc4/render/render.mp4` | 76 seconds, 2,280 decoded frames, 480p, AAC, route adjacency and scene continuity passed |
| Rain-shadow explainer | `.studio-tools/phase8/after/renders/2c9c775994f5406e87a9c043a9ad1a5b/render/render.mp4` | 66 seconds, 1,980 decoded frames, 480p, AAC, content marked for human review |
| Old vs cinematic script workflow | `.studio-tools/phase8/phase7-vs-phase8.mp4` | 240 frames, Phase 7 cards on the left and Phase 8 scene playback on the right |
| Matched reference conditioning | `.studio-tools/phase8/phase8-reference-ab.mp4` | 240 frames, unconditioned on the left and Neptune-conditioned on the right |

Both full renders contain measured English narration at 0.8×, SRT, storyboard JSON, and source ZIPs with SVG poses. The reference A/B kept the script, seed (12), palette, length (eight seconds), 30 fps, 480p and renderer fixed. The selected reference changed camera travel (0.3000 → 0.4484), subject placement (0.4700 → 0.5365), stride (1.0000 → 1.1463) and transition timing (0.3400 → 0.4065). Average absolute luminance difference was 4.187 on the 8-bit scale across 240 paired decoded frames. This verifies changed behavior under the same palette. It does not provide a visual quality rating or a two-reference comparison.

### Known limitations and continuation

- The shipped local rules cover interpretable relationships and a small set of structured concepts. General script understanding, automatic conceptual accuracy for unseen domains, exact word alignment, reconstructed poses and production-quality visual evaluation remain open. The Ollama model path needs an installed model and a real integration run. Gemini supports approval-gated reference annotation and storyboard planning. Cartesia remains separate work.
- For a previously processed reference, use **Reference library → Extract cinematic techniques**. In **Training centre**, open a candidate's evidence and comparison, and approve it if appropriate. In **Video generator**, select the reference and create a draft. Scene regeneration creates a separate version of the draft while keeping the narration.
- For new production work, use the live Studio on port 8765 and run `.\.venv\Scripts\python.exe -m pytest -q` before changing renderer, timing, or backup behavior. The verification outputs and SQLite snapshots are kept under the ignored `.studio-tools/phase8` directory. The live application data remains in its existing `studio-data` directory.

## Hardware follow-up

CPU tuning, bounded long-shot processing, cache limits, approval-gated Gemini storyboards and matched hardware benchmarks are recorded in [HARDWARE_OPTIMIZATION.md](HARDWARE_OPTIMIZATION.md).

The current suite passed 13 tests, including interrupted long-shot resume, paged retrieval, cache eviction, and single-use storyboard approval with a mocked provider. Edge verified the live hardware readings and storyboard planner options. The restarted Studio retained the existing reference, 98 scenes, eight renders, and 23 review entries.
