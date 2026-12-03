# Phase 9 progress

The Studio runs on the existing Windows workspace and uses its original SQLite database. The live dashboard reported one reference, 98 indexed scenes, eight completed renders, 23 entries in the review queue and no active jobs after startup. The pre-edit backup contained 24 candidate records with results across all statuses and two knowledge versions. No demonstration approvals or fixture feedback were added to the live workspace.

Phase 9 delivers a verified local workflow for supported scripts. Broader script coverage, production-quality assessment and validation with multiple authorized real references remain open.

## Implementation and verification

| Subphase | Implemented and verified | Remaining scope |
| --- | --- | --- |
| 9A | Verified database backup, pre-edit Git state, 13 baseline tests, two native baseline shots and five pinned specialist source audits. See [the repository integration audit](REPOSITORY_INTEGRATION_AUDIT.md) for source, licenses, pins, dependencies and measured hardware. | End-to-end external tool runs are deferred where their dependencies or execution models do not fit Studio. |
| 9B | Balanced sparse point seeding, forward-backward tracks and spatially supported dominant transforms in `motion.py` and `tracking.py`. Timestamped residual groups, coverage and video-level composition, pacing and speech evidence appear in the existing library. Tests use known background and foreground translations. | Evidence can indicate screen motion. Ground-truth object identity, pose, depth and semantic narration alignment require additional review. Existing analyzed assets stay intact. VIDEO.md schema interoperability is pending. |
| 9C | Bounded `object_easing` capability proposes a compiled travel curve from a supported accelerate-and-settle observation. Phase 8 tested, approved and rollback workflows apply to it. A fixture verifies that the evidence changes authored drawing commands. Three synthetic clips exercised full ingestion, analysis, candidate rendering and approval into versions 2–4 in an isolated workspace. | Real-reference validation of object easing and richer learned character behavior remain pending. |
| 9D | Local script understanding compiles an explicit size-exclusion mechanism through narration evidence, shot direction, validated scene data, original drawing and separate visual and educational checks. Generic local continuation now requires shared terms and a continuation cue. Unsupported beats get an error naming the beat. Existing approval-gated Gemini and installed-local Ollama options remain available. | Arbitrary-domain grounding and automated claim verification remain incomplete. Paid providers were not invoked. |
| 9E | Original vector cutaway, physically different pore and particle sizes, separate lanes, continuous particle state across scenes and a persistent success path in the backtracking recap. Main scene-graph architecture and prior rigs remain. | Broader artwork, acting, character interactions and sustained production art direction still need work and review. |
| 9F | Separate character, camera and transition strengths extend visual, motion and story controls. Same-script, same-seed A/B/Both rendered runs show combined camera, placement and object travel changes at a fixed palette. Applied IDs and evidence appear in the storyboard. | Three authorized real references with distinct production styles were unavailable. Calibration tests verify execution and scope. |
| 9G | Render-time critic samples up to ten frames per shot and records activity, contrast, typography and graph checks. It rerenders a deficient title with a bounded typography correction and keeps it only when fit and body-motion checks pass. The iteration limit is configurable from zero to two. The portrait regression exercised baseline, correction and assembly. | Motion and contrast warnings remain advisory. Automatic corrections for foot sliding, text overlap elsewhere, excessive character motion and semantic mismatch remain open. |
| 9H | Retained native rendering, clip caching and prior verified-renderer selection. The source ZIP now includes its required hardware module and the standalone mechanism module. An extracted ZIP independently rendered and decoded a 30-frame scene. | Windows Application Control still blocks ManimPango 0.7.1. WSL lists only the stopped Docker Desktop distribution. The Studio kept native rendering and left security policy intact. |
| 9I | The membrane action clock uses measured speech endpoints where present. Both final demonstrations used local English synthesis at 0.8×, retained subtitles and exported reusable source. Existing local-audio and voiceless workflows remain. | The Windows System.Speech inventory exposed English voices. Hindi, Telugu, provider TTS, exact word and phrase action alignment, and a Cartesia run remain open. |
| 9J | Training dataset export now requires explicit rights confirmation and hashes encoded clips to remove exact duplicates. A local three-reference export verified a source-held validation split. Hardware and model-license preflight are in the audit. | The published original LTXV low-VRAM LoRA configuration targets 24 GB. No weights, preprocessing, validation, checkpoint inference, or cloud training were run. |
| 9K | Timestamped abrupt-camera feedback now compares measured camera speed and rendered samples on the actual reviewed scene. Approval and future storyboard conditioning were exercised on a deliberately fast calibration rig. Unclassified feedback is retained for manual review. | Verified correction for other feedback classes on their source shots remains open. |
| 9L | Added a held-out filtration benchmark. Verified scene and export regressions, finalized two voiced examples, the Phase 8/9 matched comparison and reference A/B. The rubric remains for human ratings. | A production-quality rating, general held-out coverage and additional character interaction benchmarks remain open. |

