#!/usr/bin/env python3
"""Strict canonical JSON schema validator for Popcat YouTube Studio steps.

Enforces ONE canonical key convention per step so models MUST follow the schema
rather than inventing ad-hoc field names (`case`, `verifiedFacts`, `scenes`,
`actorId` vs `id`, nested `position`, etc.) or hand-patching downstream outputs.

Usage:
    python3 <skill_dir>/validate_step_output.py \
      --step 01 --episode-dir <workspace>/Results/<video_id>
"""

import argparse
import json
import re
import sys
from pathlib import Path

VALID_BGM_MOODS = {"playful_mischief", "curious_wonder", "tense_unraveling"}
VALID_EMOTIONAL_TRIGGERS = {"curiosity", "awe", "surprise", "humor", "mild_outrage"}
VALID_PHASES = {"cold_open", "bob_parable", "real_world_reveal", "snap_payoff"}
VALID_ACCESSORIES = {
    "none",
    "hardhat",
    "visor",
    "glasses",
    "goggles",
    "crown",
    "blindfold",
    "sweat",
}


def check_exact_keys(
    obj: object,
    path: str,
    required: set[str],
    optional: set[str] | None = None,
    errors: list[str] | None = None,
) -> bool:
    assert errors is not None
    if not isinstance(obj, dict):
        errors.append(f"{path}: expected JSON object (dict), got {type(obj).__name__}.")
        return False
    allowed = required | (optional or set())
    actual = set(obj.keys())
    missing = sorted(required - actual)
    extra = sorted(actual - allowed)
    if missing:
        errors.append(f"{path}: missing required canonical key(s): {missing}.")
    if extra:
        errors.append(
            f"{path}: forbidden non-canonical key(s): {extra}. Allowed keys: {sorted(allowed)}."
        )
    return not missing and not extra


def require_nonempty_str(obj: dict, key: str, path: str, errors: list[str]) -> str:
    val = obj.get(key)
    if not isinstance(val, str) or not val.strip():
        errors.append(f"{path}.{key}: must be a non-empty string.")
        return ""
    return val.strip()


def validate_step_01(episode_dir: Path) -> list[str]:
    errors: list[str] = []
    f = episode_dir / "01_topic.json"
    if not f.exists():
        return [f"Missing {f}"]
    data = json.loads(f.read_text(encoding="utf-8"))

    required = {
        "videoSlug",
        "title",
        "titleOptions",
        "domain",
        "bgmMood",
        "inspirationSeed",
        "coreMechanism",
        "coldOpenHook",
        "cast",
        "roughVideoOutline",
        "whyItWins",
        "runnerUpSummary",
    }
    if not check_exact_keys(
        data,
        "01_topic.json",
        required,
        {"emotionalTrigger", "viewerReactionTarget"},
        errors,
    ):
        return errors

    if "emotionalTrigger" in data and data.get("emotionalTrigger") not in VALID_EMOTIONAL_TRIGGERS:
        errors.append(
            f"01_topic.json.emotionalTrigger must be one of {sorted(VALID_EMOTIONAL_TRIGGERS)}, got {data.get('emotionalTrigger')!r}."
        )
    if "viewerReactionTarget" in data:
        require_nonempty_str(data, "viewerReactionTarget", "01_topic.json", errors)

    slug = require_nonempty_str(data, "videoSlug", "01_topic.json", errors)
    if slug and slug != episode_dir.name:
        errors.append(
            f"01_topic.json.videoSlug ('{slug}') must match folder name ('{episode_dir.name}')."
        )

    title = require_nonempty_str(data, "title", "01_topic.json", errors)
    if len(title) > 55:
        errors.append(f"01_topic.json.title exceeds 55 chars ({len(title)}): '{title}'.")

    opts = data.get("titleOptions")
    if not isinstance(opts, list) or not opts or not all(isinstance(x, str) and x.strip() for x in opts):
        errors.append("01_topic.json.titleOptions: must be a non-empty list of strings.")

    for k in ("domain", "inspirationSeed", "coreMechanism", "coldOpenHook", "whyItWins"):
        require_nonempty_str(data, k, "01_topic.json", errors)

    if data.get("bgmMood") not in VALID_BGM_MOODS:
        errors.append(
            f"01_topic.json.bgmMood must be one of {sorted(VALID_BGM_MOODS)}, got {data.get('bgmMood')!r}."
        )

    cast = data.get("cast")
    if not isinstance(cast, list) or not cast or not all(isinstance(c, str) and c.strip() for c in cast):
        errors.append("01_topic.json.cast: must be a non-empty list of character name strings (e.g. ['Bob', 'David']).")
    elif cast[0] != "Bob":
        errors.append("01_topic.json.cast[0] must be 'Bob'.")

    outline = data.get("roughVideoOutline")
    if check_exact_keys(
        outline,
        "01_topic.json.roughVideoOutline",
        {"realWorldOpening", "bobsWorldAndVisualBreakdown", "unspoiledRealWorldKicker"},
        {"loopBridgeIdea"},
        errors,
    ):
        for k in ("realWorldOpening", "bobsWorldAndVisualBreakdown", "unspoiledRealWorldKicker"):
            require_nonempty_str(outline, k, "01_topic.json.roughVideoOutline", errors)
        if "loopBridgeIdea" in outline:
            require_nonempty_str(outline, "loopBridgeIdea", "01_topic.json.roughVideoOutline", errors)

    runners = data.get("runnerUpSummary")
    if not isinstance(runners, list) or len(runners) != 4 or not all(isinstance(r, str) and r.strip() for r in runners):
        errors.append("01_topic.json.runnerUpSummary: must be a list of 4 runner-up strings (#2..#5).")

    return errors


