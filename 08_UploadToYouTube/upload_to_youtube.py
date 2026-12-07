import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path


DEFAULT_CATEGORY = "Education"
DEFAULT_CATEGORY_ID = "27"
DEFAULT_CHANNEL_NAME = os.environ.get("POPCAT_CHANNEL_NAME", "Bob the Popcat")
DEFAULT_CHANNEL_HANDLE = os.environ.get("POPCAT_CHANNEL_HANDLE", "@bobthepopcat101")


def build_like_subscribe_cta(channel_name: str, channel_handle: str) -> str:
    handle_part = f" ({channel_handle})" if channel_handle else ""
    return (
        f"If you enjoyed this story, hit Like and Subscribe to {channel_name}{handle_part} "
        "for more animated stories about everyday mysteries, mind-bending science, bizarre loopholes, and how the world really works!"
    )


LIKE_SUBSCRIBE_CTA = build_like_subscribe_cta(DEFAULT_CHANNEL_NAME, DEFAULT_CHANNEL_HANDLE)

DEFAULT_CHANNEL_KEYWORDS = [
    "Bob the Popcat",
    "Popcat",
    "animated stories",
    "educational animation",
    "animated explainer",
    "everyday mysteries",
    "how things work",
    "science explained",
    "mind-bending paradoxes",
    "psychology tricks",
    "bizarre loopholes",
    "weird history",
    "physics explained",
    "storytime animation",
    "curious facts",
    "tech glitches",
]

DEFAULT_VIDEO_TAGS = [
    "Bob the Popcat",
    "Popcat",
    "animated explainer",
    "educational animation",
    "everyday mysteries",
    "how things work",
]

DOMAIN_TAG_BUCKETS: list[tuple[tuple[str, ...], list[str]]] = [
    (
        (
            "physics",
            "aerodynamics",
            "fluid",
            "mechanics",
            "optics",
            "thermodynamics",
            "engineering",
            "gravity",
            "acoustic",
            "chemistry",
        ),
        ["science explained", "physics explained", "counterintuitive science"],
    ),
    (
        (
            "biology",
            "nature",
            "animal",
            "evolution",
            "sensory",
            "taste",
            "food science",
            "human body",
            "medical",
        ),
        ["science explained", "weird nature", "human body facts"],
    ),
    (
        (
            "psychology",
            "cognitive",
            "illusion",
            "perception",
            "behavior",
            "memory",
            "brain",
        ),
        ["psychology explained", "brain tricks", "human behavior"],
    ),
    (
        (
            "software",
            "computer",
            "database",
            "programming",
            "internet",
            "server",
            "algorithm",
            "cyber",
        ),
        ["tech explained", "software bugs", "computer science"],
    ),
    (
        (
            "finance",
            "economic",
            "money",
            "bank",
            "banknote",
            "pricing",
            "market",
            "airline",
            "miles",
            "loophole",
            "arbitrage",
            "auction",
            "game theory",
            "conman",
            "fraud",
        ),
        ["economics explained", "bizarre loopholes", "how money works"],
    ),
    (
        (
            "history",
            "historical",
            "traffic",
            "highway",
            "urban",
            "architecture",
            "invention",
            "design",
        ),
        ["weird history", "design mysteries", "counterintuitive facts"],
    ),
]

UNICODE_ASCII_MAP = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": " - ",
    "\u2015": " - ",
    "\u2026": "...",
    "\u2022": "-",
    "\u00d7": "x",
    "\u2192": "->",
    "\u00a0": " ",
}


def to_pure_ascii(text: str) -> str:
    """Convert smart punctuation to ASCII equivalents and strip all emojis and non-ASCII characters."""
    if not text:
        return ""
    out = str(text)
    for k, v in UNICODE_ASCII_MAP.items():
        out = out.replace(k, v)
    # Decompose accented characters (e.g. é -> e) then drop any remaining non-ASCII / emoji bytes
    out = unicodedata.normalize("NFKD", out)
    out = out.encode("ascii", "ignore").decode("ascii")
    # Clean up multiple spaces on the same line while preserving newlines
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in out.splitlines()]
    return "\n".join(lines).strip()


