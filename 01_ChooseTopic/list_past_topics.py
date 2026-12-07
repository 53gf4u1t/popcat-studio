#!/usr/bin/env python3
"""Scan a Popcat Studio Results/ directory and print completed episode topics as JSON."""

import argparse
import json
import os
from pathlib import Path

IGNORED_DIRS = {"__pycache__", "build", "dist", "export.egg-info", ".venv"}


def resolve_results_dir(cli_dir: str | None = None) -> Path:
    if cli_dir:
        return Path(cli_dir).expanduser().resolve()
    env_dir = os.environ.get("POPCAT_RESULTS_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    candidates = [
        Path.cwd() / "Results",
        Path(__file__).resolve().parents[1] / "Results",
        Path(__file__).resolve().parents[2] / "Results",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return Path.cwd() / "Results"


def get_past_topics(results_dir: Path) -> list[dict]:
    if not results_dir.exists():
        return []

    past = []
    for entry in sorted(results_dir.iterdir()):
        if (
            not entry.is_dir()
            or entry.name.startswith(".")
            or entry.name in IGNORED_DIRS
            or entry.name.endswith(".egg-info")
        ):
            continue
        topic_file = entry / "01_topic.json"
        if topic_file.exists():
            try:
                data = json.loads(topic_file.read_text(encoding="utf-8"))
                past.append(
                    {
                        "folder": entry.name,
                        "title": data.get("title", entry.name),
                        "coreMechanism": data.get("coreMechanism", ""),
                        "coldOpenHook": data.get("coldOpenHook", ""),
                    }
                )
            except Exception:
                past.append({"folder": entry.name, "title": entry.name})
        elif (entry / "01_topic_candidates.json").exists() or (entry / "03_storyboard.json").exists():
            past.append({"folder": entry.name, "title": entry.name})
    return past


def main() -> None:
    parser = argparse.ArgumentParser(description="List previously produced Popcat Studio topics.")
    parser.add_argument(
        "--results-dir",
        default=None,
        help="Path to the Results/ directory (defaults to $POPCAT_RESULTS_DIR, ./Results, or sibling Results/).",
    )
    args = parser.parse_args()
    results_dir = resolve_results_dir(args.results_dir)
    topics = get_past_topics(results_dir)
    print(
        json.dumps(
            {
                "resultsDir": str(results_dir),
                "completedCount": len(topics),
                "pastTopics": topics,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