def validate_step_02(episode_dir: Path) -> list[str]:
    errors: list[str] = []
    f = episode_dir / "02_research_and_ideation.json"
    if not f.exists():
        return [f"Missing {f}"]
    data = json.loads(f.read_text(encoding="utf-8"))

    check_exact_keys(
        data,
        "02_research_and_ideation.json",
        {"verifiedMechanism", "bobToRealityMapping", "castAndSetting", "sceneBySceneDraft"},
        {"loopBridge", "emotionalArc"},
        errors,
    )

    if "emotionalArc" in data:
        ea = data.get("emotionalArc")
        if check_exact_keys(
            ea,
            "02_research_and_ideation.json.emotionalArc",
            {"primaryTrigger", "openingSpike", "midStoryTurn", "payoffSpike"},
            set(),
            errors,
        ):
            if ea.get("primaryTrigger") not in VALID_EMOTIONAL_TRIGGERS:
                errors.append(
                    f"02_research_and_ideation.json.emotionalArc.primaryTrigger must be one of {sorted(VALID_EMOTIONAL_TRIGGERS)}, got {ea.get('primaryTrigger')!r}."
                )
            for k in ("openingSpike", "midStoryTurn", "payoffSpike"):
                require_nonempty_str(ea, k, "02_research_and_ideation.json.emotionalArc", errors)

    if "loopBridge" in data:
        lb = data.get("loopBridge")
        if check_exact_keys(
            lb,
            "02_research_and_ideation.json.loopBridge",
            {"closingLine", "openingLine", "combinedSentence"},
            set(),
            errors,
        ):
            for k in ("closingLine", "openingLine", "combinedSentence"):
                require_nonempty_str(lb, k, "02_research_and_ideation.json.loopBridge", errors)

    vm = data.get("verifiedMechanism")
    if check_exact_keys(
        vm,
        "verifiedMechanism",
        {"name", "summary", "step01Corrections", "sourcesAndFacts"},
        set(),
        errors,
    ):
        require_nonempty_str(vm, "name", "verifiedMechanism", errors)
        require_nonempty_str(vm, "summary", "verifiedMechanism", errors)
        require_nonempty_str(vm, "step01Corrections", "verifiedMechanism", errors)
        sf = vm.get("sourcesAndFacts")
        if not isinstance(sf, list) or len(sf) < 3:
            errors.append(
                "verifiedMechanism.sourcesAndFacts: must be a list of at least 3 {topic, detail, source} objects."
            )
        else:
            for idx, item in enumerate(sf):
                p = f"verifiedMechanism.sourcesAndFacts[{idx}]"
                if check_exact_keys(item, p, {"topic", "detail", "source"}, set(), errors):
                    require_nonempty_str(item, "topic", p, errors)
                    require_nonempty_str(item, "detail", p, errors)
                    require_nonempty_str(item, "source", p, errors)

    mapping = data.get("bobToRealityMapping")
    if not isinstance(mapping, list) or not mapping:
        errors.append("bobToRealityMapping: must be a non-empty list.")
    else:
        for idx, m in enumerate(mapping):
            p = f"bobToRealityMapping[{idx}]"
            if check_exact_keys(m, p, {"step", "realWorldFact", "bobParableEquivalent"}, set(), errors):
                if not isinstance(m.get("step"), int):
                    errors.append(f"{p}.step: must be an integer.")
                require_nonempty_str(m, "realWorldFact", p, errors)
                require_nonempty_str(m, "bobParableEquivalent", p, errors)

    cs = data.get("castAndSetting")
    if check_exact_keys(cs, "castAndSetting", {"setting", "cast"}, set(), errors):
        require_nonempty_str(cs, "setting", "castAndSetting", errors)
        cast = cs.get("cast")
        if not isinstance(cast, list) or not cast:
            errors.append("castAndSetting.cast: must be a non-empty list.")
        else:
            for idx, c in enumerate(cast):
                p = f"castAndSetting.cast[{idx}]"
                if check_exact_keys(
                    c, p, {"id", "name", "role", "badgeText", "suggestedAccessory"}, set(), errors
                ):
                    for k in ("id", "name", "role", "badgeText", "suggestedAccessory"):
                        require_nonempty_str(c, k, p, errors)
                    if c.get("suggestedAccessory") not in VALID_ACCESSORIES:
                        errors.append(
                            f"{p}.suggestedAccessory must be in {sorted(VALID_ACCESSORIES)}."
                        )

    scenes = data.get("sceneBySceneDraft")
    if not isinstance(scenes, list) or not (6 <= len(scenes) <= 8):
        errors.append(
            f"sceneBySceneDraft: must be a list of 6..8 scenes (got {len(scenes) if isinstance(scenes, list) else type(scenes).__name__})."
        )
    else:
        for idx, sc in enumerate(scenes):
            p = f"sceneBySceneDraft[{idx}]"
            if check_exact_keys(
                sc,
                p,
                {
                    "sceneIndex",
                    "phase",
                    "narrativeGoal",
                    "draftSpokenText",
                    "stageFlow",
                    "visualConcept",
                },
                set(),
                errors,
            ):
                if sc.get("sceneIndex") != idx:
                    errors.append(f"{p}.sceneIndex must equal {idx} (got {sc.get('sceneIndex')!r}).")
                if sc.get("phase") not in VALID_PHASES:
                    errors.append(f"{p}.phase must be one of {sorted(VALID_PHASES)}.")
                for k in ("narrativeGoal", "draftSpokenText", "stageFlow"):
                    require_nonempty_str(sc, k, p, errors)
                vc = sc.get("visualConcept")
                if vc is not None and not isinstance(vc, str):
                    errors.append(f"{p}.visualConcept must be string or null.")

    return errors