## Repository integrations

The video-reverse-engineering adapter is the active external integration. The five Phase 9 specialist repositories were evaluated in isolated checkouts. Studio implements the applicable patterns locally with its existing CPU workflow and validated scene data. The [repository integration audit](REPOSITORY_INTEGRATION_AUDIT.md) records the source inspection, dependencies and licenses.

| Repository | Inspected commit | Status in Studio |
| --- | --- | --- |
| [video-reverse-engineering](https://github.com/AndrewPopesku/video-reverse-engineering/tree/8edaff655aef9be77aea8b134f5929bf1bf3fd71) | `8edaff6` | Existing pinned adapter retained for scene detection and timeline export. Reference analysis and resumption are covered by the test suite. |
| [ReelMimic](https://github.com/edenfunf/reelmimic/tree/0c3bfa108fbd1eb096756d7e863c85240aec08fa) | `0c3bfa1` | Audited shot-level review and correction. Studio implements a bounded native render and review cycle. |
| [rea-video](https://github.com/JuneYaooo/rea-video/tree/601e82b76234690de3101fcf8d43d01956cea1e3) | `601e82b` | Audited separation of measurements and interpretation. Studio reports timestamped motion evidence with its inference limits. VIDEO.md interoperability is pending. |
| [Code2Video](https://github.com/showlab/Code2Video/tree/637509294e936b231d220bb555cf74eeedcb9dfd) | `6375092` | Audited the planning, rendering and critic stages. Studio implements that separation using validated scene data. Generated-code execution and external provider calls remain outside this integration. |
| [Reanimate](https://github.com/NiazMorshed2007/reanimate/tree/3f7a55a2986a84ca2173e86ee9127eefe31d046d) | `3f7a55a` | Audited frame activity comparisons. Studio measures matched temporal samples for its own native scene revisions. |
| [CoTracker](https://github.com/facebookresearch/co-tracker/tree/82e02e8029753ad4ef13cf06be7f4fc5facdda4d) | `82e02e8` | Audited windowed tracking and reviewed the noncommercial checkpoint license. Studio uses bounded OpenCV tracking. Model inference remains unverified on the laptop. |

## Local demonstrations

Artifact paths in this section refer to the originating workspace. The rendered videos, calibration data, reports and live reference footage are stored under ignored local directories. A public checkout contains the implementation and the held-out benchmark script.

| Demonstration | Result | Workspace artifact |
| --- | --- | --- |
| Backtracking trail lesson | 68 seconds, 2,040 decoded frames at 30 fps, local English narration. Route edges, adjacent state and recap checks passed. | `.studio-tools/phase9-demo/renders/efa9b762c29a40559090b2e0d398f09b/render/render.mp4` |
| Held-out dialysis membrane | 24 seconds, 720 decoded frames at 30 fps, local English narration. All six size-exclusion, narration-order and continuity checks passed. | `.studio-tools/phase9-demo/renders/d8489502a08f44738e2e57537d5545de/render/render.mp4` |
| Phase 8 compared with Phase 9 | Same filtration script, 24 seconds, 30 fps, native renderer, seed 9 and 0.8× narration. Phase 8 rendered generic moving relation nodes. Phase 9 shows the cross-section and checks the mechanism. Phase 8 plays at left. | `.studio-tools/phase9-demo/phase8-vs-phase9.mp4` |
| Reference-conditioned A/B | Both selections use the same eight-second fluid-transfer script, seed 13, palette, 480p, 24 fps and native renderer. A uses camera `.3574`, framing `.47` and travel `.3885`. B uses `.30`, `.61` and `.42`. The combined run applied camera `.3574`, framing `.61` and travel `.3885`. | `.studio-tools/phase9-calibration/reference-comparison.mp4` and `comparison.json` |
| Camera feedback | At 0.42 seconds, a fixture flagged abrupt pan. The measured peak camera transform rate fell from `.64471` to `.50121` units per second across matched three-second clips. Both variants decoded the expected samples. Approval created version 2 in the demo database and a subsequent storyboard used camera control `.216` in place of the `.30` base control. | `.studio-tools/phase9-demo/feedback-demonstration.json` and `.studio-tools/phase9-demo/demos/748e9a9665ff2b15a0154a78/` |

The filmstrip review found a ghosted filtration diagram during a dissolve and a backtracking recap that retraversed the tree. The final filtration cutaway uses a stable camera, larger chamber and clean cuts. The final backtracking recap retains the reached goal and the successful route. The QA results measure observable properties. No human aesthetic rating was collected.

The paired reference test decoded 192 corresponding frames. Mean absolute luminance difference was 2.1859 on the 8-bit scale with an unchanged palette. The matched Phase 8/9 MP4 decoded 720 frames with audio.

## Verification for publication

| Check | Observed result |
| --- | --- |
| Phase 8 baseline | 13 tests passed in 107.10 seconds before Phase 9 edits. |
| Phase 9 automated suite | 19 tests passed in 102.29 seconds on December 3, 2026. Six Phase 9 tests cover spatial motion separation, residual grouping, executable easing evidence, the held-out membrane lesson, backtracking recap continuity and a title correction through the native renderer. |
| Syntax and diff checks | Python compiled successfully, `node --check` passed for the frontend scripts and Git reported no whitespace errors in the outgoing change. |
| Render decoding | FFprobe decoded all six videos from disk. The narrated backtracking, membrane and Phase 8/9 comparison contained 2,040, 720 and 720 frames at 30 fps. The reference A/B contained 192 frames at 24 fps. Both camera feedback clips contained 72 frames at 24 fps. |
| Browser and live state | Earlier Edge verification covered the correction limit, independent conditioning controls and held-out benchmark. The publication check queried the live dashboard and confirmed the existing one reference, 98 scenes, eight completed renders, 23 review entries and zero active jobs. |

The outgoing Git trees and staged report were checked for credential signatures, literal credential candidates, private paths, embedded binary media, large blobs and unexpected file types. The public repository contains source, tests and documentation. The live database, personal media, checkpoints, generated videos and verification workspaces stay local.

## Known blockers and pending validation

- Reference-conditioned behavior has been demonstrated with synthetic calibration clips. Validation with at least three authorized real references, wider character movement coverage and a human assessment of production quality remain open.
- The local planner can ground supported relationships and reject unsupported beats. General scientific claim checking, semantic alignment on arbitrary scripts and additional held-out benchmarks remain open.
- The critic automatically corrects title fit. Foot sliding, broader text overlap, excessive motion and semantic mismatch still require review. Camera-abruptness feedback has a measured correction on the source shot. Other feedback classes need equivalent validation.
- Windows Application Control blocks the ManimPango DLL. The installed WSL environment only lists Docker Desktop. Native rendering and standalone source export remain verified.
- Only English local narration was verified. Hindi, Telugu, Cartesia and precise word-level animation events remain pending. Gemini and Ollama received no real Phase 9 planning calls during verification.
- The documented LTXV LoRA configuration targets 24 GB VRAM. The laptop GPU has 8 GB. CoTracker inference, model preprocessing, checkpoint training, validation and inference, and a cloud training workflow remain unverified.

## Laptop measurements

The final 480p filtration production took 55.48 seconds elapsed, 28.61 seconds of Python CPU time and a peak Python working set of 87.51 MiB. The revised 480p backtracking production took 85.98 seconds elapsed, 29.77 seconds of Python CPU time and 94.02 MiB peak Python working set, with cached clips eligible for reuse. The initial uncached 68-second backtracking run took 144.13 seconds and peaked at 96.72 MiB. Figures exclude FFmpeg subprocess memory and CPU time. A separate GPU snapshot during native production reported 0% GPU utilization and no application VRAM use. Settings verified CUDA Driver API 13.3 remained available.

On Windows, `./start.ps1` runs Studio on port 8765 when the service is down. The Benchmarks page opens the held-out dialysis script. Run `./.venv/Scripts/python.exe -m pytest -q` for regressions. Use a separate `STUDIO_DATA` workspace for calibration approval and feedback fixtures to preserve live knowledge history.
