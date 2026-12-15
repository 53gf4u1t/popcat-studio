"""Unified `popcat` CLI for humans and AI coding agents.

Subcommands:
    popcat list      List episodes in Results/ (table or --json)
    popcat show      Inspect a single episode or extract a field (supports 'latest')
    popcat status    Show Step 01..08 completion checklist for an episode
    popcat topics    List past episode topics to avoid duplicates
    popcat validate  Run canonical schema validation for Steps 01, 02, 03, or 08
    popcat voice     Run Step 04 voiceover synthesis + 60fps Whisper verification
    popcat preview   Render Step 05 per-scene PNGs or Step 06 continuity stills
    popcat assemble  Run Step 05 episode assembly + TypeScript check
    popcat render    Run Step 07 final 1080x1920 @ 60fps MP4 master render
    popcat pack      Run Step 08 metadata packaging + schema validation
    popcat copy      Copy title, description, tags, mp4 path, or bundle to clipboard
    popcat export    Launch the interactive Catppuccin Mocha TUI
    popcat doctor    Check host toolchain, TTS/Whisper backend, and clipboard readiness
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import __version__

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, rel_path: str):
    script = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _match_episode(episodes: list[dict[str, Any]], query: str) -> dict[str, Any] | None:
    if not episodes:
        return None
    q = query.strip().lower()
    if q in ("latest", "last", "0", "@latest"):
        return episodes[0]
    for ep in episodes:
        if ep["slug"].lower() == q:
            return ep
    for ep in episodes:
        if q in ep["slug"].lower() or q in ep["title"].lower():
            return ep
    return None


def _episode_summary_dict(ep: dict[str, Any]) -> dict[str, Any]:
    return {
        "slug": ep["slug"],
        "date": ep["date"],
        "title": ep["title"],
        "durationSec": ep["durationSec"],
        "status": ep["status"],
        "archived": ep.get("archived", False),
        "archivePath": str(ep["archivePath"]) if ep.get("archived") and ep.get("archivePath") else None,
        "archiveSizeBytes": ep.get("archiveSizeBytes"),
        "hasMp4": ep["hasMp4"],
        "hasThumb": ep["hasThumb"],
        "hasUpload": ep["hasUpload"],
        "asciiClean": ep["asciiClean"],
        "chaptersCount": len(ep["chapters"]),
        "tagsCount": len(ep["tags"]),
        "mp4Path": str(ep["mp4Path"]) if ep["hasMp4"] else None,
        "thumbnailPath": str(ep["thumbPath"]) if ep["hasThumb"] else None,
        "uploadJsonPath": str(ep["uploadPath"]) if ep["hasUpload"] else None,
    }


def cmd_list(args: argparse.Namespace) -> int:
    exp = _load_module("popcat_export_impl", "08_UploadToYouTube/export.py")
    results_dir = exp.resolve_results_dir(args.results_dir)
    episodes = exp.load_episodes(results_dir)

    if args.status != "all":
        want = args.status.lower()
        episodes = [
            e
            for e in episodes
            if (want == "ready" and e["status"] == "Ready")
            or (want == "archived" and e.get("archived", False))
            or (want == "draft" and e["status"] != "Ready" and not e.get("archived", False))
        ]

    if args.limit and args.limit > 0:
        episodes = episodes[: args.limit]

    if args.json:
        print(
            json.dumps(
                {
                    "resultsDir": str(results_dir),
                    "count": len(episodes),
                    "episodes": [_episode_summary_dict(e) for e in episodes],
                },
                indent=2,
            )
        )
        return 0

    from rich.console import Console
    from rich.table import Table

    console = Console()
    if not episodes:
        console.print(f"[#a6adc8]No episodes found in [#89b4fa]{results_dir}[/#89b4fa].[/#a6adc8]")
        return 0

    table = Table(
        title=f"Popcat Studio Episodes ({len(episodes)}) · {results_dir}",
        border_style="#313244",
        header_style="bold #cba6f7",
        title_style="bold #cdd6f4",
    )
    table.add_column("Date", style="#a6adc8", no_wrap=True)
    table.add_column("Slug", style="#fab387")
    table.add_column("Title", style="#cdd6f4")
    table.add_column("Dur", style="#89b4fa", justify="right", no_wrap=True)
    table.add_column("Status", no_wrap=True)

    for ep in episodes:
        st = ep["status"]
        st_color = (
            "#a6e3a1"
            if st == "Ready"
            else "#b4befe"
            if st == "Archived"
            else "#f38ba8"
            if st == "Over Cap"
            else "#f9e2af"
        )
        table.add_row(
            ep["date"],
            ep["slug"],
            ep["title"],
            exp.format_mmss(ep["durationSec"]),
            f"[bold {st_color}]{st}[/bold {st_color}]",
        )
    console.print(table)
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    exp = _load_module("popcat_export_impl", "08_UploadToYouTube/export.py")
    results_dir = exp.resolve_results_dir(args.results_dir)
    episodes = exp.load_episodes(results_dir)
    ep = _match_episode(episodes, args.episode)
    if not ep:
        err = {"error": f"Episode '{args.episode}' not found", "resultsDir": str(results_dir)}
        if args.json:
            print(json.dumps(err, indent=2))
        else:
            print(f"ERROR: Episode '{args.episode}' not found in {results_dir}", file=sys.stderr)
        return 1

    field = args.field
    if field != "all":
        field_map: dict[str, Any] = {
            "title": ep["title"],
            "description": ep["description"],
            "tags": ep["tagsCsv"],
            "chapters": ep["chapters"],
            "paths": {
                "dir": str(ep["dir"]),
                "mp4": str(ep["mp4Path"]) if ep["hasMp4"] else None,
                "thumbnail": str(ep["thumbPath"]) if ep["hasThumb"] else None,
                "uploadJson": str(ep["uploadPath"]) if ep["hasUpload"] else None,
            },
        }
        val = field_map[field]
        if args.json or isinstance(val, (dict, list)):
            print(json.dumps({"slug": ep["slug"], "field": field, "value": val} if args.json else val, indent=2))
        else:
            print(val)
        return 0

    full = {
        **_episode_summary_dict(ep),
        "titleOptions": ep["titleOptions"],
        "channelTitle": ep["channelTitle"],
        "channelHandle": ep["channelHandle"],
        "categoryName": ep["categoryName"],
        "chapters": ep["chapters"],
        "tags": ep["tags"],
        "tagsCommaSeparated": ep["tagsCsv"],
        "description": ep["description"],
    }
    if args.json:
        print(json.dumps(full, indent=2))
        return 0

    from rich.console import Console
    from rich.panel import Panel
    from rich.text import Text

    console = Console()
    body = Text()
    body.append("Title:       ", style="#a6adc8")
    body.append(f"{ep['title']}\n", style="bold #cdd6f4")
    body.append("Slug:        ", style="#a6adc8")
    body.append(f"{ep['slug']}\n", style="#fab387")
    body.append("Status:      ", style="#a6adc8")
    st_col = "#a6e3a1" if ep["status"] == "Ready" else "#b4befe" if ep.get("archived") else "#f9e2af"
    body.append(f"{ep['status']}  ", style=f"bold {st_col}")
    if ep.get("archived"):
        body.append(f"({exp.format_bytes(ep.get('archiveSizeBytes'))} · zstd -19)\n", style="#89b4fa")
        body.append("Archive:     ", style="#a6adc8")
        body.append(f"{ep['archivePath']}\n", style="#89b4fa")
        body.append("\nUnarchive via `popcat export` (press Enter) or `popcat-export --unarchive`.\n", style="#a6adc8")
        console.print(Panel(body, title=f" {ep['slug']} ", border_style="#b4befe"))
        return 0
    body.append(f"({exp.format_mmss(ep['durationSec'])} · {exp.format_size_mb(ep['mp4Path'])})\n", style="#89b4fa")
    body.append("MP4:         ", style="#a6adc8")
    body.append(f"{ep['mp4Path'] if ep['hasMp4'] else 'Missing'}\n", style="#89b4fa")
    body.append("Thumbnail:   ", style="#a6adc8")
    body.append(f"{ep['thumbPath'] if ep['hasThumb'] else 'Missing'}\n", style="#89b4fa")
    body.append("\nTags:        ", style="#a6adc8")
    body.append(f"{ep['tagsCsv'] or '(none)'}\n", style="#94e2d5")
    body.append("\nDescription:\n", style="bold #cba6f7")
    body.append(ep["description"] or "(empty — run `popcat pack`)", style="#cdd6f4")
    console.print(Panel(body, title=f" {ep['slug']} ", border_style="#cba6f7"))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    exp = _load_module("popcat_export_impl", "08_UploadToYouTube/export.py")
    ep_arg = Path(args.episode).expanduser()
    if ep_arg.is_dir():
        ep_dir = ep_arg.resolve()
    else:
        results_dir = exp.resolve_results_dir(args.results_dir)
        ep_dir = results_dir / args.episode
        if not ep_dir.is_dir():
            matched = _match_episode(exp.load_episodes(results_dir), args.episode)
            if matched:
                ep_dir = matched["dir"]

    if not ep_dir.is_dir():
        msg = {"error": f"Episode directory not found for '{args.episode}'"}
        print(json.dumps(msg, indent=2) if args.json else f"ERROR: {msg['error']}", file=sys.stderr if not args.json else sys.stdout)
        return 1

    def _read_json(name: str) -> dict[str, Any]:
        p = ep_dir / name
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    s01 = (ep_dir / "01_topic.json").is_file()
    s02 = (ep_dir / "02_research_and_ideation.json").is_file()
    s02_v = _read_json("02_critic_review.json").get("verdict")
    s03 = (ep_dir / "03_storyboard.json").is_file()
    s03_v = _read_json("03_critic_review.json").get("verdict")
    s04 = (ep_dir / "04_timing.json").is_file() and (ep_dir / "voiceover.wav").is_file()
    s04_st = _read_json("04_verification.json").get("status")
    scenes_dir = ep_dir / "scenes"
    scene_files = sorted(scenes_dir.glob("Scene*.tsx")) if scenes_dir.is_dir() else []
    s05 = len(scene_files) > 0 and (scenes_dir / "index.tsx").is_file()
    s06_v = _read_json("06_continuity_review.json").get("verdict")
    s07_st = _read_json("07_release_info.json").get("status")
    s07 = (ep_dir / "final_video.mp4").is_file() and s07_st == "PASS"
    s08_st = _read_json("08_youtube_upload.json").get("status")
    s08 = s08_st == "READY_FOR_MANUAL_UPLOAD"

    steps = [
        {"step": "01", "name": "ChooseTopic", "done": s01, "detail": "01_topic.json" if s01 else "missing"},
        {"step": "02", "name": "ResearchAndIdeation", "done": s02 and s02_v == "APPROVED", "detail": f"critic={s02_v or 'missing'}"},
        {"step": "03", "name": "ScriptAndStoryboard", "done": s03 and s03_v == "APPROVED", "detail": f"critic={s03_v or 'missing'}"},
        {"step": "04", "name": "VoiceAndTiming", "done": s04 and s04_st == "PASS", "detail": f"verify={s04_st or 'missing'}"},
        {"step": "05", "name": "BuildScenes", "done": s05, "detail": f"{len(scene_files)} scene(s)"},
        {"step": "06", "name": "VisualQA", "done": s06_v == "APPROVED", "detail": f"continuity={s06_v or 'missing'}"},
        {"step": "07", "name": "RenderFinal", "done": s07, "detail": f"release={s07_st or 'missing'}"},
        {"step": "08", "name": "UploadToYouTube", "done": s08, "detail": f"upload={s08_st or 'missing'}"},
    ]
    next_step = next((s["step"] + "_" + s["name"] for s in steps if not s["done"]), "COMPLETE")
    payload = {"episodeDir": str(ep_dir), "slug": ep_dir.name, "nextStep": next_step, "steps": steps}

    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    from rich.console import Console
    from rich.table import Table

    console = Console()
    table = Table(title=f"Pipeline Status · {ep_dir.name}", border_style="#313244", header_style="bold #cba6f7")
    table.add_column("Step", style="#89b4fa", no_wrap=True)
    table.add_column("Stage", style="#cdd6f4")
    table.add_column("State", no_wrap=True)
    table.add_column("Detail", style="#a6adc8")
    for s in steps:
        badge = "[bold #a6e3a1]DONE[/bold #a6e3a1]" if s["done"] else "[bold #f9e2af]PENDING[/bold #f9e2af]"
        table.add_row(s["step"], s["name"], badge, s["detail"])
    console.print(table)
    console.print(f"[#a6adc8]Next step:[/#a6adc8] [bold #cba6f7]{next_step}[/bold #cba6f7]")
    return 0


def cmd_copy(args: argparse.Namespace) -> int:
    exp = _load_module("popcat_export_impl", "08_UploadToYouTube/export.py")
    results_dir = exp.resolve_results_dir(args.results_dir)
    episodes = exp.load_episodes(results_dir)
    ep = _match_episode(episodes, args.episode)
    if not ep:
        msg = f"Episode '{args.episode}' not found in {results_dir}"
        if args.json:
            print(json.dumps({"ok": False, "error": msg}, indent=2))
        else:
            print(f"ERROR: {msg}", file=sys.stderr)
        return 1

    if ep.get("archived"):
        msg = (
            f"Episode '{ep['slug']}' is archived ({ep['archivePath']}). "
            f"Unarchive first via Enter in `popcat export` or `popcat-export --unarchive {ep['slug']}`."
        )
        if args.json:
            print(json.dumps({"ok": False, "archived": True, "error": msg}, indent=2))
        else:
            print(f"ERROR: {msg}", file=sys.stderr)
        return 1

    payload = {
        "title": ep["title"],
        "description": ep["description"],
        "tags": ep["tagsCsv"],
        "mp4": str(ep["mp4Path"]),
        "all": exp.build_all_in_one_payload(ep),
    }[args.field]

    ok, info = exp.copy_to_clipboard(payload)
    if ok:
        exp.touch_folder_access(ep["dir"])
    out = {"ok": ok, "slug": ep["slug"], "field": args.field, "chars": len(payload), "backend": info}
    if args.json:
        print(json.dumps(out, indent=2))
    elif ok:
        print(f"Copied {args.field} ({len(payload)} chars via {info}) for {ep['slug']}")
    else:
        print(f"ERROR: Clipboard copy failed ({info})", file=sys.stderr)
    return 0 if ok else 1


def cmd_export(args: argparse.Namespace) -> int:
    exp = _load_module("popcat_export_impl", "08_UploadToYouTube/export.py")
    results_dir = exp.resolve_results_dir(args.results_dir)
    archive_days = exp.resolve_archive_days(args.archive_days)
    exp.run_tui(results_dir, auto_archive=not args.no_archive, archive_days=archive_days)
    return 0


def cmd_topics(args: argparse.Namespace) -> int:
    mod = _load_module("popcat_topics_impl", "01_ChooseTopic/list_past_topics.py")
    results_dir = mod.resolve_results_dir(args.results_dir)
    topics = mod.get_past_topics(results_dir)
    if args.json:
        print(json.dumps({"resultsDir": str(results_dir), "completedCount": len(topics), "pastTopics": topics}, indent=2))
        return 0
    if not topics:
        print(f"No past topics in {results_dir}")
        return 0
    for t in topics:
        print(f"- {t['folder']}: {t['title']}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    val = _load_module("popcat_validate_impl", "validate_step_output.py")
    ep_dir = Path(args.episode_dir).expanduser().resolve()
    validators = {
        "01": val.validate_step_01,
        "02": val.validate_step_02,
        "03": val.validate_step_03,
        "08": val.validate_step_08,
    }
    errors = validators[args.step](ep_dir)
    ok = len(errors) == 0
    if args.json:
        print(json.dumps({"ok": ok, "step": args.step, "episodeDir": str(ep_dir), "errors": errors}, indent=2))
    elif ok:
        print(f"SCHEMA VALIDATION PASS ({args.step}) -> {ep_dir.name}")
    else:
        print(f"SCHEMA VALIDATION FAIL ({args.step}) -> {ep_dir.name}:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
    return 0 if ok else 1


def cmd_voice(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).expanduser().resolve()
    sb_path = ep_dir / "03_storyboard.json"
    if not sb_path.is_file():
        msg = f"Missing {sb_path}"
        print(json.dumps({"ok": False, "error": msg}, indent=2) if args.json else f"ERROR: {msg}", file=sys.stderr if not args.json else sys.stdout)
        return 1

    step_dir = REPO_ROOT / "04_VoiceAndTiming"
    synth_cmd = [
        "uv", "run", "python", "synthesize_voiceover.py",
        "--storyboard", str(sb_path),
        "--out-dir", str(ep_dir),
        "--engine", args.engine,
    ]
    if args.voice:
        synth_cmd.extend(["--voice", args.voice])
    if args.only_beats:
        synth_cmd.extend(["--only-beats", args.only_beats])
    if args.force:
        synth_cmd.append("--force")
    if args.seamless_loop is True:
        synth_cmd.append("--seamless-loop")
    elif args.seamless_loop is False:
        synth_cmd.append("--no-seamless-loop")

    p1 = subprocess.run(synth_cmd, cwd=str(step_dir), capture_output=args.json, text=True)
    if p1.returncode != 0:
        if args.json:
            print(json.dumps({"ok": False, "stage": "synthesize_voiceover", "stderr": p1.stderr.strip()}, indent=2))
        return p1.returncode

    verify_cmd = ["uv", "run", "python", "verify_timing.py", "--episode-dir", str(ep_dir)]
    p2 = subprocess.run(verify_cmd, cwd=str(step_dir), capture_output=args.json, text=True)
    if args.json:
        ver_path = ep_dir / "04_verification.json"
        ver_data = json.loads(ver_path.read_text(encoding="utf-8")) if ver_path.is_file() else {}
        print(json.dumps({"ok": p2.returncode == 0, "episodeDir": str(ep_dir), "verification": ver_data}, indent=2))
    return p2.returncode


def cmd_preview(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).expanduser().resolve()
    if args.continuity:
        cmd = [sys.executable, str(REPO_ROOT / "06_VisualQA" / "render_continuity_strip.py"), "--episode-dir", str(ep_dir)]
        out_dir = ep_dir / "qa" / "episode_continuity"
    elif args.scene is not None:
        cmd = [
            sys.executable,
            str(REPO_ROOT / "05_BuildScenes" / "render_scene_frames.py"),
            "--episode-dir", str(ep_dir),
            "--scene-index", str(args.scene),
        ]
        if args.extra_frames:
            cmd.extend(["--extra-frames", args.extra_frames])
        out_dir = ep_dir / "qa" / f"scene_{args.scene:02d}"
    else:
        msg = "Pass either --scene <N> (Step 05) or --continuity (Step 06)."
        print(json.dumps({"ok": False, "error": msg}, indent=2) if args.json else f"ERROR: {msg}", file=sys.stderr if not args.json else sys.stdout)
        return 1

    proc = subprocess.run(cmd, capture_output=args.json, text=True)
    if args.json:
        pngs = sorted(str(p) for p in out_dir.glob("*.png")) if out_dir.is_dir() else []
        print(json.dumps({"ok": proc.returncode == 0, "outDir": str(out_dir), "frames": pngs, "stderr": proc.stderr.strip() or None}, indent=2))
    return proc.returncode


def cmd_assemble(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).expanduser().resolve()
    cmd = [sys.executable, str(REPO_ROOT / "05_BuildScenes" / "assemble_episode.py"), "--episode-dir", str(ep_dir)]
    proc = subprocess.run(cmd, capture_output=args.json, text=True)
    if args.json:
        print(json.dumps({"ok": proc.returncode == 0, "episodeDir": str(ep_dir), "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip() or None}, indent=2))
    return proc.returncode


def cmd_render(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).expanduser().resolve()
    cmd = [sys.executable, str(REPO_ROOT / "07_RenderFinal" / "render_final.py"), "--episode-dir", str(ep_dir)]
    if args.outro_sec is not None:
        cmd.extend(["--outro-sec", str(args.outro_sec)])
    if args.seamless_loop is True:
        cmd.append("--seamless-loop")
    elif args.seamless_loop is False:
        cmd.append("--no-seamless-loop")
    proc = subprocess.run(cmd, capture_output=args.json, text=True)
    if args.json:
        rel_path = ep_dir / "07_release_info.json"
        rel_data = json.loads(rel_path.read_text(encoding="utf-8")) if rel_path.is_file() else {}
        print(json.dumps({"ok": proc.returncode == 0, "episodeDir": str(ep_dir), "releaseInfo": rel_data, "stderr": proc.stderr.strip() or None}, indent=2))
    return proc.returncode


def cmd_pack(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir).expanduser().resolve()
    cmd = [sys.executable, str(REPO_ROOT / "08_UploadToYouTube" / "upload_to_youtube.py"), "--episode-dir", str(ep_dir)]
    if args.channel_name:
        cmd.extend(["--channel-name", args.channel_name])
    if args.channel_handle is not None:
        cmd.extend(["--channel-handle", args.channel_handle])
    p1 = subprocess.run(cmd, capture_output=args.json, text=True)
    if p1.returncode != 0:
        if args.json:
            print(json.dumps({"ok": False, "stage": "upload_to_youtube", "stderr": p1.stderr.strip()}, indent=2))
        return p1.returncode

    val = _load_module("popcat_validate_impl", "validate_step_output.py")
    errors = val.validate_step_08(ep_dir)
    ok = len(errors) == 0
    if args.json:
        print(
            json.dumps(
                {
                    "ok": ok,
                    "episodeDir": str(ep_dir),
                    "uploadJson": str(ep_dir / "08_youtube_upload.json"),
                    "errors": errors,
                },
                indent=2,
            )
        )
    elif ok:
        print(f"SCHEMA VALIDATION PASS (08) -> {ep_dir.name}")
    else:
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
    return 0 if ok else 1


def cmd_doctor(args: argparse.Namespace) -> int:
    exp = _load_module("popcat_export_impl", "08_UploadToYouTube/export.py")
    is_apple_silicon = sys.platform == "darwin" and platform.machine().lower() in ("arm64", "aarch64")
    tools = {name: shutil.which(name) for name in ("python3", "uv", "bun", "ffmpeg", "ffprobe")}
    clip = exp.detect_clipboard_backend()
    archive_backend = exp.detect_archive_backend()
    remotion_deps = (REPO_ROOT / "05_BuildScenes" / "node_modules").is_dir()
    voice_venv = (REPO_ROOT / "04_VoiceAndTiming" / ".venv").is_dir()
    results_dir = exp.resolve_results_dir(args.results_dir)

    report = {
        "version": __version__,
        "platform": f"{platform.system()} {platform.machine()}",
        "skillDir": str(REPO_ROOT),
        "resultsDir": str(results_dir),
        "defaultResultsDir": str(exp.default_results_dir()),
        "ttsBackend": (
            "qwen3-mlx (Qwen3-TTS 1.7B CustomVoice, Apple Silicon)"
            if is_apple_silicon
            else "qwen3-torch (Qwen3-TTS 1.7B CustomVoice, CUDA/CPU; edge-tts fallback)"
        ),
        "clipboard": clip[0] if clip else None,
        "archiveBackend": archive_backend,
        "tools": {k: bool(v) for k, v in tools.items()},
        "toolPaths": tools,
        "environments": {
            "04_VoiceAndTiming_venv": voice_venv,
            "05_BuildScenes_node_modules": remotion_deps,
        },
        "ready": all(bool(tools[k]) for k in ("python3", "uv", "bun", "ffmpeg", "ffprobe")),
    }
    if args.json:
        print(json.dumps(report, indent=2))
        return 0 if report["ready"] else 1

    from rich.console import Console
    from rich.table import Table

    console = Console()
    table = Table(title=f"Popcat Studio Doctor · v{__version__}", border_style="#313244", header_style="bold #cba6f7")
    table.add_column("Check", style="#cdd6f4")
    table.add_column("Status", no_wrap=True)
    table.add_column("Detail", style="#a6adc8")
    table.add_row("Platform", "[bold #89b4fa]INFO[/bold #89b4fa]", report["platform"])
    table.add_row("Results Dir", "[bold #89b4fa]DATA[/bold #89b4fa]", report["resultsDir"])
    table.add_row("TTS / Align", "[bold #94e2d5]AUTO[/bold #94e2d5]", report["ttsBackend"])
    table.add_row("Archive (zstd)", "[bold #a6e3a1]OK[/bold #a6e3a1]" if archive_backend else "[bold #f9e2af]NONE[/bold #f9e2af]", archive_backend or "install zstd or zstandard")
    table.add_row("Clipboard", "[bold #a6e3a1]OK[/bold #a6e3a1]" if clip else "[bold #f9e2af]NONE[/bold #f9e2af]", clip[0] if clip else "headless")
    for k, path in tools.items():
        table.add_row(f"Tool: {k}", "[bold #a6e3a1]OK[/bold #a6e3a1]" if path else "[bold #f38ba8]MISS[/bold #f38ba8]", path or "not on PATH")
    table.add_row("Step 04 .venv", "[bold #a6e3a1]OK[/bold #a6e3a1]" if voice_venv else "[bold #f9e2af]LAZY[/bold #f9e2af]", "run `cd 04_VoiceAndTiming && uv sync`" if not voice_venv else "installed")
    table.add_row("Step 05 bun", "[bold #a6e3a1]OK[/bold #a6e3a1]" if remotion_deps else "[bold #f9e2af]INIT[/bold #f9e2af]", "run `cd 05_BuildScenes && bun install`" if not remotion_deps else "installed")
    console.print(table)
    return 0 if report["ready"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="popcat",
        description="Popcat Studio CLI — inspect, validate, and export animated YouTube Shorts (human + AI agent friendly).",
    )
    parser.add_argument("--version", action="version", version=f"popcat {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    p_list = sub.add_parser("list", aliases=["ls"], help="List episodes in Results/ (table or --json)")
    p_list.add_argument("--results-dir", default=None, help="Path to Results/ folder")
    p_list.add_argument("--status", choices=["all", "ready", "draft", "archived"], default="all", help="Filter by readiness")
    p_list.add_argument("--limit", type=int, default=0, help="Max episodes to return")
    p_list.add_argument("--json", action="store_true", help="Output structured JSON")
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", aliases=["info"], help="Inspect an episode (use slug, substring, or 'latest')")
    p_show.add_argument("episode", nargs="?", default="latest", help="Episode slug, substring, or 'latest'")
    p_show.add_argument("--results-dir", default=None, help="Path to Results/ folder")
    p_show.add_argument("--field", choices=["all", "title", "description", "tags", "chapters", "paths"], default="all")
    p_show.add_argument("--json", action="store_true", help="Output structured JSON")
    p_show.set_defaults(func=cmd_show)

    p_status = sub.add_parser("status", help="Show Step 01..08 completion progress for an episode")
    p_status.add_argument("episode", nargs="?", default="latest", help="Episode dir path, slug, substring, or 'latest'")
    p_status.add_argument("--results-dir", default=None, help="Path to Results/ folder")
    p_status.add_argument("--json", action="store_true", help="Output structured JSON")
    p_status.set_defaults(func=cmd_status)

    p_copy = sub.add_parser("copy", aliases=["cp"], help="Copy an episode field to the system clipboard")
    p_copy.add_argument("episode", nargs="?", default="latest", help="Episode slug, substring, or 'latest'")
    p_copy.add_argument("field", nargs="?", choices=["title", "description", "tags", "mp4", "all"], default="description")
    p_copy.add_argument("--results-dir", default=None, help="Path to Results/ folder")
    p_copy.add_argument("--json", action="store_true", help="Output structured JSON")
    p_copy.set_defaults(func=cmd_copy)

    p_exp = sub.add_parser("export", aliases=["tui"], help="Launch the interactive Catppuccin Mocha Export TUI")
    p_exp.add_argument("--results-dir", default=None, help="Path to Results/ folder (defaults to OS app data dir)")
    p_exp.add_argument("--archive-days", type=float, default=None, help="Auto-archive folders idle for >= N days (default: 1)")
    p_exp.add_argument("--no-archive", action="store_true", help="Skip automatic zstd-19 archiving on startup")
    p_exp.set_defaults(func=cmd_export)

    p_topics = sub.add_parser("topics", help="List past episode topics to prevent duplicates")
    p_topics.add_argument("--results-dir", default=None, help="Path to Results/ folder")
    p_topics.add_argument("--json", action="store_true", help="Output structured JSON")
    p_topics.set_defaults(func=cmd_topics)

    p_val = sub.add_parser("validate", help="Validate canonical JSON output for Steps 01, 02, 03, or 08")
    p_val.add_argument("step", choices=["01", "02", "03", "08"], help="Pipeline step number")
    p_val.add_argument("episode_dir", help="Path to Results/<video_id>")
    p_val.add_argument("--json", action="store_true", help="Output structured JSON")
    p_val.set_defaults(func=cmd_validate)

    p_voice = sub.add_parser("voice", help="Run Step 04 voiceover synthesis + 60fps Whisper verification")
    p_voice.add_argument("episode_dir", help="Path to Results/<video_id>")
    p_voice.add_argument("--engine", choices=["auto", "qwen3-mlx", "qwen3-torch", "edge-tts"], default="auto")
    p_voice.add_argument("--voice", default=None, help="Override speaker/voice ID")
    p_voice.add_argument("--only-beats", default=None, help="Comma-separated beat indices to re-synthesize")
    p_voice.add_argument("--force", action="store_true", help="Force re-synthesis of all beats")
    p_voice.add_argument("--seamless-loop", action=argparse.BooleanOptionalAction, default=None, help="Override seamless end-to-start loop silence trimming")
    p_voice.add_argument("--json", action="store_true", help="Output structured JSON")
    p_voice.set_defaults(func=cmd_voice)

    p_prev = sub.add_parser("preview", help="Render Step 05 per-scene PNGs (--scene N) or Step 06 continuity strip")
    p_prev.add_argument("episode_dir", help="Path to Results/<video_id>")
    p_prev.add_argument("--scene", type=int, default=None, help="Scene index (0..N-1) for Step 05 QA frames")
    p_prev.add_argument("--extra-frames", default=None, help="Optional comma-separated extra local frames")
    p_prev.add_argument("--continuity", action="store_true", help="Render Step 06 full-episode continuity strip")
    p_prev.add_argument("--json", action="store_true", help="Output structured JSON")
    p_prev.set_defaults(func=cmd_preview)

    p_asm = sub.add_parser("assemble", help="Run Step 05 episode assembly + TypeScript check")
    p_asm.add_argument("episode_dir", help="Path to Results/<video_id>")
    p_asm.add_argument("--json", action="store_true", help="Output structured JSON")
    p_asm.set_defaults(func=cmd_assemble)

    p_ren = sub.add_parser("render", help="Run Step 07 final 1080x1920 @ 60fps master render + ffprobe check")
    p_ren.add_argument("episode_dir", help="Path to Results/<video_id>")
    p_ren.add_argument("--outro-sec", type=float, default=None, help="Override Like & Subscribe outro duration in seconds (0 for seamless loop)")
    p_ren.add_argument("--seamless-loop", action=argparse.BooleanOptionalAction, default=None, help="Override seamless end-to-start loop mode")
    p_ren.add_argument("--json", action="store_true", help="Output structured JSON")
    p_ren.set_defaults(func=cmd_render)

    p_pack = sub.add_parser("pack", help="Run Step 08 metadata packaging + schema validation")
    p_pack.add_argument("episode_dir", help="Path to Results/<video_id>")
    p_pack.add_argument("--channel-name", default=None, help="Override channel display name")
    p_pack.add_argument("--channel-handle", default=None, help="Override channel handle")
    p_pack.add_argument("--json", action="store_true", help="Output structured JSON")
    p_pack.set_defaults(func=cmd_pack)

    p_doc = sub.add_parser("doctor", help="Check toolchain, TTS/Whisper backend, and clipboard readiness")
    p_doc.add_argument("--results-dir", default=None, help="Path to Results/ folder")
    p_doc.add_argument("--json", action="store_true", help="Output structured JSON")
    p_doc.set_defaults(func=cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        sys.exit(0)
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