def validate_step_03(episode_dir: Path) -> list[str]:
    errors: list[str] = []
    f = episode_dir / "03_storyboard.json"
    if not f.exists():
        return [f"Missing {f}"]
    data = json.loads(f.read_text(encoding="utf-8"))

    check_exact_keys(
        data,
        "03_storyboard.json",
        {"videoSlug", "title", "estimatedDurationSec", "bgmMood", "cast", "beats"},
        {"seamlessLoop", "loopBridge", "emotionalTrigger"},
        errors,
    )

    if "emotionalTrigger" in data and data.get("emotionalTrigger") not in VALID_EMOTIONAL_TRIGGERS:
        errors.append(
            f"03_storyboard.json.emotionalTrigger must be one of {sorted(VALID_EMOTIONAL_TRIGGERS)}, got {data.get('emotionalTrigger')!r}."
        )

    if "seamlessLoop" in data and not isinstance(data.get("seamlessLoop"), bool):
        errors.append("03_storyboard.json.seamlessLoop must be a boolean.")

    loop_bridge = data.get("loopBridge")
    if loop_bridge is not None:
        if check_exact_keys(
            loop_bridge,
            "03_storyboard.json.loopBridge",
            {"closingLine", "openingLine", "combinedSentence"},
            set(),
            errors,
        ):
            for k in ("closingLine", "openingLine", "combinedSentence"):
                require_nonempty_str(loop_bridge, k, "03_storyboard.json.loopBridge", errors)

    slug = require_nonempty_str(data, "videoSlug", "03_storyboard.json", errors)
    if slug and slug != episode_dir.name:
        errors.append(
            f"03_storyboard.json.videoSlug ('{slug}') must match folder name ('{episode_dir.name}')."
        )
    title = require_nonempty_str(data, "title", "03_storyboard.json", errors)
    if len(title) > 55:
        errors.append(f"03_storyboard.json.title exceeds 55 chars ({len(title)}).")
    if not isinstance(data.get("estimatedDurationSec"), (int, float)):
        errors.append("03_storyboard.json.estimatedDurationSec must be numeric.")
    if data.get("bgmMood") not in VALID_BGM_MOODS:
        errors.append(f"03_storyboard.json.bgmMood must be one of {sorted(VALID_BGM_MOODS)}.")

    cast = data.get("cast")
    if not isinstance(cast, list) or not cast:
        errors.append("03_storyboard.json.cast must be a non-empty list.")
    else:
        for idx, c in enumerate(cast):
            p = f"cast[{idx}]"
            if check_exact_keys(
                c, p, {"id", "name", "defaultAccessory", "defaultBadge"}, {"badgeColor"}, errors
            ):
                for k in ("id", "name", "defaultAccessory", "defaultBadge"):
                    require_nonempty_str(c, k, p, errors)
                if c.get("defaultAccessory") not in VALID_ACCESSORIES:
                    errors.append(f"{p}.defaultAccessory must be in {sorted(VALID_ACCESSORIES)}.")

    beats = data.get("beats")
    if not isinstance(beats, list) or not (6 <= len(beats) <= 8):
        errors.append("03_storyboard.json.beats must contain 6..8 beats.")
        return errors

    for b_idx, beat in enumerate(beats):
        bp = f"beats[{b_idx}]"
        if not check_exact_keys(
            beat,
            bp,
            {
                "index",
                "id",
                "phase",
                "headerTitle",
                "headerChip",
                "accentColor",
                "tts",
                "phrases",
                "stageTimeline",
            },
            {"voice", "rate", "seedOffset", "emotionalBeat", "ttsInstruct"},
            errors,
        ):
            continue
        if "emotionalBeat" in beat:
            require_nonempty_str(beat, "emotionalBeat", bp, errors)
        if "ttsInstruct" in beat:
            require_nonempty_str(beat, "ttsInstruct", bp, errors)
        if beat.get("index") != b_idx:
            errors.append(f"{bp}.index must equal {b_idx}.")
        require_nonempty_str(beat, "id", bp, errors)
        if beat.get("phase") not in VALID_PHASES:
            errors.append(f"{bp}.phase must be one of {sorted(VALID_PHASES)}.")
        if not isinstance(beat.get("headerTitle"), str):
            errors.append(f"{bp}.headerTitle must be a string.")
        require_nonempty_str(beat, "headerChip", bp, errors)
        require_nonempty_str(beat, "accentColor", bp, errors)

        tts = require_nonempty_str(beat, "tts", bp, errors)
        if re.search(r"[\$%/0-9*_#]", tts):
            errors.append(
                f"{bp}.tts contains raw symbols or digits (must be 100% phonetic): {tts!r}"
            )

        phrases = beat.get("phrases")
        if not isinstance(phrases, list) or not phrases:
            errors.append(f"{bp}.phrases must be a non-empty list of token arrays.")
            continue
        for p_idx, ph in enumerate(phrases):
            if not isinstance(ph, list) or not (1 <= len(ph) <= 5) or not all(isinstance(t, str) and t.strip() for t in ph):
                errors.append(f"{bp}.phrases[{p_idx}] must be 1..5 non-empty token strings.")
            else:
                joined = " ".join(ph)
                if len(joined) > 24:
                    errors.append(
                        f"{bp}.phrases[{p_idx}] exceeds 24 chars ({len(joined)}): {joined!r}"
                    )

        tl = beat.get("stageTimeline")
        if not isinstance(tl, list) or not tl:
            errors.append(f"{bp}.stageTimeline must be a non-empty list.")
            continue

        expected_start = 0
        for c_idx, cue in enumerate(tl):
            cp = f"{bp}.stageTimeline[{c_idx}]"
            if not check_exact_keys(
                cue,
                cp,
                {
                    "cueId",
                    "startPhraseIndex",
                    "endPhraseIndex",
                    "header",
                    "stageLayout",
                    "actors",
                    "propsAndVisuals",
                    "diagramModule",
                },
                {"startOffset", "endOffset"},
                errors,
            ):
                continue
            s_p = cue.get("startPhraseIndex")
            e_p = cue.get("endPhraseIndex")
            if not isinstance(s_p, int) or not isinstance(e_p, int) or s_p != expected_start or e_p < s_p:
                errors.append(
                    f"{cp}: non-contiguous phrase window ({s_p}..{e_p}, expected start {expected_start})."
                )
            expected_start = (e_p if isinstance(e_p, int) else expected_start) + 1

            hdr = cue.get("header")
            if check_exact_keys(hdr, f"{cp}.header", {"visible", "title"}, set(), errors):
                if not isinstance(hdr.get("visible"), bool) or not isinstance(hdr.get("title"), str):
                    errors.append(f"{cp}.header: visible must be bool and title must be str.")

            actors = cue.get("actors")
            if not isinstance(actors, list) or not actors:
                errors.append(f"{cp}.actors must be a non-empty list.")
            else:
                for a_idx, act in enumerate(actors):
                    ap = f"{cp}.actors[{a_idx}]"
                    if check_exact_keys(
                        act,
                        ap,
                        {
                            "actorId",
                            "x",
                            "y",
                            "scale",
                            "facing",
                            "speaking",
                            "accessories",
                            "badgeText",
                        },
                        {
                            "badgeSubtext",
                            "badgeColor",
                            "enterFrom",
                            "exitTo",
                            "actionPose",
                            "pawPose",
                            "tiltDeg",
                            "floatAmp",
                            "action",
                        },
                        errors,
                    ):
                        require_nonempty_str(act, "actorId", ap, errors)
                        if act.get("facing") not in {"left", "right"}:
                            errors.append(f"{ap}.facing must be 'left' or 'right'.")
                        if not isinstance(act.get("speaking"), bool):
                            errors.append(f"{ap}.speaking must be boolean.")
                        accs = act.get("accessories")
                        if not isinstance(accs, list) or not all(
                            isinstance(a, str) and a in (VALID_ACCESSORIES - {"none"}) for a in accs
                        ):
                            errors.append(
                                f"{ap}.accessories must be a list of valid accessories (use [] for none, never 'none')."
                            )

        if expected_start != len(phrases):
            errors.append(
                f"{bp}.stageTimeline ended at phrase {expected_start - 1}, expected {len(phrases) - 1}."
            )

    if data.get("seamlessLoop") is True and loop_bridge is None:
        errors.append("03_storyboard.json: seamlessLoop=true requires a canonical loopBridge object.")

    if isinstance(loop_bridge, dict) and beats:
        def _norm_words(text: str) -> str:
            return re.sub(r"[^a-z0-9']+", " ", text.lower()).strip()

        first_tts_norm = _norm_words(str(beats[0].get("tts", "")))
        last_tts_norm = _norm_words(str(beats[-1].get("tts", "")))
        closing_norm = _norm_words(str(loop_bridge.get("closingLine", "")))
        opening_norm = _norm_words(str(loop_bridge.get("openingLine", "")))
        if closing_norm and not last_tts_norm.endswith(closing_norm):
            errors.append(
                "03_storyboard.json.loopBridge.closingLine must match the end of the final beat's tts."
            )
        if opening_norm and not first_tts_norm.startswith(opening_norm):
            errors.append(
                "03_storyboard.json.loopBridge.openingLine must match the start of Beat 0's tts."
            )

    return errors