def clean_tag(tag: str) -> str:
    cleaned = to_pure_ascii(tag)
    cleaned = re.sub(r"[<>\"']+", "", cleaned).strip()
    return cleaned[:45]


def is_clean_search_tag(candidate: str) -> bool:
    if not candidate or len(candidate) < 4 or len(candidate) > 42:
        return False
    # Reject equation fragments, variable subscripts, or full multi-clause sentences
    if re.search(r"[=_^<>]|(\b[A-Za-z]_[A-Za-z0-9]\b)", candidate):
        return False
    words = candidate.split()
    if len(words) > 6:
        return False
    return True


def add_unique_tag(tags_list: list[str], candidate: str) -> None:
    c = clean_tag(candidate)
    if not is_clean_search_tag(c):
        return
    if c.lower() not in {t.lower() for t in tags_list}:
        tags_list.append(c)


def build_tags(
    topic_data: dict,
    research_data: dict,
    clean_title: str = "",
    episode_slug: str = "",
) -> list[str]:
    base_tags = list(DEFAULT_VIDEO_TAGS)

    # 1. Clean topic phrases from episode slug / topic id & title
    raw_slug = str(topic_data.get("id") or episode_slug or "")
    raw_slug = re.sub(r"^\d{4}-\d{2}-\d{2}_", "", raw_slug)
    slug_words = [w for w in re.split(r"[_\-\s]+", to_pure_ascii(raw_slug)) if w]
    if 2 <= len(slug_words) <= 5:
        add_unique_tag(base_tags, " ".join(slug_words).lower())
        if len(slug_words) >= 3 and slug_words[-1].lower() in {
            "paradox",
            "glitch",
            "loophole",
            "mystery",
            "effect",
            "illusion",
            "trick",
        }:
            add_unique_tag(base_tags, " ".join(slug_words[:-1]).lower())

    title_phrase = re.sub(r"[?!.:;]+$", "", to_pure_ascii(clean_title)).strip()
    if 4 <= len(title_phrase) <= 42 and len(title_phrase.split()) <= 8:
        if title_phrase.lower() not in {t.lower() for t in base_tags}:
            base_tags.append(title_phrase.lower())

    # 2. Domain phrases (never split R&D or S&P on bare '&' without spaces)
    domain = to_pure_ascii(str(topic_data.get("domain", "")))
    for part in re.split(r"(?:,|/|\s+&\s+)", domain):
        add_unique_tag(base_tags, part)

    # 3. Clean mechanism name (skip formulas, parenthetical citations, or long prose)
    mech_name = to_pure_ascii(
        str(research_data.get("verifiedMechanism", {}).get("name") or "")
    )
    mech_name = re.sub(r"\([^)]*\b(?:18|19|20)\d{2}\b[^)]*\)", "", mech_name)
    for part in re.split(r"(?:[\(\)/,:;]|\s+-\s+|\s+&\s+)", mech_name):
        if re.search(r"\b(?:18|19|20)\d{2}\b", part):
            continue
        add_unique_tag(base_tags, part)

    # 4. Domain-matched search buckets (only attach tags relevant to THIS episode's subject)
    haystack = " ".join(
        [
            domain,
            clean_title,
            mech_name,
            to_pure_ascii(str(topic_data.get("coreMechanism", ""))),
        ]
    ).lower()
    for keywords, bucket_tags in DOMAIN_TAG_BUCKETS:
        if any(kw in haystack for kw in keywords):
            for bt in bucket_tags:
                add_unique_tag(base_tags, bt)

    final_tags: list[str] = []
    char_budget = 0
    for t in base_tags:
        t_clean = clean_tag(t)
        if not t_clean:
            continue
        cost = len(t_clean) + (3 if " " in t_clean else 1)
        if char_budget + cost > 420:
            break
        final_tags.append(t_clean)
        char_budget += cost
    return final_tags


