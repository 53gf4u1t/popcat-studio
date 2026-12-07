# Step 05 — Parallel Per-Scene Remotion Building & Visual Critique (`05_BuildScenes`)

## Purpose
Transform the frame-exact timing manifest (`Results/<video_id>/04_timing.json`) into a complete set of rich, animated Remotion React/TypeScript scenes (`Results/<video_id>/scenes/Scene00.tsx .. SceneNN.tsx`), where **every individual scene is built by its own Scene Builder Subagent and relentlessly audited (both visually via rendered PNGs and in code) by its own Per-Scene Critic Subagent**.

---

## Self-Contained `bun` / Remotion Project
`Framework/05_BuildScenes/` is a self-contained `bun` project containing:
- `package.json`, `bun.lock`, `tsconfig.json`, `node_modules/` (pre-installed with `remotion`, `@remotion/cli`, `@remotion/sfx`, `@remotion/shapes`, `@remotion/paths`, `@remotion/transitions`, `@remotion/motion-blur`, `@remotion/noise`, `@remotion/layout-utils`, `@remotion/animation-utils`, `@remotion/rounded-text-box`, `@remotion/animated-emoji`, `@remotion/google-fonts`, `@remotion/media-utils`, `@remotion/gif`, `@remotion/lottie`).
- `public/popcat_closed.png`, `public/popcat_open.png`.
- `src/` — The `@framework` library ([`PopcatActor.tsx`](../05_BuildScenes/src/components/PopcatActor.tsx), [`StagePrimitives.tsx`](../05_BuildScenes/src/components/StagePrimitives.tsx), [`SmoothCaption.tsx`](../05_BuildScenes/src/components/SmoothCaption.tsx), [`choreography.ts`](../05_BuildScenes/src/choreography.ts), [`ShortVideo.tsx`](../05_BuildScenes/src/ShortVideo.tsx), [`theme.ts`](../05_BuildScenes/src/theme.ts)).
- [`REMOTION_MODULES.md`](../05_BuildScenes/REMOTION_MODULES.md) — Curated reference of all `@remotion/*` modules and `@framework` physical rigging tools.
- [`render_scene_frames.py`](../05_BuildScenes/render_scene_frames.py) — Isolated concurrency-safe keyframe renderer for a single `SceneXX.tsx`.
- [`assemble_episode.py`](../05_BuildScenes/assemble_episode.py) — Final barrel generator and full-episode compiler once all scenes pass critique.

---

## Orchestration Workflow (Main Agent)

### Phase 1: Consult Remotion Docs & Prepare Per-Scene Technical Briefs (MANDATORY FIRST STEP)
Before launching any Scene Builder subagents, the Main Agent **MUST**:
1. Read [`REMOTION_MODULES.md`](../05_BuildScenes/REMOTION_MODULES.md).
2. Fetch and search `https://www.remotion.dev/docs/api` (and any relevant module docs such as `/docs/paths/`, `/docs/shapes/`, `/docs/sfx/`, `/docs/layout-utils/`, `/docs/motion-blur/`) using `context-mode` (`ctx_fetch_and_index` + `ctx_search`) to ensure the latest Remotion capabilities are fresh in context.
3. Read `Results/<video_id>/04_timing.json` and map each beat `XX` (`00 .. N-1`) to the specific `@remotion/*` and `@framework` features that best execute its `stageTimeline`:
   - *Holding items (paintings, cups, signs, bags)* $\rightarrow$ `<StageActor heldProp={...} pawPose="hold_front" | "hold_overhead" />` + `<FramedPaintingProp>`.
   - *Throwing, passing, picking up, or eating items* $\rightarrow$ `getPopcatSockets()` + `<PropFlight mode="arc" | "pickup" | "eat">` + `actionPose="throw" | "pickup" | "eat"`.
   - *Drawing paths, arrows, or moving tokens along curves* $\rightarrow$ `@remotion/paths` (`evolvePath`, `getPointAtLength`) + `@remotion/shapes` (`<Arrow/>`, `<Callout/>`, `<Star/>`, `<Pie/>`).
   - *High-speed sprints or impacts* $\rightarrow$ `@remotion/motion-blur` (`<Trail>`) + `@remotion/noise` (`noise2D` camera shake).
   - *Auto-fitting text inside cards/badges* $\rightarrow$ `@remotion/layout-utils` (`fitText`, `measureText`).
   - *Tasteful sound effects* $\rightarrow$ `@remotion/sfx` + bundled local foley via `<SfxCue sound="whoosh" | "ding" | "pageTurn" | "switch" | "shutterModern" | "vineBoom" frame={...} />` (relying on `StagePrimitives.tsx` calibrated per-sound default volumes unless a subtle adjustment is needed).