def validate_step_08(episode_dir: Path) -> list[str]:
    errors: list[str] = []
    f = episode_dir / "08_youtube_upload.json"
    if not f.exists():
        return [f"Missing {f}"]
    raw = f.read_text(encoding="utf-8")
    for idx, ch in enumerate(raw):
        code = ord(ch)
        if ch not in ("\n", "\r") and not (32 <= code <= 126):
            errors.append(f"08_youtube_upload.json contains non-ASCII character at byte {idx}: {ch!r}")
            break

    data = json.loads(raw)
    required = {
        "status",
        "episodeId",
        "channelTitle",
        "channelHandle",
        "title",
        "titleOptions",
        "description",
        "tags",
        "tagsCommaSeparated",
        "defaultVideoTagsCommaSeparated",
        "channelKeywordsCommaSeparated",
        "categoryName",
        "categoryId",
        "madeForKids",
        "alteredContent",
        "language",
        "durationSec",
        "mp4Path",
        "thumbnailPath",
        "chapters",
    }
    check_exact_keys(data, "08_youtube_upload.json", required, set(), errors)
    if data.get("status") != "READY_FOR_MANUAL_UPLOAD":
        errors.append("08_youtube_upload.json.status must equal 'READY_FOR_MANUAL_UPLOAD'.")

    desc = str(data.get("description", ""))
    for bad_tok in ("undefined", "None", "[object Object]", "<", ">"):
        if bad_tok in desc or bad_tok in str(data.get("title", "")):
            errors.append(f"08_youtube_upload.json contains forbidden placeholder/character {bad_tok!r}.")
    if "CHAPTERS\n00:00 " not in desc:
        errors.append("08_youtube_upload.json.description is missing formatted CHAPTERS starting at 00:00.")
    if "REAL-WORLD REFERENCES\n- " not in desc:
        errors.append("08_youtube_upload.json.description is missing populated REAL-WORLD REFERENCES bullets.")

    chapters = data.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        errors.append("08_youtube_upload.json.chapters must be a non-empty list.")
    else:
        for idx, ch in enumerate(chapters):
            check_exact_keys(
                ch,
                f"08_youtube_upload.json.chapters[{idx}]",
                {"phase", "timestamp", "startSec", "headerTitle"},
                set(),
                errors,
            )

    return errors


VALIDATORS = {
    "01": validate_step_01,
    "02": validate_step_02,
    "03": validate_step_03,
    "08": validate_step_08,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate canonical JSON schemas for Popcat YouTube Studio.")
    parser.add_argument("--step", required=True, choices=["01", "02", "03", "08", "all"])
    parser.add_argument("--episode-dir", required=True)
    args = parser.parse_args()

    episode_dir = Path(args.episode_dir).resolve()
    steps = ["01", "02", "03", "08"] if args.step == "all" else [args.step]
    all_errors: list[str] = []
    for st in steps:
        errs = VALIDATORS[st](episode_dir)
        for e in errs:
            all_errors.append(f"[Step {st}] {e}")

    if all_errors:
        print("SCHEMA VALIDATION FAILED:", file=sys.stderr)
        for e in all_errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)

    print(f"SCHEMA VALIDATION PASS ({', '.join(steps)}) -> {episode_dir.name}")


if __name__ == "__main__":
    main()