def build_hashtags(topic_data: dict) -> str:
    tags = ["#BobThePopcat"]
    domain = to_pure_ascii(str(topic_data.get("domain", "")))
    for part in re.split(r"(?:,|/|\s+&\s+)", domain):
        words = [re.sub(r"[^a-zA-Z0-9]", "", w).capitalize() for w in part.strip().split()]
        tag = "".join(words)
        if tag and len(tag) <= 24:
            ht = f"#{tag}"
            if ht not in tags:
                tags.append(ht)
        if len(tags) >= 4:
            break
    tags.append("#Animation")
    return " ".join(tags)


def format_chapter_label(phase: str, header_title: str) -> str:
    clean_header = to_pure_ascii(header_title)
    if clean_header:
        words = clean_header.split()
        formatted = []
        for w in words:
            if w.startswith("$") or w.isdigit():
                formatted.append(w)
            else:
                formatted.append(w[0].upper() + w[1:].lower() if len(w) > 1 else w.upper())
        return " ".join(formatted)
    mapping = {
        "cold_open": "Cold Open",
        "bob_parable": "Bob's Story",
        "real_world_reveal": "The Real-World Reveal",
        "snap_payoff": "The Takeaway",
    }
    return mapping.get(phase, phase.replace("_", " ").title())


def build_viewer_teaser(storyboard_data: dict, topic_data: dict) -> str:
    beats = storyboard_data.get("beats", [])
    parts: list[str] = []
    if len(beats) >= 2:
        b0 = " ".join(" ".join(p) for p in beats[0].get("phrases", [])).strip()
        b1 = " ".join(" ".join(p) for p in beats[1].get("phrases", [])).strip()
        if b0 and b1:
            parts.append(to_pure_ascii(f"{b0} {b1}"))
    elif topic_data.get("coldOpenHook"):
        parts.append(to_pure_ascii(str(topic_data.get("coldOpenHook", ""))))

    # Add the 1-2 sentence real-world search summary so YouTube Search indexes high-value keywords
    reveal_beats = [b for b in beats if str(b.get("phase", "")) == "real_world_reveal"]
    if reveal_beats:
        rev_text = " ".join(" ".join(p) for p in reveal_beats[0].get("phrases", [])).strip()
        if rev_text:
            parts.append(to_pure_ascii(rev_text))
    elif topic_data.get("coreMechanism"):
        parts.append(to_pure_ascii(str(topic_data.get("coreMechanism", ""))))

    if parts:
        return "\n\n".join(parts)
    return to_pure_ascii(str(topic_data.get("title", "")))


def build_alt_titles(primary_title: str, topic_data: dict, research_data: dict) -> list[str]:
    alts: list[str] = [primary_title]
    for opt in topic_data.get("titleOptions", []):
        clean_opt = to_pure_ascii(str(opt))
        if clean_opt and len(clean_opt) <= 58 and clean_opt not in alts:
            alts.append(clean_opt)
    return alts


