#!/usr/bin/env python3
"""Scan a Popcat Studio Results/ directory (active folders & .tar.zst archives) and print past topics as JSON."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import tarfile
from pathlib import Path

APP_NAME = "popcat-studio"
IGNORED_DIRS = {"__pycache__", "build", "dist", "export.egg-info", ".venv", ".git"}
ARCHIVE_SUFFIX = ".tar.zst"


def default_app_data_dir() -> Path:
    system = platform.system().lower()
    if system == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    if system == "windows":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME
        return Path.home() / "AppData" / "Local" / APP_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg).expanduser() / APP_NAME
    return Path.home() / ".local" / "share" / APP_NAME


def default_results_dir() -> Path:
    return default_app_data_dir() / "Results"


def _dir_has_episodes(path: Path) -> bool:
    if not path.is_dir():
        return False
    try:
        for child in path.iterdir():
            if child.is_dir() and not child.name.startswith(".") and child.name not in IGNORED_DIRS:
                if any((child / m).exists() for m in ("01_topic.json", "08_youtube_upload.json", "final_video.mp4")):
                    return True
            elif child.is_file() and not child.name.startswith(".") and child.name.endswith(ARCHIVE_SUFFIX):
                return True
    except OSError:
        return False
    return False


def resolve_results_dir(cli_dir: str | None = None) -> Path:
    if cli_dir:
        return Path(cli_dir).expanduser().resolve()
    env_dir = os.environ.get("POPCAT_RESULTS_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()

    app_results = default_results_dir()
    if _dir_has_episodes(app_results):
        return app_results

    candidates = [
        Path.cwd() / "Results",
        Path(__file__).resolve().parents[1] / "Results",
        Path(__file__).resolve().parents[2] / "Results",
    ]
    for candidate in candidates:
        if _dir_has_episodes(candidate):
            return candidate
    return app_results


def _title_from_slug(slug: str) -> str:
    stem = slug[11:] if len(slug) > 11 and slug[4] == "-" and slug[7] == "-" and slug[10] in ("_", "-") else slug
    return stem.replace("_", " ").replace("-", " ").title() or slug


def _read_topic_from_archive(archive_path: Path, slug: str) -> dict | None:
    """Fast best-effort read of <slug>/01_topic.json from a .tar.zst archive without extracting to disk."""
    target_suffix = "01_topic.json"
    try:
        if importlib.util.find_spec("compression.zstd") is not None:
            from compression import zstd as stdlib_zstd  # type: ignore[import-not-found]

            with stdlib_zstd.open(archive_path, "rb") as zf:
                with tarfile.open(fileobj=zf, mode="r|*") as tar:
                    for member in tar:
                        if member.isfile() and member.name.rstrip("/").endswith(target_suffix):
                            fobj = tar.extractfile(member)
                            if fobj:
                                return json.loads(fobj.read().decode("utf-8"))
        elif importlib.util.find_spec("zstandard") is not None:
            import zstandard as zstd_pkg  # type: ignore[import-not-found]

            dctx = zstd_pkg.ZstdDecompressor()
            with open(archive_path, "rb") as raw_fh:
                with dctx.stream_reader(raw_fh, closefd=False) as zf:
                    with tarfile.open(fileobj=zf, mode="r|*") as tar:
                        for member in tar:
                            if member.isfile() and member.name.rstrip("/").endswith(target_suffix):
                                fobj = tar.extractfile(member)
                                if fobj:
                                    return json.loads(fobj.read().decode("utf-8"))
        elif shutil.which("zstd") and shutil.which("tar"):
            p1 = subprocess.Popen(["zstd", "-dc", "-q", str(archive_path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            p2 = subprocess.Popen(
                ["tar", "-xOf", "-", f"{slug}/01_topic.json"],
                stdin=p1.stdout,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            assert p1.stdout is not None
            p1.stdout.close()
            out, _ = p2.communicate(timeout=5)
            p1.wait(timeout=5)
            if p2.returncode == 0 and out:
                return json.loads(out.decode("utf-8"))
    except Exception:
        return None
    return None


def get_past_topics(results_dir: Path) -> list[dict]:
    if not results_dir.exists():
        return []

    past: list[dict] = []
    seen_slugs: set[str] = set()

    for entry in sorted(results_dir.iterdir()):
        if entry.is_dir() and not entry.name.startswith(".") and entry.name not in IGNORED_DIRS and not entry.name.endswith(".egg-info"):
            topic_file = entry / "01_topic.json"
            if topic_file.exists():
                seen_slugs.add(entry.name)
                try:
                    st = topic_file.stat()
                    text = topic_file.read_text(encoding="utf-8")
                    try:
                        os.utime(topic_file, ns=(st.st_atime_ns, st.st_mtime_ns))
                    except OSError:
                        pass
                    data = json.loads(text)
                    past.append(
                        {
                            "folder": entry.name,
                            "title": data.get("title", entry.name),
                            "coreMechanism": data.get("coreMechanism", ""),
                            "coldOpenHook": data.get("coldOpenHook", ""),
                            "archived": False,
                        }
                    )
                except Exception:
                    past.append({"folder": entry.name, "title": entry.name, "archived": False})
            elif (entry / "01_topic_candidates.json").exists() or (entry / "03_storyboard.json").exists():
                seen_slugs.add(entry.name)
                past.append({"folder": entry.name, "title": entry.name, "archived": False})

    for entry in sorted(results_dir.iterdir()):
        if not (entry.is_file() and not entry.name.startswith(".") and entry.name.endswith(ARCHIVE_SUFFIX)):
            continue
        slug = entry.name[: -len(ARCHIVE_SUFFIX)]
        if slug in seen_slugs:
            continue
        seen_slugs.add(slug)
        data = _read_topic_from_archive(entry, slug)
        if data:
            past.append(
                {
                    "folder": slug,
                    "title": data.get("title", _title_from_slug(slug)),
                    "coreMechanism": data.get("coreMechanism", ""),
                    "coldOpenHook": data.get("coldOpenHook", ""),
                    "archived": True,
                }
            )
        else:
            past.append({"folder": slug, "title": _title_from_slug(slug), "archived": True})

    past.sort(key=lambda item: item["folder"])
    return past


def main() -> None:
    parser = argparse.ArgumentParser(description="List previously produced Popcat Studio topics.")
    parser.add_argument(
        "--results-dir",
        default=None,
        help="Path to the Results/ directory (defaults to $POPCAT_RESULTS_DIR or OS app data directory).",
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
