---
step: 03_ScriptAndStoryboard
name: Script & Precision Stage Storyboard
description: Transform the scene-by-scene research draft into a finalized spoken script, atomic caption phrases, and a precision phrase-locked director's stage timeline starring Bob the Popcat.
---

# Step 03: Script & Storyboard (`03_ScriptAndStoryboard`)

## Purpose
Take `01_topic.json` and `02_research_and_ideation.json` and act as the **Showrunner & Animation Director** to produce the locked production blueprint (`03_storyboard.json`) for Step 04 (Voice & Timing) and Step 05 (Scene Building):

1. **Final Spoken Script (`tts`) & Atomic Caption Phrases (`phrases`)**:
   - Punchy, straight-to-the-point spoken narration written for the ear (`tts`), paired with compact, pre-grouped single-line caption phrases (`phrases`) written for the eye.
   - **Visuals Show the Action; Words Trigger Emotion & Sharp Info**: Never waste spoken words describing physical movements or dialogue setup that the animation already shows (*"Bob walks up to the counter, looks at David, and says..."*), and **never passively deliver information like a flat documentary**. Every beat must carry an intentional `emotionalBeat` anchored to the episode's `emotionalTrigger` (`curiosity`, `awe`, `surprise`, `humor`, or `mild_outrage`)—expressing internal scheming, visceral stakes, emotional turns, or crisp high-density reveals.
   - **Tight Word & Duration Sweet Spot (`130–185 words` ideal across `6–8` beats -> `~60–85s`; `<= 205 words` critic cap; `<= 170.0s` hard safety cap)**: Keep every beat razor-sharp (`15–26 words` per beat; `12–20 words` for `Beat 0`) so the video opens on the real-world absurdity + disbelief question (`~8–12s`), gives Bob's story + visual diagrams full breathing room (`~40–55s`), and lands on an unspoiled real-world twist (`~10–15s`) whose final spoken clause **loops seamlessly back into `Beat 0`'s first word** (`seamlessLoop: true` + canonical `loopBridge`) to push APV past 100%—never using canned transition slogans, verbal outros, or repeating the opening setup.
2. **Director-Driven Popcat Stage Choreography & Precision Timeline (`stageTimeline`)**:
   - Instead of rigid stage templates, the model directs the stage like an animated play starring **Bob the Popcat** and the cast (**David, Kevin, Max, Alice**, etc.)—their interactions, accessories, props, and visual pop-ins.
   - Every visual action, character entrance, accessory swap, prop interaction, and diagram animation is specified as a **precision timeline (`stageTimeline`)** locked to exact phrase indices (`startPhraseIndex` → `endPhraseIndex`) so Step 04 can map every cue to exact 60fps frame numbers.

---

## Folder Structure
- `STEP.md` — Orchestration instructions for the main `agy` agent.
- `prompts/director.md` — Prompt template for **Subagent 1 (Scriptwriter & Stage Director)**.
- `prompts/critic.md` — Prompt template for **Subagent 2 (Showrunner & Storyboard Gatekeeper)**.

---

## Orchestration Workflow (Main Agent)

### 1. Read Inputs (`Results/<video_id>/01_topic.json` & `02_research_and_ideation.json`)
Load the topic and the verified scene-by-scene draft from Steps 01 and 02.

### 2. Launch Subagent 1 — Scriptwriter & Stage Director
Invoke a subagent (`invoke_subagent`) with the instructions from [`prompts/director.md`](./prompts/director.md) and the paths to `Results/<video_id>/01_topic.json` and `Results/<video_id>/02_research_and_ideation.json`.
- **What Subagent 1 does**:
  1. Finalizes the spoken `tts` script and groups the on-screen `phrases` (`P0`, `P1`, `P2`, ...) for every scene.
  2. Directs the full stage choreography for each scene using a **precision `stageTimeline`** anchored to `phrases`—detailing every Popcat position, movement, accessory change, prop interaction, and single-focal-visual animation, writes `Results/<video_id>/03_storyboard.json`, and passes `python3 <skill_dir>/validate_step_output.py --step 03 --episode-dir <workspace>/Results/<video_id>`.

### 3. Launch Subagent 2 — Showrunner & Storyboard Critic (The Quality Gate)
Invoke a second independent subagent (`invoke_subagent`) with the instructions from [`prompts/critic.md`](./prompts/critic.md), passing it `Results/<video_id>/03_storyboard.json` alongside `Results/<video_id>/02_research_and_ideation.json`.
- **What Subagent 2 does**:
  1. Audits the spoken script (`tts`), caption tokenization (`phrases`), and pacing across the full video.
  2. Audits every scene's `stageTimeline` against our **Good Stage vs. Bad Stage** and **One Focal Visual / Anti-Wall-of-Text** rules (ensuring Bob and the cats drive the story, visuals only appear when needed, never stacking a top card + bottom table in the same cue, text labels are `<= 24` chars, and every motion cue has an explicit timeline window).
  3. Writes its structured review to `Results/<video_id>/03_critic_review.json` with `"verdict": "APPROVED"` or `"NEEDS_REVISION"` and `"requiredFixes": [...]`. **The Critic must NEVER edit `03_storyboard.json` directly.**

### 4. Multi-Turn Iteration Until `APPROVED`
- If `03_critic_review.json` has `"verdict": "NEEDS_REVISION"`, message Subagent 1 (`send_message`) with the Critic's `requiredFixes` so Subagent 1 updates `03_storyboard.json`, then message Subagent 2 to re-verify until `03_critic_review.json` has `"verdict": "APPROVED"`.