def build_description(
    topic_data: dict,
    research_data: dict,
    storyboard_data: dict,
    release_data: dict,
) -> str:
    lines: list[str] = []

    teaser = build_viewer_teaser(storyboard_data, topic_data)
    if teaser:
        lines.append(teaser)
        lines.append("")

    lines.append(LIKE_SUBSCRIBE_CTA)
    lines.append("")

    chapters = release_data.get("chapters", [])
    if chapters:
        lines.append("CHAPTERS")
        seen_ts: set[str] = set()
        for idx, ch in enumerate(chapters):
            ts = "00:00" if idx == 0 else to_pure_ascii(str(ch.get("timestamp", "00:00")))
            if ts in seen_ts:
                continue
            seen_ts.add(ts)
            label = format_chapter_label(
                str(ch.get("phase", "")),
                str(ch.get("headerTitle", "")),
            )
            lines.append(f"{ts} {label}")
        lines.append("")

    vm = research_data.get("verifiedMechanism")
    if not isinstance(vm, dict) or not str(vm.get("name", "")).strip():
        raise ValueError(
            "SCHEMA VIOLATION in 02_research_and_ideation.json: "
            "'verifiedMechanism.name' must be a non-empty string."
        )
    sources = vm.get("sourcesAndFacts")
    if not isinstance(sources, list) or len(sources) < 3:
        raise ValueError(
            "SCHEMA VIOLATION in 02_research_and_ideation.json: "
            "'verifiedMechanism.sourcesAndFacts' must be a list of >= 3 "
            "{'topic', 'detail', 'source'} objects."
        )

    lines.append("REAL-WORLD REFERENCES")
    for idx, s in enumerate(sources[:4]):
        if not isinstance(s, dict) or set(s.keys()) != {"topic", "detail", "source"}:
            raise ValueError(
                f"SCHEMA VIOLATION in 02_research_and_ideation.json "
                f"verifiedMechanism.sourcesAndFacts[{idx}]: expected exact keys "
                f"{{'topic', 'detail', 'source'}}, got {sorted(s.keys()) if isinstance(s, dict) else type(s).__name__}."
            )
        topic_val = to_pure_ascii(str(s["topic"]))
        detail_val = to_pure_ascii(str(s["detail"]))
        src_val = to_pure_ascii(str(s["source"]))
        if not (topic_val and detail_val and src_val):
            raise ValueError(
                f"SCHEMA VIOLATION in verifiedMechanism.sourcesAndFacts[{idx}]: "
                f"'topic', 'detail', and 'source' must all be non-empty strings."
            )
        if len(detail_val) > 200 and ". " in detail_val:
            detail_val = detail_val.split(". ", 1)[0].rstrip(".") + "."
        if len(topic_val) <= 75 and topic_val.lower() not in detail_val.lower():
            bullet = f"{topic_val}: {detail_val}"
        else:
            bullet = detail_val
        if len(src_val) <= 80 and src_val.lower() not in bullet.lower():
            bullet = f"{bullet} ({src_val})"
        lines.append(f"- {bullet}")
    lines.append("")

    lines.append(build_hashtags(topic_data))
    desc = to_pure_ascii("\n".join(lines))
    desc = desc.replace("<", "").replace(">", "")
    while len(desc.encode("ascii")) > 4600:
        desc = desc[:-100].rsplit("\n", 1)[0]
    return desc