---

### Phase 2: Single-Wave Parallel Per-Scene Builder + Critic Loops (`1 Builder + 1 Critic per Scene`, All `6–8` Scenes in ONE Wave)
Because our `60–85s` episodes have **`6–8` scenes** and [`render_scene_frames.py`](../05_BuildScenes/render_scene_frames.py) automatically serializes Chromium keyframe renders with a filesystem lock while Builders write TypeScript concurrently, **launch ALL `N` Scene Builder Subagents (`00 .. N-1`) in ONE single parallel wave** (do NOT split `6–8` scenes into slow sequential 3–4 scene waves!):

1. **Scene Builder Subagent (`SceneXX.tsx`)**:
   - Guided by [`prompts/scene_builder.md`](../05_BuildScenes/prompts/scene_builder.md) + Beat `XX`'s JSON slice from `04_timing.json` + the Main Agent's recommended Remotion modules for Scene `XX`.
   - **Include exact `@framework` path in every Builder prompt**: Explicitly tell each Builder that `@framework` lives at `<skill_dir>/05_BuildScenes/src/index.tsx` (there is NO `Framework/video_template/` or `Framework/src/` folder—do not waste turns probing nonexistent paths).
   - Writes `Results/<video_id>/scenes/SceneXX.tsx` (isolated file—never touches other scenes).
   - Runs `render_scene_frames.py`:
     ```bash
     python3 <skill_dir>/05_BuildScenes/render_scene_frames.py \
       --episode-dir <workspace>/Results/<video_id> \
       --scene-index <XX>
     ```
   - Inspects its own rendered PNG keyframes in `Results/<video_id>/qa/scene_XX/` and fixes any obvious issues.

2. **Per-Scene Critic Subagent (`SceneXX` Audit)**:
   - Guided by [`prompts/scene_critic.md`](../05_BuildScenes/prompts/scene_critic.md).
   - **Visually inspects every rendered PNG** in `Results/<video_id>/qa/scene_XX/` using `read_file` (and renders extra intermediate frames with `--extra-frames` if needed).
   - **Reads `Results/<video_id>/scenes/SceneXX.tsx` line-by-line** and reasons about how the code behaves across all frames `0 .. durationInFrames`.
   - Complains ruthlessly about even the smallest flaw (disconnected props, silent Popcats flapping mouths, lazy rectangular placeholder boxes instead of real SVG illustrations, header/caption collisions, clipped text, missing SFX, or non-deterministic CSS transitions).
   - Writes `Results/<video_id>/qa/scene_XX/critic_review.json` with `"verdict": "NEEDS_REVISION"` or `"APPROVED"`.

3. **Multi-Turn Iteration Until Perfection**:
   - If `"verdict"` is `"NEEDS_REVISION"`, the Main Agent sends the Critic's `requiredFixes` back to Scene `XX`'s Builder Subagent (via `send_message`), which updates `SceneXX.tsx`, re-renders the PNG frames via `render_scene_frames.py`, and sends it back to Scene `XX`'s Critic Subagent.
   - Repeat until `Results/<video_id>/qa/scene_XX/critic_review.json` has `"verdict": "APPROVED"`.

---

### Phase 3: Full Episode Assembly (`assemble_episode.py`)
Once **every** scene `00 .. N-1` has `"verdict": "APPROVED"` in its `critic_review.json`, the Main Agent runs:

```bash
python3 <skill_dir>/05_BuildScenes/assemble_episode.py \
  --episode-dir <workspace>/Results/<video_id>
```

This verifies that all scenes exist and passed their Per-Scene Critics, generates `Results/<video_id>/scenes/index.tsx`, mounts the complete episode into `Framework/05_BuildScenes/src/active_episode/entry_episode.tsx`, and runs `bun x tsc --noEmit` to guarantee a clean build for Step 06 and Step 07.
