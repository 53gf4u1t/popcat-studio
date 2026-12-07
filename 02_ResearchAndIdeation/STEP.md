---
step: 02_ResearchAndIdeation
name: Deep Research & Scene-by-Scene Ideation
description: Conduct deep factual research alongside creative story ideation to evolve the rough topic outline into a verified, detailed scene-by-scene narrative and visual draft ready for Step 03.
---

# Step 02: Research & Ideation (`02_ResearchAndIdeation`)

## Purpose
Take the winning topic and rough outline from `01_topic.json`, conduct deep web research on the real mechanism and historic/real-world examples, and **ideate alongside that research** to produce a rich, accurate, **scene-by-scene script and visual draft** (`02_research_and_ideation.json`) ready to be turned into the final locked storyboard + script in Step 03.

Why combine Research and Ideation?
1. **Research fuels better twists**: Digging into how a loophole, system, or phenomenon *actually* works in the real world uncovers funny details, counter-moves, and ironies that make **Bob the Popcat's** story much sharper than a surface-level guess.
2. **Eliminates fake analogies**: If the rough outline from Step 01 had a logical shortcut or misconception, researching the true rules allows us to adjust Bob's story right away so the simplified parable is 100% structurally faithful to reality.

---

## Folder Structure
- `STEP.md` — Orchestration instructions for the main `agy` agent.
- `prompts/researcher_ideator.md` — Prompt template for **Subagent 1 (Deep Researcher & Scene-by-Scene Ideator)**.
- `prompts/critic.md` — Prompt template for **Subagent 2 (Fact, Parable & Story Gatekeeper)**.

---

## Orchestration Workflow (Main Agent)

### 1. Read Input (`Results/<video_id>/01_topic.json`)
Load the winning topic specification produced by Step 01.

### 2. Launch Subagent 1 — Deep Researcher & Scene-by-Scene Ideator
Invoke a subagent (`invoke_subagent`) with the instructions from [`prompts/researcher_ideator.md`](./prompts/researcher_ideator.md) and the path to `Results/<video_id>/01_topic.json`.
- **What Subagent 1 does**:
  1. Runs targeted web searches to uncover the exact step-by-step mechanics, real numbers, edge cases, and the strongest real-world/historic examples.
  2. Refines and expands **Bob the Popcat's** story using those findings (making sure Bob's everyday story mirrors the real mechanism accurately without textbook jargon).
  3. Writes a **detailed scene-by-scene draft** (`Results/<video_id>/02_research_and_ideation.json`) covering the spoken script draft, Bob & cast actions, when Bob owns the full stage vs. when a single focused visual pops in, and the verified **Real-World Reveal** facts, then passes `python3 <skill_dir>/validate_step_output.py --step 02 --episode-dir <workspace>/Results/<video_id>` (zero custom/renamed keys!).

### 3. Launch Subagent 2 — Fact, Parable & Story Critic (The Quality Gate)
Invoke a second independent subagent (`invoke_subagent`) with the instructions from [`prompts/critic.md`](./prompts/critic.md), passing it `Results/<video_id>/01_topic.json` and `Results/<video_id>/02_research_and_ideation.json`.
- **What Subagent 2 does**:
  1. Verifies factual truth and checks that Bob's story has zero logical holes compared to the real mechanism.
  2. Checks that the scene-by-scene draft stays entertaining, simple, and character-driven (not a disguised Wikipedia lecture, not a persistent slide deck, and no overcrowded multi-card visual concepts).
  3. Writes its structured audit to `Results/<video_id>/02_critic_review.json` with `"verdict": "APPROVED"` or `"NEEDS_REVISION"` and `"requiredFixes": [...]`. **The Critic must NEVER edit `02_research_and_ideation.json` directly.**

### 4. Multi-Turn Iteration Until `APPROVED`
- If `02_critic_review.json` has `"verdict": "NEEDS_REVISION"`, message Subagent 1 (`send_message`) with the Critic's `requiredFixes` so Subagent 1 updates `02_research_and_ideation.json`, then message Subagent 2 to re-verify until `02_critic_review.json` has `"verdict": "APPROVED"`.
