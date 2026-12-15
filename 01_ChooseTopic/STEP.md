---
step: 01_ChooseTopic
name: Choose Topic & Story Outline
description: Discover, outline, critique, and rank 5 fresh video concepts using a two-subagent Proposer -> Critic workflow seeded by live web/news search.
---

# Step 01: Choose Topic (`01_ChooseTopic`)

## Purpose
Select a genuinely fascinating topic and lock its rough **Bob the Popcat** video outline before deep research begins.

We never reject a topic because of its category—science, physics, biology, psychology, illusions, everyday mysteries, engineering, tech, software, economics, history, bizarre laws, or clever loopholes are all fair game **as long as the topic triggers an immediate visceral reaction (`curiosity`, `awe`, `surprise`, `humor`, or `mild_outrage`) and searchable viewer interest rather than passively delivering information**. We reject topics that feel like dry textbook trivia OR pure surface-level anecdotes with no underlying mechanism for Bob to unpack.

---

## Folder Structure
- `STEP.md` — Orchestration instructions for the main `agy` agent.
- `list_past_topics.py` — Utility script that scans the resolved `Results/` app data directory (both active episode folders and `.tar.zst` archives) and returns previously completed topics to prevent duplicates.
- `prompts/proposer.md` — Prompt template for **Subagent 1 (Topic & Outline Proposer)**.
- `prompts/critic.md` — Prompt template for **Subagent 2 (Topic Critic & Ranker)**.

---

## Orchestration Workflow (Main Agent)

### 1. Gather Past Topics
Run `python3 <skill_dir>/01_ChooseTopic/list_past_topics.py` to get both the resolved `resultsDir` (OS app data directory by default) and the list of already-completed videos (including archived `.tar.zst` episodes) so the subagents do not repeat past ideas.

### 2. Launch Subagent 1 — Topic & Outline Proposer
Invoke a subagent (`invoke_subagent`) with the instructions from [`prompts/proposer.md`](./prompts/proposer.md), injecting the list of past topics.
- **What Subagent 1 does**:
  1. **Phase 1A (Mandatory First Searches — Today's / This Week's News & Headlines)**: Its **very first 2–3 `search_web` calls MUST query today's or this week's actual news and headlines** (e.g., today's top/weird news, recent business/finance/tech/science/world headlines from the current week/month) to gather fresh, non-repetitive entropy seeds. Do NOT let it skip straight to searching generic `"paradoxes / loopholes"` on its first search!
  2. **Phase 1B (Follow-Up Exploration — Search Anything It Decides)**: **After** reading today's/this week's news headlines, the Proposer is completely free to search for **anything it decides**—whether digging deeper into a mechanism sparked by a news headline, exploring a fascinating historical/financial/scientific angle, or verifying an independent idea.
  3. Brainstorms **5 distinct topic options** that do not duplicate past videos, and for each option builds a **rough video outline** (`~60–85s` target) showing how the video hooks the viewer with the real-world absurdity/phenomenon first, glides naturally into **Bob the Popcat's** simple everyday world to unpack *how/why* it works, and lands on an unspoiled real-world twist/payoff.

### 3. Launch Subagent 2 — Topic Critic & Ranker
Invoke a second, independent subagent (`invoke_subagent`) with the instructions from [`prompts/critic.md`](./prompts/critic.md), passing it the 5 proposed options from Subagent 1 and the list of past topics.
- **What Subagent 2 does**:
  1. Audits each of the 5 options against our hook and storytelling principles (The gate is this subagent's judgment—no rigid regex rules).
  2. Critiques weak hooks, spoiled punchlines, disguised textbook lectures, or flat "and-then" plots.
  3. Ranks all 5 options from **#1 (Best)** to **#5 (Weakest)** and outputs the final `01_topic.json` payload for the **#1 winning idea** (polishing the hook or outline if needed).

### 4. Save Outputs to `Results/<video_id>/` & Run Schema Validator
Create the episode's folder `<workspace>/Results/<YYYY-MM-DD_slug>/`, save:
- `01_topic_candidates.json` — All 5 candidates from Subagent 1.
- `01_critic_ranking.json` — Full ranking and critiques from Subagent 2.
- `01_topic.json` — The locked #1 winning topic specification for Step 02 and Step 03.

Then immediately validate `01_topic.json` against the strict canonical Step 01 schema:
```bash
python3 <skill_dir>/validate_step_output.py \
  --step 01 --episode-dir <workspace>/Results/<video_id>
```
