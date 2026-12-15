# Step 06 — Full-Episode Visual & Cross-Scene Continuity QA (`06_VisualQA`)

## Purpose
While Step 05's Per-Scene Critics guarantee that each individual `SceneXX.tsx` looks great in isolation, **Step 06** audits the **assembled full episode across scene boundaries** (`Scene 00` $\rightarrow$ `Scene 01` $\rightarrow$ ... $\rightarrow$ `Scene NN`) to guarantee:
1. **Cast & Accessory Continuity**: Bob and secondary Popcats keep consistent accessories, badge colors, and visual identities across consecutive scenes.
2. **Recurring Prop & Setting Consistency**: Because scenes in Step 05 are built in parallel by separate subagents, Step 06 verifies that recurring props (e.g., the same `$1 Lemonade Stand` or `$1M Painting` appearing in `Scene01`, `Scene02`, and `Scene04`) look visually consistent rather than changing style between scenes.
3. **Clean Boundary Cuts, Seamless Loop Seam, & Audio Pacing**: Verifies zero visual glitches on scene cuts (including the wrap-around loop transition `Scene NN end -> Scene 00 start` in `continuity_manifest.json`) and ensures `<SfxCue>` sound effects don't collide across consecutive scene boundaries or the loop seam.

---

## Execution Workflow (Main Agent)

### 1. Render Full-Episode Continuity Keyframes
Run [`render_continuity_strip.py`](../06_VisualQA/render_continuity_strip.py):

```bash
python3 <skill_dir>/06_VisualQA/render_continuity_strip.py \
  --episode-dir <workspace>/Results/<video_id>
```

This script:
- Automatically runs `05_BuildScenes/assemble_episode.py` to ensure `src/active_episode/entry_episode.tsx` is up to date.
- Renders `start`, `mid`, and `end` `1080×1920` PNG stills for every scene across the assembled `EpisodeVideo` into `Results/<video_id>/qa/episode_continuity/`.
- Writes `Results/<video_id>/qa/episode_continuity/continuity_manifest.json`.

---

### 2. Launch Full-Episode Continuity Critic Subagent
Spawn a **Continuity Critic Subagent** guided by [`prompts/continuity_critic.md`](../06_VisualQA/prompts/continuity_critic.md):
- The Critic visually inspects the rendered boundary/midpoint PNGs (`read_file`) and compares `Scene00.tsx .. SceneNN.tsx`.
- Writes `Results/<video_id>/06_continuity_review.json` with `"verdict": "APPROVED"` or `"NEEDS_REVISION"`.

---

### 3. Surgical Cross-Scene Fix Loop (If Needed)
If `06_continuity_review.json` returns `"verdict": "NEEDS_REVISION"`:
1. For each entry in `crossSceneIssues`, message or launch the Builder Subagent(s) for the affected `SceneXX.tsx` files with the exact `requiredFix` (for example, sharing an SVG prop component between `Scene01.tsx` and `Scene02.tsx`).
2. Re-run `render_continuity_strip.py` (which re-assembles the episode and re-renders the continuity frames) and have the Continuity Critic verify the fix until `"verdict": "APPROVED"` is achieved.