def main():
    parser = argparse.ArgumentParser(
        description="Step 08: Prepare pure-ASCII YouTube Studio upload metadata (08_youtube_upload.json) for manual export via `uv run export` in Results/."
    )
    parser.add_argument(
        "--episode-dir",
        required=True,
        help="Path to Results/<video_id> containing final_video.mp4 and episode JSON artifacts.",
    )
    parser.add_argument(
        "--category-id",
        default=DEFAULT_CATEGORY_ID,
        help=f"YouTube categoryId (default: '{DEFAULT_CATEGORY_ID}' for Education).",
    )
    parser.add_argument(
        "--channel-name",
        default=DEFAULT_CHANNEL_NAME,
        help=f"Channel display name (default: '{DEFAULT_CHANNEL_NAME}', or $POPCAT_CHANNEL_NAME).",
    )
    parser.add_argument(
        "--channel-handle",
        default=DEFAULT_CHANNEL_HANDLE,
        help=f"Channel handle (default: '{DEFAULT_CHANNEL_HANDLE}', or $POPCAT_CHANNEL_HANDLE).",
    )
    args = parser.parse_args()
    global LIKE_SUBSCRIBE_CTA
    LIKE_SUBSCRIBE_CTA = build_like_subscribe_cta(args.channel_name, args.channel_handle)

    episode_dir = Path(args.episode_dir).resolve()
    mp4_path = episode_dir / "final_video.mp4"
    thumb_path = episode_dir / "thumbnail.png"
    release_path = episode_dir / "07_release_info.json"
    topic_path = episode_dir / "01_topic.json"
    research_path = episode_dir / "02_research_and_ideation.json"
    storyboard_path = episode_dir / "03_storyboard.json"
    upload_json_path = episode_dir / "08_youtube_upload.json"

    if not mp4_path.exists():
        print(f"ERROR: Missing {mp4_path}. Run Step 07 first.", file=sys.stderr)
        sys.exit(1)

    release_data = (
        json.loads(release_path.read_text(encoding="utf-8"))
        if release_path.exists()
        else {}
    )
    if release_data and release_data.get("status") != "PASS":
        print(
            f"ERROR: 07_release_info.json status is '{release_data.get('status')}' (must be 'PASS').",
            file=sys.stderr,
        )
        sys.exit(1)
    dur_sec = float(release_data.get("durationSec", 0.0))
    if dur_sec > 170.0:
        print(
            f"ERROR: Episode duration ({dur_sec:.3f}s) exceeds the strict 2m 50s (170.0s) YouTube Shorts cap.",
            file=sys.stderr,
        )
        sys.exit(1)

    topic_data = (
        json.loads(topic_path.read_text(encoding="utf-8"))
        if topic_path.exists()
        else {}
    )
    research_data = (
        json.loads(research_path.read_text(encoding="utf-8"))
        if research_path.exists()
        else {}
    )
    storyboard_data = (
        json.loads(storyboard_path.read_text(encoding="utf-8"))
        if storyboard_path.exists()
        else {}
    )

    raw_title = (
        release_data.get("title")
        or storyboard_data.get("title")
        or topic_data.get("title")
        or episode_dir.name
    )
    clean_title = to_pure_ascii(re.sub(r"[<>]+", "", str(raw_title)))[:100]
    title_options = build_alt_titles(clean_title, topic_data, research_data)
    description = build_description(
        topic_data, research_data, storyboard_data, release_data
    )
    tags = build_tags(
        topic_data,
        research_data,
        clean_title=clean_title,
        episode_slug=episode_dir.name,
    )
    tags_csv = to_pure_ascii(", ".join(tags))

    record = {
        "status": "READY_FOR_MANUAL_UPLOAD",
        "episodeId": episode_dir.name,
        "channelTitle": to_pure_ascii(args.channel_name),
        "channelHandle": to_pure_ascii(args.channel_handle),
        "title": clean_title,
        "titleOptions": title_options,
        "description": description,
        "tags": tags,
        "tagsCommaSeparated": tags_csv,
        "defaultVideoTagsCommaSeparated": to_pure_ascii(", ".join(DEFAULT_VIDEO_TAGS)),
        "channelKeywordsCommaSeparated": to_pure_ascii(", ".join(DEFAULT_CHANNEL_KEYWORDS)),
        "categoryName": DEFAULT_CATEGORY,
        "categoryId": str(args.category_id),
        "madeForKids": False,
        "alteredContent": False,
        "language": "en-US",
        "durationSec": release_data.get("durationSec"),
        "mp4Path": str(mp4_path),
        "thumbnailPath": str(thumb_path) if thumb_path.exists() else None,
        "chapters": release_data.get("chapters", []),
    }

    for bad_token in ("undefined", "None", "[object Object]"):
        if bad_token in description or bad_token in clean_title:
            print(
                f"ERROR: Generated metadata contains forbidden placeholder '{bad_token}'.",
                file=sys.stderr,
            )
            sys.exit(1)
    if "CHAPTERS\n00:00 " not in description or "REAL-WORLD REFERENCES\n- " not in description:
        print(
            "ERROR: Generated description is missing CHAPTERS or REAL-WORLD REFERENCES bullets.",
            file=sys.stderr,
        )
        sys.exit(1)

    upload_json_path.write_text(
        json.dumps(record, indent=2, ensure_ascii=True), encoding="ascii"
    )

    print(
        f"STEP 08 PASS:\n"
        f"  Title:       {clean_title}\n"
        f"  Video MP4:   {mp4_path}\n"
        f"  Thumbnail:   {thumb_path}\n"
        f"  JSON Record: {upload_json_path}\n"
        f"  Export Tool: cd {episode_dir.parent} && uv run export"
    )


if __name__ == "__main__":
    main()
