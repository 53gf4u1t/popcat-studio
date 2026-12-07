#!/usr/bin/env python3
"""Popcat Studio Export TUI — Catppuccin Mocha interactive clipboard exporter for YouTube Studio."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

# Catppuccin Mocha palette (matching CryptoTrading / FundingRateBot TUI design tokens)
MOCHA = {
    "base": "#1e1e2e",
    "mantle": "#181825",
    "crust": "#11111b",
    "border": "#313244",
    "surface": "#45475a",
    "text": "#cdd6f4",
    "subtext": "#a6adc8",
    "green": "#a6e3a1",
    "red": "#f38ba8",
    "yellow": "#f9e2af",
    "blue": "#89b4fa",
    "teal": "#94e2d5",
    "peach": "#fab387",
    "lavender": "#b4befe",
    "mauve": "#cba6f7",
}

IGNORED_DIRS = {"__pycache__", "build", "dist", "export.egg-info", ".venv", ".git"}
MAX_SHORTS_SEC = 170.0


def to_pure_ascii(text: str) -> str:
    replacements = {
        "\u2014": " - ",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2026": "...",
        "\u2192": "->",
        "\u00a0": " ",
        "\u2022": "-",
        "\u00b7": "-",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    return "\n".join(lines).strip()


def detect_clipboard_backend() -> tuple[str, list[str]] | None:
    system = platform.system().lower()
    if system == "darwin" and shutil.which("pbcopy"):
        return ("pbcopy", ["pbcopy"])
    if system == "windows" and shutil.which("clip"):
        return ("clip", ["clip"])
    for tool, cmd in (
        ("wl-copy", ["wl-copy"]),
        ("xclip", ["xclip", "-selection", "clipboard"]),
        ("xsel", ["xsel", "--clipboard", "--input"]),
        ("pbcopy", ["pbcopy"]),
    ):
        if shutil.which(tool):
            return (tool, cmd)
    return None


def copy_to_clipboard(text: str) -> tuple[bool, str]:
    backend = detect_clipboard_backend()
    if not backend:
        return (False, "no clipboard tool found (pbcopy/wl-copy/xclip)")
    name, cmd = backend
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        proc.communicate(input=text.encode("utf-8"))
        if proc.returncode == 0:
            return (True, name)
        return (False, f"{name} exited {proc.returncode}")
    except Exception as exc:
        return (False, str(exc))


def reveal_in_file_manager(target: Path) -> tuple[bool, str]:
    system = platform.system().lower()
    try:
        if system == "darwin":
            cmd = ["open", "-R", str(target)] if target.is_file() else ["open", str(target)]
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return (True, "Finder")
        if system == "linux" and shutil.which("xdg-open"):
            folder = target.parent if target.is_file() else target
            subprocess.Popen(["xdg-open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return (True, "xdg-open")
        if system == "windows":
            folder = target.parent if target.is_file() else target
            os.startfile(str(folder))  # type: ignore[attr-defined]
            return (True, "Explorer")
    except Exception as exc:
        return (False, str(exc))
    return (False, "unsupported platform")


def resolve_results_dir(cli_dir: str | None = None) -> Path:
    if cli_dir:
        return Path(cli_dir).expanduser().resolve()
    env_dir = os.environ.get("POPCAT_RESULTS_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    cwd = Path.cwd()
    candidates = [
        cwd if cwd.name == "Results" else cwd / "Results",
        Path(__file__).resolve().parent,
        Path(__file__).resolve().parents[1] / "Results",
        Path(__file__).resolve().parents[2] / "Results",
    ]
    for c in candidates:
        if c.is_dir() and any(
            (child / "08_youtube_upload.json").exists() or (child / "01_topic.json").exists()
            for child in c.iterdir()
            if child.is_dir() and not child.name.startswith(".")
        ):
            return c
    if (cwd / "Results").is_dir():
        return cwd / "Results"
    return cwd


def resolve_upload_script(results_dir: Path) -> Path | None:
    candidates = [
        Path(__file__).resolve().parent / "upload_to_youtube.py",
        Path(__file__).resolve().parents[1] / "08_UploadToYouTube" / "upload_to_youtube.py",
        results_dir.parent / "Framework" / "08_UploadToYouTube" / "upload_to_youtube.py",
        results_dir.parent / "08_UploadToYouTube" / "upload_to_youtube.py",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def format_mmss(seconds: float | None) -> str:
    if seconds is None or seconds <= 0:
        return "--:--"
    total = int(round(seconds))
    return f"{total // 60:02d}:{total % 60:02d}"


def format_size_mb(path: Path) -> str:
    if not path.is_file():
        return "--"
    mb = path.stat().st_size / (1024 * 1024)
    return f"{mb:.1f} MB"


def is_pure_ascii(text: str) -> bool:
    return all((32 <= ord(ch) <= 126) or ch in ("\n", "\r", "\t") for ch in text)


def load_episodes(results_dir: Path) -> list[dict[str, Any]]:
    if not results_dir.is_dir():
        return []
    episodes: list[dict[str, Any]] = []
    for entry in sorted(results_dir.iterdir(), reverse=True):
        if (
            not entry.is_dir()
            or entry.name.startswith(".")
            or entry.name in IGNORED_DIRS
            or entry.name.endswith(".egg-info")
        ):
            continue
        upload_path = entry / "08_youtube_upload.json"
        release_path = entry / "07_release_info.json"
        topic_path = entry / "01_topic.json"
        mp4_path = entry / "final_video.mp4"
        thumb_path = entry / "thumbnail.png"

        if not (upload_path.exists() or release_path.exists() or topic_path.exists() or mp4_path.exists()):
            continue

        upload_data: dict[str, Any] = {}
        release_data: dict[str, Any] = {}
        topic_data: dict[str, Any] = {}
        for path, target in ((upload_path, upload_data), (release_path, release_data), (topic_path, topic_data)):
            if path.is_file():
                try:
                    target.update(json.loads(path.read_text(encoding="utf-8")))
                except Exception:
                    pass

        raw_title = (
            upload_data.get("title")
            or release_data.get("title")
            or topic_data.get("title")
            or entry.name
        )
        title = to_pure_ascii(str(raw_title))
        description = to_pure_ascii(str(upload_data.get("description", "")))
        tags_list = upload_data.get("tags") or []
        tags_csv = to_pure_ascii(
            str(upload_data.get("tagsCommaSeparated") or ", ".join(str(t) for t in tags_list))
        )
        title_options = [to_pure_ascii(str(t)) for t in (upload_data.get("titleOptions") or [title])]
        chapters = upload_data.get("chapters") or release_data.get("chapters") or []
        dur_val = upload_data.get("durationSec") or release_data.get("durationSec")
        duration_sec = float(dur_val) if isinstance(dur_val, (int, float)) else None

        has_mp4 = mp4_path.is_file()
        has_thumb = thumb_path.is_file()
        has_upload = upload_path.is_file() and upload_data.get("status") == "READY_FOR_MANUAL_UPLOAD"

        if has_upload and has_mp4 and (duration_sec is None or duration_sec <= MAX_SHORTS_SEC):
            status = "Ready"
        elif has_mp4 and duration_sec is not None and duration_sec > MAX_SHORTS_SEC:
            status = "Over Cap"
        elif has_mp4:
            status = "Needs Step 08"
        else:
            status = "Draft"

        date_str = entry.name[:10] if len(entry.name) >= 10 and entry.name[4] == "-" else "--"
        episodes.append(
            {
                "slug": entry.name,
                "date": date_str,
                "dir": entry,
                "title": title,
                "titleOptions": title_options,
                "description": description,
                "tags": tags_list,
                "tagsCsv": tags_csv,
                "chapters": chapters,
                "durationSec": duration_sec,
                "mp4Path": mp4_path,
                "thumbPath": thumb_path,
                "uploadPath": upload_path,
                "hasMp4": has_mp4,
                "hasThumb": has_thumb,
                "hasUpload": has_upload,
                "status": status,
                "channelTitle": str(upload_data.get("channelTitle", "Bob the Popcat")),
                "channelHandle": str(upload_data.get("channelHandle", "")),
                "categoryName": str(upload_data.get("categoryName", "Education")),
                "asciiClean": is_pure_ascii(title) and is_pure_ascii(description) and is_pure_ascii(tags_csv),
                "rawUpload": upload_data,
            }
        )
    return episodes


def build_all_in_one_payload(ep: dict[str, Any]) -> str:
    return (
        f"TITLE:\n{ep['title']}\n\n"
        f"DESCRIPTION:\n{ep['description']}\n\n"
        f"TAGS:\n{ep['tagsCsv']}\n\n"
        f"VIDEO:\n{ep['mp4Path']}\n"
        f"THUMBNAIL:\n{ep['thumbPath']}\n"
    )


def run_tui(results_dir: Path) -> None:
    from rich.markup import escape
    from rich.text import Text
    from textual import on
    from textual.app import App, ComposeResult
    from textual.binding import Binding
    from textual.containers import Horizontal, Vertical, VerticalScroll
    from textual.screen import ModalScreen
    from textual.widgets import DataTable, Input, Static

    def pill(label: str, fg: str, bg: str, bold: bool = True) -> Text:
        style = f"bold {fg} on {bg}" if bold else f"{fg} on {bg}"
        return Text(f" {label} ", style=style)

    def kbd_pair(key: str, label: str) -> Text:
        t = Text()
        t.append(f" {key} ", style=f"{MOCHA['lavender']} on {MOCHA['border']}")
        t.append(f" {label}  ", style=f"{MOCHA['subtext']} on {MOCHA['base']}")
        return t

    class HelpModal(ModalScreen[None]):
        BINDINGS = [
            Binding("escape", "dismiss", "Close"),
            Binding("q", "dismiss", "Close"),
            Binding("?", "dismiss", "Close"),
        ]

        CSS = f"""
        HelpModal {{
            align: center middle;
            background: rgba(17, 17, 27, 0.78);
        }}
        #help-box {{
            width: 72;
            height: auto;
            max-height: 82%;
            background: {MOCHA['base']};
            border: round {MOCHA['mauve']};
            border-title-color: {MOCHA['mauve']};
            border-title-style: bold;
            padding: 1 2;
        }}
        """

        def compose(self) -> ComposeResult:
            box = Static(id="help-box")
            box.border_title = " Keyboard Shortcuts "
            lines = Text()
            rows = [
                ("j / k  or  Up / Down", "Move episode selection / scroll detail pane"),
                ("Tab", "Switch focus between Episodes table and Inspector"),
                ("1 / 2 / 3 / 4", "Switch inspector tabs (Overview, Desc, Tags, Files)"),
                ("Enter", "Copy primary field for active tab (Title / Desc / Tags / Path)"),
                ("t / d / g / a", "Quick-copy Title, Description, Tags, or Full Bundle"),
                ("p", "Copy final_video.mp4 path to clipboard"),
                ("o", "Reveal episode folder / MP4 in Finder or file manager"),
                ("r", "Regenerate 08_youtube_upload.json via Step 08 script"),
                ("/  (Esc to clear)", "Live-filter episodes by title or slug"),
                ("?  /  q", "Toggle this help dialog / Quit"),
            ]
            for k, desc in rows:
                lines.append(f"  {k:<22}", style=f"bold {MOCHA['lavender']}")
                lines.append(f"  {desc}\n", style=MOCHA["text"])
            lines.append("\n  Press Esc or ? to close", style=MOCHA["subtext"])
            box.update(lines)
            yield box

    class PopcatExportApp(App[None]):
        TITLE = "Popcat Studio"
        ENABLE_COMMAND_PALETTE = False

        CSS = f"""
        Screen {{
            background: {MOCHA['base']};
            color: {MOCHA['text']};
            layout: vertical;
        }}
        #top-bar {{
            height: 1;
            background: {MOCHA['base']};
            padding: 0 1;
        }}
        #tab-bar {{
            height: 1;
            background: {MOCHA['base']};
            padding: 0 1;
            margin-top: 1;
        }}
        #kpi-row {{
            height: 6;
            margin: 1 1 0 1;
        }}
        .kpi-card {{
            width: 1fr;
            height: 100%;
            background: {MOCHA['base']};
            border: round {MOCHA['border']};
            border-title-color: {MOCHA['subtext']};
            padding: 0 1;
            margin-right: 1;
        }}
        .kpi-card:last-of-type {{
            margin-right: 0;
        }}
        #filter-bar {{
            display: none;
            height: 3;
            margin: 1 1 0 1;
            background: {MOCHA['mantle']};
            border: round {MOCHA['mauve']};
            border-title-color: {MOCHA['mauve']};
            color: {MOCHA['text']};
        }}
        #filter-bar.visible {{
            display: block;
        }}
        #workspace {{
            height: 1fr;
            margin: 1 1 0 1;
        }}
        #episodes-panel {{
            width: 40%;
            height: 100%;
            background: {MOCHA['base']};
            border: round {MOCHA['border']};
            border-title-color: {MOCHA['subtext']};
            padding: 0 1;
            margin-right: 1;
        }}
        #episodes-panel.focused-pane {{
            border: round {MOCHA['mauve']};
            border-title-color: {MOCHA['mauve']};
            border-title-style: bold;
        }}
        #inspector-panel {{
            width: 60%;
            height: 100%;
            background: {MOCHA['base']};
            border: round {MOCHA['border']};
            border-title-color: {MOCHA['subtext']};
            padding: 0 1;
        }}
        #inspector-panel.focused-pane {{
            border: round {MOCHA['mauve']};
            border-title-color: {MOCHA['mauve']};
            border-title-style: bold;
        }}
        #episodes-table {{
            background: {MOCHA['base']};
            color: {MOCHA['text']};
            height: 100%;
            scrollbar-background: {MOCHA['mantle']};
            scrollbar-color: {MOCHA['surface']};
            scrollbar-color-hover: {MOCHA['mauve']};
        }}
        DataTable > .datatable--header {{
            background: {MOCHA['base']};
            color: {MOCHA['subtext']};
            text-style: bold;
        }}
        DataTable > .datatable--cursor {{
            background: {MOCHA['surface']};
            color: {MOCHA['text']};
            text-style: bold;
        }}
        #inspector-scroll {{
            height: 100%;
            background: {MOCHA['base']};
            scrollbar-background: {MOCHA['mantle']};
            scrollbar-color: {MOCHA['surface']};
            scrollbar-color-hover: {MOCHA['mauve']};
        }}
        #inspector-body {{
            background: {MOCHA['base']};
            color: {MOCHA['text']};
            padding: 0 0 1 0;
        }}
        #shortcut-bar {{
            height: 1;
            background: {MOCHA['base']};
            padding: 0 1;
            margin-top: 1;
        }}
        """

        BINDINGS = [
            Binding("q", "quit", "Quit", show=False),
            Binding("tab", "toggle_focus", "Panel", show=False),
            Binding("1", "select_tab(0)", "Overview", show=False),
            Binding("2", "select_tab(1)", "Description", show=False),
            Binding("3", "select_tab(2)", "Tags & Chapters", show=False),
            Binding("4", "select_tab(3)", "Files & JSON", show=False),
            Binding("j", "nav_down", "Down", show=False),
            Binding("k", "nav_up", "Up", show=False),
            Binding("enter", "copy_context", "Copy", show=False),
            Binding("t", "copy_field('title')", "Title", show=False),
            Binding("d", "copy_field('description')", "Description", show=False),
            Binding("g", "copy_field('tags')", "Tags", show=False),
            Binding("a", "copy_field('all')", "All", show=False),
            Binding("p", "copy_field('mp4')", "Path", show=False),
            Binding("o", "open_folder", "Open", show=False),
            Binding("r", "rebuild_metadata", "Rebuild", show=False),
            Binding("/", "open_filter", "Find", show=False),
            Binding("escape", "clear_filter", "Clear", show=False),
            Binding("?", "show_help", "Help", show=False),
        ]

        TAB_NAMES = ["Overview", "Description", "Tags & Chapters", "Files & JSON"]

        def __init__(self, target_results_dir: Path) -> None:
            super().__init__()
            self.results_dir = target_results_dir
            self.upload_script = resolve_upload_script(target_results_dir)
            self.all_episodes = load_episodes(target_results_dir)
            self.filtered_episodes = list(self.all_episodes)
            self.selected_idx = 0
            self.active_tab = 0
            self.focus_pane = 0  # 0 = episodes table, 1 = inspector
            self.filter_query = ""
            self.clipboard_info = detect_clipboard_backend()
            self.last_action_msg = "Press Enter, t, d, or g to copy"
            self.last_action_ok = True

        def compose(self) -> ComposeResult:
            yield Static(id="top-bar")
            yield Static(id="tab-bar")
            with Horizontal(id="kpi-row"):
                c1 = Static(id="kpi-episode", classes="kpi-card")
                c1.border_title = " Episode "
                c2 = Static(id="kpi-runtime", classes="kpi-card")
                c2.border_title = " Runtime & Assets "
                c3 = Static(id="kpi-meta", classes="kpi-card")
                c3.border_title = " Metadata Health "
                c4 = Static(id="kpi-action", classes="kpi-card")
                c4.border_title = " Clipboard & Status "
                yield c1
                yield c2
                yield c3
                yield c4
            filter_input = Input(placeholder="Filter episodes by title or slug (Enter to apply, Esc to clear)...", id="filter-bar")
            filter_input.border_title = " Find Episode "
            yield filter_input
            with Horizontal(id="workspace"):
                ep_panel = Vertical(id="episodes-panel", classes="focused-pane")
                ep_panel.border_title = " Episodes "
                with ep_panel:
                    yield DataTable(id="episodes-table", cursor_type="row", zebra_stripes=False)
                insp_panel = Vertical(id="inspector-panel")
                insp_panel.border_title = " Overview "
                with insp_panel:
                    with VerticalScroll(id="inspector-scroll"):
                        yield Static(id="inspector-body")
            yield Static(id="shortcut-bar")

        def on_mount(self) -> None:
            table = self.query_one("#episodes-table", DataTable)
            table.add_columns("Date", "Title", "Dur", "Status")
            self._populate_table()
            self._refresh_all()
            self.set_interval(1.0, self._render_top_bar)
            table.focus()

        def current_episode(self) -> dict[str, Any] | None:
            if 0 <= self.selected_idx < len(self.filtered_episodes):
                return self.filtered_episodes[self.selected_idx]
            return None

        def _populate_table(self) -> None:
            table = self.query_one("#episodes-table", DataTable)
            table.clear()
            for ep in self.filtered_episodes:
                status_col = (
                    MOCHA["green"]
                    if ep["status"] == "Ready"
                    else MOCHA["red"]
                    if ep["status"] == "Over Cap"
                    else MOCHA["yellow"]
                )
                title_short = ep["title"][:28] + ("…" if len(ep["title"]) > 28 else "")
                table.add_row(
                    Text(ep["date"][5:] if len(ep["date"]) == 10 else ep["date"], style=MOCHA["subtext"]),
                    Text(title_short, style=MOCHA["text"]),
                    Text(format_mmss(ep["durationSec"]), style=MOCHA["blue"]),
                    Text(ep["status"], style=f"bold {status_col}"),
                )
            if self.filtered_episodes:
                self.selected_idx = max(0, min(self.selected_idx, len(self.filtered_episodes) - 1))
                table.move_cursor(row=self.selected_idx)

        def _render_top_bar(self) -> None:
            ready_cnt = sum(1 for e in self.all_episodes if e["status"] == "Ready")
            total_cnt = len(self.all_episodes)
            clip_name = self.clipboard_info[0] if self.clipboard_info else "none"
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            left = Text()
            left.append_text(pill("POPCAT STUDIO", MOCHA["base"], MOCHA["mauve"]))
            left.append(" ", style=MOCHA["base"])
            if ready_cnt == total_cnt and total_cnt > 0:
                left.append_text(pill("READY", MOCHA["base"], MOCHA["green"]))
            elif total_cnt > 0:
                left.append_text(pill(f"{ready_cnt}/{total_cnt} READY", MOCHA["base"], MOCHA["yellow"]))
            else:
                left.append_text(pill("EMPTY", MOCHA["base"], MOCHA["red"]))
            left.append("  Episodes ", style=MOCHA["subtext"])
            left.append(f"{total_cnt}", style=f"bold {MOCHA['text']}")
            left.append("   Dir ", style=MOCHA["subtext"])
            dir_str = str(self.results_dir)
            if len(dir_str) > 38:
                dir_str = "…" + dir_str[-37:]
            left.append(dir_str, style=MOCHA["blue"])

            right = Text()
            right.append_text(
                pill(
                    f"Clip: {clip_name}",
                    MOCHA["base"],
                    MOCHA["teal"] if self.clipboard_info else MOCHA["red"],
                    bold=False,
                )
            )
            right.append(f"  {now_str}", style=MOCHA["subtext"])

            width = max(40, self.size.width - 2)
            pad = max(2, width - len(left.plain) - len(right.plain))
            line = Text()
            line.append_text(left)
            line.append(" " * pad)
            line.append_text(right)
            self.query_one("#top-bar", Static).update(line)

        def _render_tab_bar(self) -> None:
            line = Text()
            for idx, name in enumerate(self.TAB_NAMES):
                if idx > 0:
                    line.append("  ", style=MOCHA["subtext"])
                label = f"{idx + 1} {name}"
                if idx == self.active_tab:
                    line.append(f" {label} ", style=f"bold {MOCHA['base']} on {MOCHA['mauve']}")
                else:
                    line.append(label, style=MOCHA["subtext"])
            if self.filter_query:
                line.append("    ")
                line.append(f" Filter: {self.filter_query} ", style=f"bold {MOCHA['base']} on {MOCHA['peach']}")
            self.query_one("#tab-bar", Static).update(line)

        def _render_kpis(self) -> None:
            ep = self.current_episode()
            c1 = self.query_one("#kpi-episode", Static)
            c2 = self.query_one("#kpi-runtime", Static)
            c3 = self.query_one("#kpi-meta", Static)
            c4 = self.query_one("#kpi-action", Static)

            if not ep:
                c1.update(Text("No episodes found\nin Results/", style=MOCHA["subtext"]))
                c2.update(Text("Run Steps 01-08\nto generate an episode", style=MOCHA["subtext"]))
                c3.update(Text("--", style=MOCHA["subtext"]))
                c4.update(Text(self.last_action_msg, style=MOCHA["subtext"]))
                return

            status_col = MOCHA["green"] if ep["status"] == "Ready" else MOCHA["yellow"]
            t1 = Text()
            t1.append("Slug    ", style=MOCHA["subtext"])
            slug_s = ep["slug"][:24] + ("…" if len(ep["slug"]) > 24 else "")
            t1.append(f"{slug_s}\n", style=MOCHA["peach"])
            t1.append("Status  ", style=MOCHA["subtext"])
            t1.append(f"{ep['status']}\n", style=f"bold {status_col}")
            t1.append("Channel ", style=MOCHA["subtext"])
            chan = ep["channelHandle"] or ep["channelTitle"]
            t1.append(chan[:24], style=MOCHA["lavender"])
            c1.update(t1)

            dur_s = f"{ep['durationSec']:.1f}s / {int(MAX_SHORTS_SEC)}s" if ep["durationSec"] else "--"
            dur_col = (
                MOCHA["green"]
                if ep["durationSec"] and ep["durationSec"] <= 95.0
                else MOCHA["yellow"]
                if ep["durationSec"] and ep["durationSec"] <= MAX_SHORTS_SEC
                else MOCHA["red"]
                if ep["durationSec"]
                else MOCHA["subtext"]
            )
            t2 = Text()
            t2.append("Runtime ", style=MOCHA["subtext"])
            t2.append(f"{dur_s}\n", style=f"bold {dur_col}")
            t2.append("Video   ", style=MOCHA["subtext"])
            t2.append(
                f"{format_size_mb(ep['mp4Path'])}\n" if ep["hasMp4"] else "Missing\n",
                style=MOCHA["blue"] if ep["hasMp4"] else MOCHA["red"],
            )
            t2.append("Thumb   ", style=MOCHA["subtext"])
            t2.append(
                "Ready (1080x1920)" if ep["hasThumb"] else "Missing",
                style=MOCHA["green"] if ep["hasThumb"] else MOCHA["yellow"],
            )
            c2.update(t2)

            title_len = len(ep["title"])
            title_col = MOCHA["green"] if title_len <= 55 else MOCHA["yellow"]
            t3 = Text()
            t3.append("Title   ", style=MOCHA["subtext"])
            t3.append(f"{title_len}/55 chars\n", style=f"bold {title_col}")
            t3.append("Tags    ", style=MOCHA["subtext"])
            t3.append(f"{len(ep['tags'])} ({len(ep['tagsCsv'])}/500c)\n", style=MOCHA["teal"])
            t3.append("ASCII   ", style=MOCHA["subtext"])
            t3.append(
                "7-bit Clean" if ep["asciiClean"] else "Needs sanitize",
                style=MOCHA["green"] if ep["asciiClean"] else MOCHA["yellow"],
            )
            c3.update(t3)

            t4 = Text()
            t4.append("State   ", style=MOCHA["subtext"])
            t4.append(
                "OK\n" if self.last_action_ok else "Warning\n",
                style=f"bold {MOCHA['green'] if self.last_action_ok else MOCHA['red']}",
            )
            t4.append(self.last_action_msg, style=MOCHA["text"])
            c4.update(t4)

        def _render_inspector(self) -> None:
            ep = self.current_episode()
            panel = self.query_one("#inspector-panel", Vertical)
            body = self.query_one("#inspector-body", Static)
            panel.border_title = f" {self.TAB_NAMES[self.active_tab]} "

            if not ep:
                body.update(Text("Select an episode on the left or pass --results-dir /path/to/Results.", style=MOCHA["subtext"]))
                return

            out = Text()
            if self.active_tab == 0:
                out.append("PRIMARY TITLE  ", style=f"bold {MOCHA['subtext']}")
                out.append("(press t or Enter to copy)\n", style=MOCHA["mauve"])
                out.append(f"  {ep['title']}\n\n", style=f"bold {MOCHA['text']}")

                if len(ep["titleOptions"]) > 1:
                    out.append("ALT TITLE OPTIONS\n", style=f"bold {MOCHA['subtext']}")
                    for idx, alt in enumerate(ep["titleOptions"][:4], 1):
                        out.append(f"  {idx}. ", style=MOCHA["lavender"])
                        out.append(f"{alt}\n", style=MOCHA["text"])
                    out.append("\n")

                out.append("CHAPTERS ", style=f"bold {MOCHA['subtext']}")
                out.append(f"({len(ep['chapters'])})\n", style=MOCHA["blue"])
                if ep["chapters"]:
                    for ch in ep["chapters"]:
                        ts = ch.get("timestamp") or format_mmss(ch.get("startSec"))
                        lbl = ch.get("title") or ch.get("label") or ""
                        out.append(f"  {ts}  ", style=f"bold {MOCHA['teal']}")
                        out.append(f"{lbl}\n", style=MOCHA["text"])
                else:
                    out.append("  No chapter markers found.\n", style=MOCHA["subtext"])
                out.append("\n")

                out.append("DESCRIPTION PREVIEW  ", style=f"bold {MOCHA['subtext']}")
                out.append("(press d to copy, 2 for full)\n", style=MOCHA["mauve"])
                preview_lines = ep["description"].splitlines()[:8]
                for ln in preview_lines:
                    out.append(f"  {ln}\n", style=MOCHA["subtext"])
                if len(ep["description"].splitlines()) > 8:
                    out.append("  …\n", style=MOCHA["mauve"])

            elif self.active_tab == 1:
                desc = ep["description"] or "(No 08_youtube_upload.json description yet — press r to rebuild)"
                out.append("YOUTUBE STUDIO DESCRIPTION  ", style=f"bold {MOCHA['subtext']}")
                out.append(f"({len(desc)} chars, press Enter or d to copy)\n\n", style=MOCHA["mauve"])
                out.append(desc, style=MOCHA["text"])

            elif self.active_tab == 2:
                out.append("COMMA-SEPARATED TAGS  ", style=f"bold {MOCHA['subtext']}")
                out.append(f"({len(ep['tags'])} tags · {len(ep['tagsCsv'])}/500 chars · press Enter or g)\n\n", style=MOCHA["mauve"])
                out.append(ep["tagsCsv"] or "(none)", style=MOCHA["teal"])
                out.append("\n\nCHAPTERS\n", style=f"bold {MOCHA['subtext']}")
                for ch in ep["chapters"]:
                    ts = ch.get("timestamp") or format_mmss(ch.get("startSec"))
                    lbl = ch.get("title") or ch.get("label") or ""
                    out.append(f"  {ts}  ", style=f"bold {MOCHA['blue']}")
                    out.append(f"{lbl}\n", style=MOCHA["text"])

            else:
                out.append("EPISODE FILES  ", style=f"bold {MOCHA['subtext']}")
                out.append("(press p to copy MP4 path, o to reveal)\n\n", style=MOCHA["mauve"])
                for label, path in (
                    ("Master MP4 ", ep["mp4Path"]),
                    ("Thumbnail  ", ep["thumbPath"]),
                    ("Upload JSON", ep["uploadPath"]),
                ):
                    ok = path.is_file()
                    out.append(f"  {label}  ", style=MOCHA["subtext"])
                    out.append("READY  " if ok else "MISS   ", style=f"bold {MOCHA['green'] if ok else MOCHA['red']}")
                    out.append(f"{path}\n", style=MOCHA["blue"] if ok else MOCHA["subtext"])
                out.append("\n08_youtube_upload.json\n", style=f"bold {MOCHA['subtext']}")
                raw_pretty = json.dumps(ep["rawUpload"], indent=2) if ep["rawUpload"] else "{}"
                out.append(escape(raw_pretty), style=MOCHA["subtext"])

            body.update(out)

        def _render_shortcut_bar(self) -> None:
            ctx_copy = ["Copy Title", "Copy Desc", "Copy Tags", "Copy Path"][self.active_tab]
            dynamic = [
                ("Tab", "Panel"),
                ("Enter", ctx_copy),
                ("t", "Title"),
                ("d", "Desc"),
                ("g", "Tags"),
                ("/", "Find"),
            ]
            fixed = [
                ("1-4", "Tabs"),
                ("r", "Rebuild"),
                ("o", "Open"),
                ("?", "Help"),
                ("q", "Quit"),
            ]
            left = Text()
            for k, lbl in dynamic:
                left.append_text(kbd_pair(k, lbl))
            right = Text()
            for k, lbl in fixed:
                right.append_text(kbd_pair(k, lbl))
            width = max(40, self.size.width - 2)
            pad = max(1, width - len(left.plain) - len(right.plain))
            bar = Text()
            bar.append_text(left)
            bar.append(" " * pad)
            bar.append_text(right)
            self.query_one("#shortcut-bar", Static).update(bar)

        def _update_focus_classes(self) -> None:
            ep_p = self.query_one("#episodes-panel", Vertical)
            in_p = self.query_one("#inspector-panel", Vertical)
            ep_p.set_class(self.focus_pane == 0, "focused-pane")
            in_p.set_class(self.focus_pane == 1, "focused-pane")

        def _refresh_all(self) -> None:
            self._render_top_bar()
            self._render_tab_bar()
            self._render_kpis()
            self._render_inspector()
            self._render_shortcut_bar()
            self._update_focus_classes()

        @on(DataTable.RowHighlighted, "#episodes-table")
        def _on_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
            if event.cursor_row is not None and event.cursor_row != self.selected_idx:
                self.selected_idx = event.cursor_row
                self._render_kpis()
                self._render_inspector()

        def action_toggle_focus(self) -> None:
            self.focus_pane = 1 - self.focus_pane
            if self.focus_pane == 0:
                self.query_one("#episodes-table", DataTable).focus()
            else:
                self.query_one("#inspector-scroll", VerticalScroll).focus()
            self._update_focus_classes()

        def action_select_tab(self, idx: int) -> None:
            self.active_tab = idx
            self.query_one("#inspector-scroll", VerticalScroll).scroll_home(animate=False)
            self._render_tab_bar()
            self._render_inspector()
            self._render_shortcut_bar()

        def action_nav_down(self) -> None:
            if self.focus_pane == 0:
                table = self.query_one("#episodes-table", DataTable)
                table.action_cursor_down()
            else:
                self.query_one("#inspector-scroll", VerticalScroll).scroll_down(animate=False)

        def action_nav_up(self) -> None:
            if self.focus_pane == 0:
                table = self.query_one("#episodes-table", DataTable)
                table.action_cursor_up()
            else:
                self.query_one("#inspector-scroll", VerticalScroll).scroll_up(animate=False)

        def action_copy_context(self) -> None:
            mapping = {0: "title", 1: "description", 2: "tags", 3: "mp4"}
            self.action_copy_field(mapping[self.active_tab])

        def action_copy_field(self, field: str) -> None:
            ep = self.current_episode()
            if not ep:
                return
            if field == "title":
                payload, label = ep["title"], "Title"
            elif field == "description":
                payload, label = ep["description"], "Description"
            elif field == "tags":
                payload, label = ep["tagsCsv"], "Tags"
            elif field == "mp4":
                payload, label = str(ep["mp4Path"]), "MP4 Path"
            else:
                payload, label = build_all_in_one_payload(ep), "Full Bundle"

            if not payload:
                self.last_action_ok = False
                self.last_action_msg = f"{label} is empty (press r)"
            else:
                ok, info = copy_to_clipboard(payload)
                self.last_action_ok = ok
                self.last_action_msg = (
                    f"Copied {label}\n({len(payload):,} chars via {info})"
                    if ok
                    else f"Copy failed: {info}"
                )
            self._render_kpis()

        def action_open_folder(self) -> None:
            ep = self.current_episode()
            if not ep:
                return
            target = ep["mp4Path"] if ep["hasMp4"] else ep["dir"]
            ok, info = reveal_in_file_manager(target)
            self.last_action_ok = ok
            self.last_action_msg = f"Opened in {info}" if ok else f"Open failed: {info}"
            self._render_kpis()

        def action_rebuild_metadata(self) -> None:
            ep = self.current_episode()
            if not ep:
                return
            if not self.upload_script:
                self.last_action_ok = False
                self.last_action_msg = "upload_to_youtube.py not found"
                self._render_kpis()
                return
            proc = subprocess.run(
                [sys.executable, str(self.upload_script), "--episode-dir", str(ep["dir"])],
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                self.all_episodes = load_episodes(self.results_dir)
                self._apply_filter(self.filter_query)
                self.last_action_ok = True
                self.last_action_msg = f"Rebuilt {ep['slug'][:18]}…"
            else:
                err = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["unknown error"]
                self.last_action_ok = False
                self.last_action_msg = f"Rebuild err:\n{err[0][:28]}"
            self._refresh_all()

        def action_open_filter(self) -> None:
            inp = self.query_one("#filter-bar", Input)
            inp.add_class("visible")
            inp.focus()

        def action_clear_filter(self) -> None:
            inp = self.query_one("#filter-bar", Input)
            inp.value = ""
            inp.remove_class("visible")
            self._apply_filter("")
            self.query_one("#episodes-table", DataTable).focus()

        def _apply_filter(self, query: str) -> None:
            self.filter_query = query.strip()
            q = self.filter_query.lower()
            if not q:
                self.filtered_episodes = list(self.all_episodes)
            else:
                self.filtered_episodes = [
                    e for e in self.all_episodes if q in e["title"].lower() or q in e["slug"].lower()
                ]
            self.selected_idx = 0
            self._populate_table()
            self._refresh_all()

        @on(Input.Changed, "#filter-bar")
        def _on_filter_changed(self, event: Input.Changed) -> None:
            self._apply_filter(event.value)

        @on(Input.Submitted, "#filter-bar")
        def _on_filter_submitted(self, event: Input.Submitted) -> None:
            inp = self.query_one("#filter-bar", Input)
            inp.remove_class("visible")
            self.query_one("#episodes-table", DataTable).focus()

        def action_show_help(self) -> None:
            self.push_screen(HelpModal())

        def on_resize(self) -> None:
            self._render_top_bar()
            self._render_shortcut_bar()

    app = PopcatExportApp(results_dir)
    app.run()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Popcat Studio Export TUI — browse episodes and copy pure-ASCII YouTube Studio metadata."
    )
    parser.add_argument(
        "--results-dir",
        default=None,
        help="Path to Results/ folder (defaults to $POPCAT_RESULTS_DIR, ./Results, or auto-detected sibling Results/).",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="Print discovered episodes as JSON and exit (non-interactive).",
    )
    parser.add_argument(
        "--copy",
        choices=["title", "description", "tags", "mp4", "all"],
        default=None,
        help="Copy a specific field for --episode (or the latest episode) directly to clipboard and exit.",
    )
    parser.add_argument(
        "--episode",
        default=None,
        help="Episode slug substring to match when using --copy (defaults to latest episode).",
    )
    args = parser.parse_args()

    results_dir = resolve_results_dir(args.results_dir)
    episodes = load_episodes(results_dir)

    if args.list:
        summary = [
            {
                "slug": e["slug"],
                "title": e["title"],
                "durationSec": e["durationSec"],
                "status": e["status"],
                "mp4Exists": e["hasMp4"],
            }
            for e in episodes
        ]
        print(json.dumps({"resultsDir": str(results_dir), "count": len(summary), "episodes": summary}, indent=2))
        return

    if args.copy:
        if not episodes:
            print(f"No episodes found in {results_dir}", file=sys.stderr)
            sys.exit(1)
        ep = episodes[0]
        if args.episode:
            matches = [e for e in episodes if args.episode.lower() in e["slug"].lower() or args.episode.lower() in e["title"].lower()]
            if not matches:
                print(f"No episode matching '{args.episode}' in {results_dir}", file=sys.stderr)
                sys.exit(1)
            ep = matches[0]
        payload = {
            "title": ep["title"],
            "description": ep["description"],
            "tags": ep["tagsCsv"],
            "mp4": str(ep["mp4Path"]),
            "all": build_all_in_one_payload(ep),
        }[args.copy]
        ok, info = copy_to_clipboard(payload)
        if not ok:
            print(f"Clipboard copy failed ({info})", file=sys.stderr)
            sys.exit(1)
        print(f"Copied {args.copy} ({len(payload)} chars via {info}) for {ep['slug']}")
        return

    run_tui(results_dir)


if __name__ == "__main__":
    main()
