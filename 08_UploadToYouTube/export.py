#!/usr/bin/env python3
"""Popcat Studio Export TUI — Catppuccin Mocha interactive exporter with zstd-19 auto-archiving."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

# Catppuccin Mocha palette (matching Popcat Studio TUI design tokens)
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

APP_NAME = "popcat-studio"
IGNORED_DIRS = {"__pycache__", "build", "dist", "export.egg-info", ".venv", ".git"}
IGNORED_JUNK_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
MAX_SHORTS_SEC = 170.0
DEFAULT_ARCHIVE_DAYS = 1.0
ARCHIVE_ZSTD_LEVEL = 19
ARCHIVE_SUFFIX = ".tar.zst"
ARCHIVE_LOCK_FILENAME = ".popcat_archive.lock"
ARCHIVE_STATUS_FILENAME = ".popcat_archive_status.json"


def default_app_data_dir() -> Path:
    """Return the OS-standard persistent application data directory for Popcat Studio.

    - macOS:   ~/Library/Application Support/popcat-studio
    - Windows: %LOCALAPPDATA%\\popcat-studio (fallback ~/AppData/Local/popcat-studio)
    - Linux:   $XDG_DATA_HOME/popcat-studio (fallback ~/.local/share/popcat-studio)
    """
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
    """Return the default Results/ directory inside the OS-standard app data directory."""
    return default_app_data_dir() / "Results"


def resolve_archive_days(cli_days: float | None = None) -> float:
    if cli_days is not None:
        return max(0.0, float(cli_days))
    env_val = os.environ.get("POPCAT_ARCHIVE_DAYS")
    if env_val:
        try:
            return max(0.0, float(env_val))
        except ValueError:
            pass
    return DEFAULT_ARCHIVE_DAYS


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


def detect_archive_backend() -> str | None:
    if shutil.which("tar") and shutil.which("zstd"):
        return "zstd-cli"
    if importlib.util.find_spec("compression.zstd") is not None:
        return "stdlib-zstd"
    if importlib.util.find_spec("zstandard") is not None:
        return "python-zstandard"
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


def _is_episode_dir(entry: Path) -> bool:
    if (
        not entry.is_dir()
        or entry.name.startswith(".")
        or entry.name in IGNORED_DIRS
        or entry.name.endswith(".egg-info")
    ):
        return False
    return any(
        (entry / marker).exists()
        for marker in ("08_youtube_upload.json", "07_release_info.json", "01_topic.json", "final_video.mp4")
    )


def _is_episode_archive(entry: Path) -> bool:
    return (
        entry.is_file()
        and not entry.name.startswith(".")
        and entry.name.endswith(ARCHIVE_SUFFIX)
        and len(entry.name) > len(ARCHIVE_SUFFIX)
    )


def _dir_has_episodes(path: Path) -> bool:
    if not path.is_dir():
        return False
    try:
        for child in path.iterdir():
            if _is_episode_dir(child) or _is_episode_archive(child):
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

    cwd = Path.cwd()
    legacy_candidates = [
        cwd if cwd.name == "Results" else cwd / "Results",
        Path(__file__).resolve().parent,
        Path(__file__).resolve().parents[1] / "Results",
        Path(__file__).resolve().parents[2] / "Results",
    ]
    for c in legacy_candidates:
        if _dir_has_episodes(c):
            return c
    return app_results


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


def format_bytes(size_bytes: int | None) -> str:
    if size_bytes is None or size_bytes < 0:
        return "--"
    if size_bytes >= 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    if size_bytes >= 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes} B"


def format_size_mb(path: Path) -> str:
    if not path.is_file():
        return "--"
    return format_bytes(path.stat().st_size)


def compute_dir_size(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for fname in files:
            try:
                total += os.path.getsize(os.path.join(root, fname))
            except OSError:
                pass
    return total


def is_pure_ascii(text: str) -> bool:
    return all((32 <= ord(ch) <= 126) or ch in ("\n", "\r", "\t") for ch in text)


def title_from_slug(slug: str) -> str:
    stem = slug
    if len(stem) > 11 and stem[4] == "-" and stem[7] == "-" and stem[10] in ("_", "-"):
        stem = stem[11:]
    return to_pure_ascii(stem.replace("_", " ").replace("-", " ").title() or slug)


def _read_text_preserve_atime(path: Path) -> str:
    st = path.stat()
    text = path.read_text(encoding="utf-8")
    try:
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    except OSError:
        pass
    return text


def get_folder_last_access(folder: Path) -> float:
    """Return the latest non-junk file access/modification timestamp inside folder."""
    latest = 0.0
    for root, _, files in os.walk(folder):
        for fname in files:
            if fname in IGNORED_JUNK_FILES or fname.startswith("._"):
                continue
            fpath = os.path.join(root, fname)
            try:
                st = os.stat(fpath)
                ts = max(st.st_atime, st.st_mtime)
                if ts > latest:
                    latest = ts
            except OSError:
                pass
    if latest == 0.0:
        try:
            st = folder.stat()
            latest = max(st.st_atime, st.st_mtime)
        except OSError:
            latest = time.time()
    return latest


def touch_folder_access(folder: Path, now: float | None = None) -> None:
    """Set st_atime to `now` (preserving st_mtime) on folder and all non-junk files inside."""
    ts = time.time() if now is None else now
    try:
        st_dir = folder.stat()
        os.utime(folder, (ts, st_dir.st_mtime))
    except OSError:
        pass
    for root, dirs, files in os.walk(folder):
        for name in (*files, *dirs):
            if name in IGNORED_JUNK_FILES or name.startswith("._"):
                continue
            fpath = os.path.join(root, name)
            try:
                st = os.stat(fpath)
                os.utime(fpath, (ts, st.st_mtime))
            except OSError:
                pass


def find_stale_episode_dirs(
    results_dir: Path,
    archive_days: float = DEFAULT_ARCHIVE_DAYS,
    now: float | None = None,
) -> list[Path]:
    """Return active episode folders idle for >= archive_days (based on last-accessed time)."""
    if not results_dir.is_dir() or archive_days <= 0:
        return []
    ref_now = time.time() if now is None else now
    cutoff_sec = archive_days * 86400.0
    stale: list[Path] = []
    for entry in sorted(results_dir.iterdir()):
        if not _is_episode_dir(entry):
            continue
        if (results_dir / f"{entry.name}{ARCHIVE_SUFFIX}").exists():
            continue
        age_sec = ref_now - get_folder_last_access(entry)
        if age_sec >= cutoff_sec:
            stale.append(entry)
    return stale


def _safe_extract_tar(tar: tarfile.TarFile, dest: Path) -> None:
    dest_resolved = dest.resolve()
    for member in tar:
        member_path = (dest / member.name).resolve()
        if not str(member_path).startswith(str(dest_resolved) + os.sep) and member_path != dest_resolved:
            raise RuntimeError(f"Unsafe tar entry path rejected: {member.name}")
        if sys.version_info >= (3, 12):
            tar.extract(member, path=dest, filter="data")
        else:
            tar.extract(member, path=dest)


def archive_episode_dir(
    ep_dir: Path,
    zstd_level: int = ARCHIVE_ZSTD_LEVEL,
    cancel_event: threading.Event | None = None,
) -> Path:
    """Atomically compress ep_dir into <ep_dir>.tar.zst at zstd level 19 and remove ep_dir."""
    if not ep_dir.is_dir():
        raise FileNotFoundError(f"Episode folder not found: {ep_dir}")

    parent = ep_dir.parent
    slug = ep_dir.name
    archive_path = parent / f"{slug}{ARCHIVE_SUFFIX}"
    tmp_path = parent / f".{slug}{ARCHIVE_SUFFIX}.tmp"
    if tmp_path.exists():
        tmp_path.unlink()

    backend = detect_archive_backend()
    if not backend:
        raise RuntimeError("No zstd backend found (install `zstd` CLI or `zstandard` Python package)")

    try:
        if backend == "zstd-cli":
            env = dict(os.environ)
            env["COPYFILE_DISABLE"] = "1"
            p_tar = subprocess.Popen(
                ["tar", "-cf", "-", "-C", str(parent), slug],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
            )
            p_zstd = subprocess.Popen(
                ["zstd", f"-{zstd_level}", "-T0", "-q", "-f", "-o", str(tmp_path)],
                stdin=p_tar.stdout,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            assert p_tar.stdout is not None
            p_tar.stdout.close()
            try:
                while p_zstd.poll() is None:
                    if cancel_event and cancel_event.is_set():
                        p_tar.terminate()
                        p_zstd.terminate()
                        p_tar.wait(timeout=5)
                        p_zstd.wait(timeout=5)
                        raise InterruptedError("Archiving cancelled")
                    time.sleep(0.05)
                rc_zstd = p_zstd.wait()
                rc_tar = p_tar.wait()
                err_tar = p_tar.stderr.read().decode("utf-8", "ignore").strip() if p_tar.stderr else ""
                err_zstd = p_zstd.stderr.read().decode("utf-8", "ignore").strip() if p_zstd.stderr else ""
                if rc_tar != 0 or rc_zstd != 0:
                    raise RuntimeError(f"tar/zstd failed (rc={rc_tar},{rc_zstd}): {err_zstd or err_tar}")
            finally:
                if p_tar.stderr:
                    p_tar.stderr.close()
                if p_zstd.stderr:
                    p_zstd.stderr.close()
        elif backend == "stdlib-zstd":
            from compression import zstd as stdlib_zstd  # type: ignore[import-not-found]

            with stdlib_zstd.open(tmp_path, "wb", level=zstd_level) as zf:
                with tarfile.open(fileobj=zf, mode="w|") as tar:
                    tar.add(ep_dir, arcname=slug)
                    if cancel_event and cancel_event.is_set():
                        raise InterruptedError("Archiving cancelled")
        else:
            import zstandard as zstd_pkg  # type: ignore[import-not-found]

            cctx = zstd_pkg.ZstdCompressor(level=zstd_level, threads=-1)
            with open(tmp_path, "wb") as raw_fh:
                with cctx.stream_writer(raw_fh, closefd=False) as zf:
                    with tarfile.open(fileobj=zf, mode="w|") as tar:
                        tar.add(ep_dir, arcname=slug)
                        if cancel_event and cancel_event.is_set():
                            raise InterruptedError("Archiving cancelled")

        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Archiving cancelled")
        if not tmp_path.is_file() or tmp_path.stat().st_size == 0:
            raise RuntimeError(f"Generated archive is empty: {tmp_path}")

        os.replace(tmp_path, archive_path)
        shutil.rmtree(ep_dir)
        return archive_path
    except BaseException:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def unarchive_episode_file(archive_path: Path) -> Path:
    """Atomically extract <slug>.tar.zst, refresh access time to now, and remove archive."""
    if not archive_path.is_file() or not archive_path.name.endswith(ARCHIVE_SUFFIX):
        raise FileNotFoundError(f"Archive file not found: {archive_path}")

    parent = archive_path.parent
    slug = archive_path.name[: -len(ARCHIVE_SUFFIX)]
    target_dir = parent / slug
    if target_dir.exists():
        raise FileExistsError(f"Target folder already exists: {target_dir}")

    backend = detect_archive_backend()
    if not backend:
        raise RuntimeError("No zstd backend found (install `zstd` CLI or `zstandard` Python package)")

    staging_dir = parent / f".{slug}.unarchive.tmp"
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    try:
        if backend == "zstd-cli":
            p_zstd = subprocess.Popen(
                ["zstd", "-dc", "-q", str(archive_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            p_tar = subprocess.Popen(
                ["tar", "-xf", "-", "-C", str(staging_dir)],
                stdin=p_zstd.stdout,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            assert p_zstd.stdout is not None
            p_zstd.stdout.close()
            try:
                rc_tar = p_tar.wait()
                rc_zstd = p_zstd.wait()
                err_zstd = p_zstd.stderr.read().decode("utf-8", "ignore").strip() if p_zstd.stderr else ""
                err_tar = p_tar.stderr.read().decode("utf-8", "ignore").strip() if p_tar.stderr else ""
                if rc_zstd != 0 or rc_tar != 0:
                    raise RuntimeError(f"Unarchive failed (rc={rc_zstd},{rc_tar}): {err_zstd or err_tar}")
            finally:
                if p_zstd.stderr:
                    p_zstd.stderr.close()
                if p_tar.stderr:
                    p_tar.stderr.close()
        elif backend == "stdlib-zstd":
            from compression import zstd as stdlib_zstd  # type: ignore[import-not-found]

            with stdlib_zstd.open(archive_path, "rb") as zf:
                with tarfile.open(fileobj=zf, mode="r|*") as tar:
                    _safe_extract_tar(tar, staging_dir)
        else:
            import zstandard as zstd_pkg  # type: ignore[import-not-found]

            dctx = zstd_pkg.ZstdDecompressor()
            with open(archive_path, "rb") as raw_fh:
                with dctx.stream_reader(raw_fh, closefd=False) as zf:
                    with tarfile.open(fileobj=zf, mode="r|*") as tar:
                        _safe_extract_tar(tar, staging_dir)

        extracted_dir = staging_dir / slug
        if extracted_dir.is_dir():
            os.replace(extracted_dir, target_dir)
        else:
            # Handle archives created without a single top-level <slug>/ wrapper
            entries = [p for p in staging_dir.iterdir() if p.name not in IGNORED_JUNK_FILES]
            if len(entries) == 1 and entries[0].is_dir():
                os.replace(entries[0], target_dir)
            else:
                os.replace(staging_dir, target_dir)

        # Refresh access times so the folder stays unarchived for another archive_days (1 day)
        touch_folder_access(target_dir)
        archive_path.unlink()
        return target_dir
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)


def delete_episode_from_disk(results_dir: Path, ep: dict[str, Any]) -> str:
    """Permanently delete an episode folder or .tar.zst archive inside results_dir."""
    root_resolved = results_dir.resolve()
    if ep.get("archived") and ep.get("archivePath"):
        target = Path(ep["archivePath"]).resolve()
        if target.parent != root_resolved or not target.is_file():
            raise RuntimeError(f"Refusing to delete unexpected path: {target}")
        target.unlink()
        return f"Deleted archive {target.name}"

    target_dir = Path(ep["dir"]).resolve()
    if target_dir.parent != root_resolved or not target_dir.is_dir():
        raise RuntimeError(f"Refusing to delete unexpected folder: {target_dir}")
    shutil.rmtree(target_dir)
    return f"Deleted folder {target_dir.name}"


def auto_archive_stale_episodes(
    results_dir: Path,
    archive_days: float = DEFAULT_ARCHIVE_DAYS,
    on_progress: Callable[[int, int, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> tuple[list[str], list[tuple[str, str]]]:
    """Archive all episode folders older than archive_days. Returns (archived_slugs, errors)."""
    stale_dirs = find_stale_episode_dirs(results_dir, archive_days=archive_days)
    archived: list[str] = []
    errors: list[tuple[str, str]] = []
    total = len(stale_dirs)
    for idx, ep_dir in enumerate(stale_dirs, 1):
        if cancel_event and cancel_event.is_set():
            break
        if on_progress:
            on_progress(idx, total, ep_dir.name)
        try:
            archive_episode_dir(ep_dir, zstd_level=ARCHIVE_ZSTD_LEVEL, cancel_event=cancel_event)
            archived.append(ep_dir.name)
        except InterruptedError:
            break
        except Exception as exc:
            errors.append((ep_dir.name, str(exc)))
    return archived, errors


def _pid_is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if platform.system().lower() == "windows":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            handle = kernel32.OpenProcess(0x1000, False, pid)
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return exit_code.value == 259  # STILL_ACTIVE
                return False
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _archive_status_path(results_dir: Path) -> Path:
    return results_dir / ARCHIVE_STATUS_FILENAME


def _write_archive_status(results_dir: Path, payload: dict[str, Any]) -> None:
    status_path = _archive_status_path(results_dir)
    tmp_path = results_dir / f"{ARCHIVE_STATUS_FILENAME}.tmp"
    try:
        tmp_path.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp_path, status_path)
    except OSError:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass


def read_archive_status(results_dir: Path) -> dict[str, Any] | None:
    status_path = _archive_status_path(results_dir)
    if not status_path.is_file():
        return None
    try:
        data = json.loads(status_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if data.get("state") == "running" and not _pid_is_alive(int(data.get("pid", 0))):
        try:
            status_path.unlink()
        except OSError:
            pass
        return None
    return data


def _clear_archive_status(results_dir: Path) -> None:
    status_path = _archive_status_path(results_dir)
    try:
        if status_path.exists():
            status_path.unlink()
    except OSError:
        pass


def _try_acquire_archive_lock(results_dir: Path):
    lock_path = results_dir / ARCHIVE_LOCK_FILENAME
    fh = open(lock_path, "a+", encoding="utf-8")
    try:
        if platform.system().lower() == "windows":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)  # type: ignore[attr-defined]
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()}\n")
        fh.flush()
        return fh
    except OSError:
        fh.close()
        return None


def _release_archive_lock(fh: Any, results_dir: Path) -> None:
    try:
        if platform.system().lower() == "windows":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)  # type: ignore[attr-defined]
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        fh.close()
    except OSError:
        pass
    try:
        lock_path = results_dir / ARCHIVE_LOCK_FILENAME
        if lock_path.exists():
            lock_path.unlink()
    except OSError:
        pass


def run_archive_daemon(results_dir: Path, archive_days: float = DEFAULT_ARCHIVE_DAYS) -> int:
    """Detached single-instance background archiver that finishes automatically and exits."""
    if not results_dir.is_dir() or archive_days <= 0:
        return 0
    lock_fh = _try_acquire_archive_lock(results_dir)
    if lock_fh is None:
        # Another detached archiver is already running for this Results/ folder
        return 0

    try:
        stale_dirs = find_stale_episode_dirs(results_dir, archive_days=archive_days)
        if not stale_dirs:
            _clear_archive_status(results_dir)
            return 0
        if not detect_archive_backend():
            _write_archive_status(
                results_dir,
                {
                    "pid": os.getpid(),
                    "state": "error",
                    "index": 0,
                    "total": len(stale_dirs),
                    "currentSlug": None,
                    "archivedCount": 0,
                    "archived": [],
                    "errors": [{"slug": "*", "error": "zstd unavailable"}],
                    "archiveDays": archive_days,
                    "updatedAt": time.time(),
                },
            )
            return 1

        archived: list[str] = []
        errors: list[dict[str, str]] = []
        total = len(stale_dirs)
        for idx, ep_dir in enumerate(stale_dirs, 1):
            slug = ep_dir.name
            if not ep_dir.is_dir():
                continue
            # Re-check freshness right before compressing in case the user just accessed it
            if time.time() - get_folder_last_access(ep_dir) < archive_days * 86400.0:
                continue
            _write_archive_status(
                results_dir,
                {
                    "pid": os.getpid(),
                    "state": "running",
                    "index": idx,
                    "total": total,
                    "currentSlug": slug,
                    "archivedCount": len(archived),
                    "archived": archived,
                    "errors": errors,
                    "archiveDays": archive_days,
                    "updatedAt": time.time(),
                },
            )
            try:
                archive_episode_dir(ep_dir, zstd_level=ARCHIVE_ZSTD_LEVEL)
                archived.append(slug)
            except Exception as exc:
                errors.append({"slug": slug, "error": str(exc)})
            _write_archive_status(
                results_dir,
                {
                    "pid": os.getpid(),
                    "state": "running",
                    "index": idx,
                    "total": total,
                    "currentSlug": None,
                    "archivedCount": len(archived),
                    "archived": archived,
                    "errors": errors,
                    "archiveDays": archive_days,
                    "updatedAt": time.time(),
                },
            )

        _write_archive_status(
            results_dir,
            {
                "pid": os.getpid(),
                "state": "error" if errors else "done",
                "index": total,
                "total": total,
                "currentSlug": None,
                "archivedCount": len(archived),
                "archived": archived,
                "errors": errors,
                "archiveDays": archive_days,
                "updatedAt": time.time(),
            },
        )
        return 1 if errors else 0
    finally:
        _release_archive_lock(lock_fh, results_dir)


def spawn_background_archiver(
    results_dir: Path,
    archive_days: float = DEFAULT_ARCHIVE_DAYS,
) -> tuple[bool, str]:
    """Spawn a detached background archiver process that survives TUI exit."""
    if not results_dir.is_dir() or archive_days <= 0:
        return (False, "none")

    existing = read_archive_status(results_dir)
    if existing and existing.get("state") == "running":
        return (True, "attached")

    stale_dirs = find_stale_episode_dirs(results_dir, archive_days=archive_days)
    if not stale_dirs:
        return (False, "none")
    if not detect_archive_backend():
        return (False, "no-backend")

    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--results-dir",
        str(results_dir),
        "--archive-days",
        str(archive_days),
        "--archive-daemon",
    ]
    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if platform.system().lower() == "windows":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    else:
        popen_kwargs["start_new_session"] = True

    subprocess.Popen(cmd, **popen_kwargs)
    return (True, "spawned")


def load_episodes(results_dir: Path) -> list[dict[str, Any]]:
    if not results_dir.is_dir():
        return []

    episodes: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    # Pass 1: active (unarchived) episode directories
    for entry in sorted(results_dir.iterdir(), reverse=True):
        if not _is_episode_dir(entry):
            continue

        upload_path = entry / "08_youtube_upload.json"
        release_path = entry / "07_release_info.json"
        topic_path = entry / "01_topic.json"
        mp4_path = entry / "final_video.mp4"
        thumb_path = entry / "thumbnail.png"

        upload_data: dict[str, Any] = {}
        release_data: dict[str, Any] = {}
        topic_data: dict[str, Any] = {}
        for path, target in ((upload_path, upload_data), (release_path, release_data), (topic_path, topic_data)):
            if path.is_file():
                try:
                    target.update(json.loads(_read_text_preserve_atime(path)))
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
        seen_slugs.add(entry.name)
        episodes.append(
            {
                "slug": entry.name,
                "date": date_str,
                "dir": entry,
                "archived": False,
                "archivePath": None,
                "archiveSizeBytes": None,
                "archivedAt": None,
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

    # Pass 2: archived .tar.zst episodes
    for entry in sorted(results_dir.iterdir(), reverse=True):
        if not _is_episode_archive(entry):
            continue
        slug = entry.name[: -len(ARCHIVE_SUFFIX)]
        if slug in seen_slugs:
            continue
        st = entry.stat()
        date_str = slug[:10] if len(slug) >= 10 and slug[4] == "-" else "--"
        title = title_from_slug(slug)
        ep_dir = results_dir / slug
        episodes.append(
            {
                "slug": slug,
                "date": date_str,
                "dir": ep_dir,
                "archived": True,
                "archivePath": entry,
                "archiveSizeBytes": st.st_size,
                "archivedAt": st.st_mtime,
                "title": title,
                "titleOptions": [title],
                "description": "",
                "tags": [],
                "tagsCsv": "",
                "chapters": [],
                "durationSec": None,
                "mp4Path": ep_dir / "final_video.mp4",
                "thumbPath": ep_dir / "thumbnail.png",
                "uploadPath": ep_dir / "08_youtube_upload.json",
                "hasMp4": False,
                "hasThumb": False,
                "hasUpload": False,
                "status": "Archived",
                "channelTitle": "Bob the Popcat",
                "channelHandle": "",
                "categoryName": "Education",
                "asciiClean": True,
                "rawUpload": {},
            }
        )

    episodes.sort(key=lambda e: e["slug"], reverse=True)
    return episodes


def build_all_in_one_payload(ep: dict[str, Any]) -> str:
    return (
        f"TITLE:\n{ep['title']}\n\n"
        f"DESCRIPTION:\n{ep['description']}\n\n"
        f"TAGS:\n{ep['tagsCsv']}\n\n"
        f"VIDEO:\n{ep['mp4Path']}\n"
        f"THUMBNAIL:\n{ep['thumbPath']}\n"
    )


def _format_archive_days(days: float) -> str:
    if days == int(days):
        n = int(days)
        return f"{n} day" if n == 1 else f"{n} days"
    return f"{days:g} days"


def build_tui_app(
    results_dir: Path,
    *,
    auto_archive: bool = True,
    archive_days: float = DEFAULT_ARCHIVE_DAYS,
):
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
            width: 78;
            height: auto;
            max-height: 84%;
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
                ("Enter", "Unarchive selected .tar.zst episode (no-op if active)"),
                ("t / d / g / a", "Copy Title, Description, Tags, or Full Bundle"),
                ("p", "Copy final_video.mp4 path to clipboard"),
                ("x  or  Delete", "Permanently delete selected folder or .tar.zst archive"),
                ("o", "Reveal episode folder / MP4 / archive in file manager"),
                ("r", "Regenerate 08_youtube_upload.json via Step 08 script"),
                ("/  (Esc to clear)", "Live-filter episodes by title or slug"),
                ("?  /  q", "Toggle this help dialog / Quit"),
            ]
            for k, desc in rows:
                lines.append(f"  {k:<22}", style=f"bold {MOCHA['lavender']}")
                lines.append(f"  {desc}\n", style=MOCHA["text"])
            days_lbl = _format_archive_days(archive_days)
            lines.append(
                f"\n  Auto-archive: folders idle > {days_lbl} compress in a detached background process\n"
                f"  (.tar.zst, zstd -{ARCHIVE_ZSTD_LEVEL}) that keeps finishing even if you quit the TUI.\n",
                style=MOCHA["teal"],
            )
            lines.append("  Press Esc or ? to close", style=MOCHA["subtext"])
            box.update(lines)
            yield box

    class ConfirmDeleteModal(ModalScreen[bool]):
        BINDINGS = [
            Binding("y", "confirm", "Confirm Delete"),
            Binding("n", "cancel", "Cancel"),
            Binding("escape", "cancel", "Cancel"),
            Binding("q", "cancel", "Cancel"),
        ]

        CSS = f"""
        ConfirmDeleteModal {{
            align: center middle;
            background: rgba(17, 17, 27, 0.82);
        }}
        #delete-box {{
            width: 72;
            height: auto;
            background: {MOCHA['base']};
            border: round {MOCHA['red']};
            border-title-color: {MOCHA['red']};
            border-title-style: bold;
            padding: 1 2;
        }}
        """

        def __init__(self, ep: dict[str, Any], size_label: str) -> None:
            super().__init__()
            self._ep = ep
            self._size_label = size_label

        def compose(self) -> ComposeResult:
            box = Static(id="delete-box")
            kind = "Archived File (.tar.zst)" if self._ep["archived"] else "Episode Folder"
            target_path = self._ep["archivePath"] if self._ep["archived"] else self._ep["dir"]
            box.border_title = " Confirm Permanent Delete "

            lines = Text()
            lines.append("Permanently delete this episode from disk?\n\n", style=f"bold {MOCHA['red']}")
            lines.append("  Type   ", style=MOCHA["subtext"])
            lines.append(f"{kind}\n", style=f"bold {MOCHA['peach']}")
            lines.append("  Slug   ", style=MOCHA["subtext"])
            lines.append(f"{self._ep['slug']}\n", style=MOCHA["text"])
            lines.append("  Title  ", style=MOCHA["subtext"])
            lines.append(f"{self._ep['title']}\n", style=MOCHA["text"])
            lines.append("  Size   ", style=MOCHA["subtext"])
            lines.append(f"{self._size_label}\n", style=MOCHA["blue"])
            lines.append("  Path   ", style=MOCHA["subtext"])
            lines.append(f"{target_path}\n\n", style=MOCHA["subtext"])
            lines.append("  This cannot be undone.\n\n", style=MOCHA["yellow"])
            lines.append("  [y] ", style=f"bold {MOCHA['base']} on {MOCHA['red']}")
            lines.append(" Delete permanently    ", style=MOCHA["text"])
            lines.append(" [n / Esc] ", style=f"bold {MOCHA['lavender']} on {MOCHA['border']}")
            lines.append(" Cancel", style=MOCHA["subtext"])
            box.update(lines)
            yield box

        def action_confirm(self) -> None:
            self.dismiss(True)

        def action_cancel(self) -> None:
            self.dismiss(False)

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
            Binding("enter", "enter_action", "Unarchive", show=False),
            Binding("t", "copy_field('title')", "Title", show=False),
            Binding("d", "copy_field('description')", "Description", show=False),
            Binding("g", "copy_field('tags')", "Tags", show=False),
            Binding("a", "copy_field('all')", "All", show=False),
            Binding("p", "copy_field('mp4')", "Path", show=False),
            Binding("x", "request_delete", "Delete", show=False),
            Binding("delete", "request_delete", "Delete", show=False),
            Binding("o", "open_folder", "Open", show=False),
            Binding("r", "rebuild_metadata", "Rebuild", show=False),
            Binding("/", "open_filter", "Find", show=False),
            Binding("escape", "clear_filter", "Clear", show=False),
            Binding("?", "show_help", "Help", show=False),
        ]

        TAB_NAMES = ["Overview", "Description", "Tags & Chapters", "Files & JSON"]

        def __init__(
            self,
            target_results_dir: Path,
            *,
            enable_auto_archive: bool = True,
            idle_archive_days: float = DEFAULT_ARCHIVE_DAYS,
        ) -> None:
            super().__init__()
            self.results_dir = target_results_dir
            self.auto_archive_enabled = enable_auto_archive
            self.archive_days = idle_archive_days
            self.upload_script = resolve_upload_script(target_results_dir)
            self.all_episodes = load_episodes(target_results_dir)
            self.filtered_episodes = list(self.all_episodes)
            self.selected_idx = 0
            self.active_tab = 0
            self.focus_pane = 0  # 0 = episodes table, 1 = inspector
            self.filter_query = ""
            self.clipboard_info = detect_clipboard_backend()
            self.archive_backend = detect_archive_backend()
            self.last_action_msg = "t/d/g/a copy · Enter unarchives\nx deletes selected episode"
            self.last_action_ok = True
            self.is_working = False
            self.busy_slugs: set[str] = set()
            self._bg_archiving_slug: str | None = None
            self._bg_last_archived_count = 0
            self._bg_watching = False
            self._io_lock = threading.Lock()

        def compose(self) -> ComposeResult:
            yield Static(id="top-bar")
            yield Static(id="tab-bar")
            with Horizontal(id="kpi-row"):
                c1 = Static(id="kpi-episode", classes="kpi-card")
                c1.border_title = " Episode "
                c2 = Static(id="kpi-runtime", classes="kpi-card")
                c2.border_title = " Runtime & Assets "
                c3 = Static(id="kpi-meta", classes="kpi-card")
                c3.border_title = " Metadata & Archive "
                c4 = Static(id="kpi-action", classes="kpi-card")
                c4.border_title = " Clipboard & Status "
                yield c1
                yield c2
                yield c3
                yield c4
            filter_input = Input(
                placeholder="Filter episodes by title or slug (Enter to apply, Esc to clear)...",
                id="filter-bar",
            )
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
            self.set_interval(0.5, self._poll_bg_archive_status)
            table.focus()
            if self.auto_archive_enabled and self.archive_days > 0:
                self.run_worker(self._launch_bg_archiver_worker, thread=True, exclusive=False, name="spawn-archiver")

        def on_unmount(self) -> None:
            # Detached background archiver intentionally keeps running until finished!
            pass

        def current_episode(self) -> dict[str, Any] | None:
            if 0 <= self.selected_idx < len(self.filtered_episodes):
                return self.filtered_episodes[self.selected_idx]
            return None

        def _reload_episodes_preserving_selection(self, preferred_slug: str | None = None) -> None:
            if preferred_slug is None:
                cur = self.current_episode()
                preferred_slug = cur["slug"] if cur else None
            self.all_episodes = load_episodes(self.results_dir)
            q = self.filter_query.lower()
            if not q:
                self.filtered_episodes = list(self.all_episodes)
            else:
                self.filtered_episodes = [
                    e for e in self.all_episodes if q in e["title"].lower() or q in e["slug"].lower()
                ]
            if preferred_slug and self.filtered_episodes:
                matched_idx = next(
                    (i for i, e in enumerate(self.filtered_episodes) if e["slug"] == preferred_slug),
                    None,
                )
                if matched_idx is not None:
                    self.selected_idx = matched_idx
                else:
                    self.selected_idx = max(0, min(self.selected_idx, len(self.filtered_episodes) - 1))
            elif self.filtered_episodes:
                self.selected_idx = max(0, min(self.selected_idx, len(self.filtered_episodes) - 1))
            else:
                self.selected_idx = 0
            self._populate_table()
            self._refresh_all()

        def _launch_bg_archiver_worker(self) -> None:
            try:
                started, reason = spawn_background_archiver(self.results_dir, archive_days=self.archive_days)
            except Exception as exc:
                self.call_from_thread(self._set_status, False, False, f"Bg archiver err:\n{str(exc)[:28]}")
                return
            if reason == "no-backend":
                self.call_from_thread(self._set_status, False, False, "zstd unavailable:\ncannot auto-archive")
                return
            if started:
                self.call_from_thread(self._on_bg_archiver_started, reason)

        def _on_bg_archiver_started(self, reason: str) -> None:
            self._bg_watching = True
            self._bg_last_archived_count = 0
            self.is_working = True
            label = "Resumed bg archiving" if reason == "attached" else "Archiving idle folders"
            self.last_action_msg = f"{label}\n(bg zstd -{ARCHIVE_ZSTD_LEVEL}; safe to quit)"
            self._render_kpis()
            self._poll_bg_archive_status()

        def _poll_bg_archive_status(self) -> None:
            status = read_archive_status(self.results_dir)
            if not status:
                if self._bg_watching:
                    self._bg_watching = False
                    if self._bg_archiving_slug:
                        self.busy_slugs.discard(self._bg_archiving_slug)
                        self._bg_archiving_slug = None
                    self.is_working = bool(self.busy_slugs)
                    self._reload_episodes_preserving_selection()
                return

            state = status.get("state")
            if state == "running":
                self._bg_watching = True
                cur_slug = status.get("currentSlug")
                idx = int(status.get("index", 0))
                total = int(status.get("total", 0))
                arch_cnt = int(status.get("archivedCount", 0))

                slug_changed = cur_slug != self._bg_archiving_slug
                if self._bg_archiving_slug and self._bg_archiving_slug != cur_slug:
                    self.busy_slugs.discard(self._bg_archiving_slug)
                if cur_slug:
                    self.busy_slugs.add(cur_slug)
                self._bg_archiving_slug = cur_slug

                self.is_working = True
                self.last_action_ok = True
                if cur_slug and total > 0:
                    self.last_action_msg = f"Archiving {idx}/{total} (bg):\n{cur_slug[:26]}"
                else:
                    self.last_action_msg = f"Archiving in bg ({arch_cnt}/{total})\n(safe to quit TUI)"

                if arch_cnt != self._bg_last_archived_count:
                    self._bg_last_archived_count = arch_cnt
                    self._reload_episodes_preserving_selection()
                elif slug_changed:
                    self._populate_table()
                    self._render_kpis()
                    self._render_inspector()
                else:
                    self._render_kpis()
                return

            if state in ("done", "error"):
                if self._bg_archiving_slug:
                    self.busy_slugs.discard(self._bg_archiving_slug)
                    self._bg_archiving_slug = None
                self._bg_watching = False
                self.is_working = bool(self.busy_slugs)
                arch_cnt = int(status.get("archivedCount", 0))
                total = int(status.get("total", 0))
                errors = status.get("errors") or []
                if errors:
                    first_err = errors[0].get("error", "unknown") if isinstance(errors[0], dict) else str(errors[0])
                    self.last_action_ok = False
                    self.last_action_msg = f"Archive err ({arch_cnt}/{total}):\n{first_err[:28]}"
                elif arch_cnt > 0:
                    days_lbl = _format_archive_days(self.archive_days)
                    self.last_action_ok = True
                    self.last_action_msg = f"Auto-archived {arch_cnt} folder(s)\n(idle > {days_lbl}, zstd -{ARCHIVE_ZSTD_LEVEL})"
                _clear_archive_status(self.results_dir)
                self._reload_episodes_preserving_selection()

        def _unarchive_worker(self, slug: str, archive_path: Path) -> None:
            self.call_from_thread(self._mark_slug_busy, slug, True)
            self.call_from_thread(self._set_status, True, True, f"Unarchiving .tar.zst:\n{slug[:26]}")
            try:
                with self._io_lock:
                    unarchive_episode_file(archive_path)
                days_lbl = _format_archive_days(self.archive_days)
                self.call_from_thread(
                    self._finish_unarchive,
                    slug,
                    True,
                    f"Unarchived {slug[:18]}...\n(re-archives after {days_lbl})",
                )
            except Exception as exc:
                self.call_from_thread(
                    self._finish_unarchive,
                    slug,
                    False,
                    f"Unarchive failed:\n{str(exc)[:28]}",
                )
            finally:
                self.call_from_thread(self._mark_slug_busy, slug, False)

        def _mark_slug_busy(self, slug: str, busy: bool) -> None:
            if busy:
                self.busy_slugs.add(slug)
            else:
                self.busy_slugs.discard(slug)
            self._populate_table()
            self._render_inspector()

        def _set_working(self, working: bool) -> None:
            self.is_working = working
            self._render_kpis()

        def _set_status(self, ok: bool, working: bool, msg: str) -> None:
            self.last_action_ok = ok
            self.is_working = working
            self.last_action_msg = msg
            self._render_kpis()

        def _finish_unarchive(self, slug: str, ok: bool, msg: str) -> None:
            self.last_action_ok = ok
            self.is_working = False
            self.last_action_msg = msg
            self._reload_episodes_preserving_selection(preferred_slug=slug)

        def _populate_table(self) -> None:
            table = self.query_one("#episodes-table", DataTable)
            table.clear()
            for ep in self.filtered_episodes:
                is_busy = ep["slug"] in self.busy_slugs
                if is_busy:
                    status_label = "Unarchiving…" if ep["archived"] else "Archiving…"
                    status_col = MOCHA["peach"]
                elif ep["archived"]:
                    status_label = "Archived"
                    status_col = MOCHA["lavender"]
                elif ep["status"] == "Ready":
                    status_label = "Ready"
                    status_col = MOCHA["green"]
                elif ep["status"] == "Over Cap":
                    status_label = "Over Cap"
                    status_col = MOCHA["red"]
                else:
                    status_label = ep["status"]
                    status_col = MOCHA["yellow"]

                title_short = ep["title"][:28] + ("…" if len(ep["title"]) > 28 else "")
                title_style = MOCHA["subtext"] if ep["archived"] else MOCHA["text"]
                dur_style = MOCHA["subtext"] if ep["archived"] else MOCHA["blue"]
                table.add_row(
                    Text(ep["date"][5:] if len(ep["date"]) == 10 else ep["date"], style=MOCHA["subtext"]),
                    Text(title_short, style=title_style),
                    Text(format_mmss(ep["durationSec"]), style=dur_style),
                    Text(status_label, style=f"bold {status_col}"),
                )
            if self.filtered_episodes:
                self.selected_idx = max(0, min(self.selected_idx, len(self.filtered_episodes) - 1))
                table.move_cursor(row=self.selected_idx)

        def _render_top_bar(self) -> None:
            ready_cnt = sum(1 for e in self.all_episodes if e["status"] == "Ready")
            archived_cnt = sum(1 for e in self.all_episodes if e["archived"])
            active_cnt = len(self.all_episodes) - archived_cnt
            total_cnt = len(self.all_episodes)
            clip_name = self.clipboard_info[0] if self.clipboard_info else "none"
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            left = Text()
            left.append_text(pill("POPCAT STUDIO", MOCHA["base"], MOCHA["mauve"]))
            left.append(" ", style=MOCHA["base"])
            if total_cnt == 0:
                left.append_text(pill("EMPTY", MOCHA["base"], MOCHA["red"]))
            elif active_cnt == 0 and archived_cnt > 0:
                left.append_text(pill(f"{archived_cnt} ARCHIVED", MOCHA["base"], MOCHA["lavender"]))
            elif ready_cnt == active_cnt and active_cnt > 0:
                left.append_text(pill("READY", MOCHA["base"], MOCHA["green"]))
            else:
                left.append_text(pill(f"{ready_cnt}/{active_cnt} READY", MOCHA["base"], MOCHA["yellow"]))
            left.append("  Episodes ", style=MOCHA["subtext"])
            left.append(f"{total_cnt}", style=f"bold {MOCHA['text']}")
            if archived_cnt > 0:
                left.append(f" ({archived_cnt} arch)", style=MOCHA["lavender"])
            left.append("  Dir ", style=MOCHA["subtext"])
            dir_str = str(self.results_dir)
            if len(dir_str) > 36:
                dir_str = "…" + dir_str[-35:]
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

            days_lbl = _format_archive_days(self.archive_days)

            if ep["archived"]:
                t1 = Text()
                t1.append("Slug    ", style=MOCHA["subtext"])
                slug_s = ep["slug"][:24] + ("…" if len(ep["slug"]) > 24 else "")
                t1.append(f"{slug_s}\n", style=MOCHA["peach"])
                t1.append("Status  ", style=MOCHA["subtext"])
                t1.append("Archived\n", style=f"bold {MOCHA['lavender']}")
                t1.append("File    ", style=MOCHA["subtext"])
                t1.append(f".tar.zst (zstd -{ARCHIVE_ZSTD_LEVEL})", style=MOCHA["blue"])
                c1.update(t1)

                t2 = Text()
                t2.append("Archive ", style=MOCHA["subtext"])
                t2.append(f"{format_bytes(ep['archiveSizeBytes'])}\n", style=f"bold {MOCHA['blue']}")
                t2.append("Codec   ", style=MOCHA["subtext"])
                t2.append(f"zstd level {ARCHIVE_ZSTD_LEVEL}\n", style=MOCHA["teal"])
                t2.append("Policy  ", style=MOCHA["subtext"])
                t2.append(f"Idle > {days_lbl}", style=MOCHA["subtext"])
                c2.update(t2)

                t3 = Text()
                t3.append("State   ", style=MOCHA["subtext"])
                t3.append("Compressed\n", style=f"bold {MOCHA['lavender']}")
                t3.append("Restore ", style=MOCHA["subtext"])
                t3.append("Press Enter\n", style=f"bold {MOCHA['green']}")
                t3.append("Re-pack ", style=MOCHA["subtext"])
                t3.append(f"After {days_lbl} idle", style=MOCHA["subtext"])
                c3.update(t3)
            else:
                status_col = (
                    MOCHA["green"]
                    if ep["status"] == "Ready"
                    else MOCHA["red"]
                    if ep["status"] == "Over Cap"
                    else MOCHA["yellow"]
                )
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
            if self.is_working:
                t4.append("Working…\n", style=f"bold {MOCHA['peach']}")
            elif self.last_action_ok:
                t4.append("OK\n", style=f"bold {MOCHA['green']}")
            else:
                t4.append("Warning\n", style=f"bold {MOCHA['red']}")
            t4.append(self.last_action_msg, style=MOCHA["text"])
            c4.update(t4)

        def _render_inspector(self) -> None:
            ep = self.current_episode()
            panel = self.query_one("#inspector-panel", Vertical)
            body = self.query_one("#inspector-body", Static)

            if not ep:
                panel.border_title = f" {self.TAB_NAMES[self.active_tab]} "
                body.update(
                    Text(
                        f"No episodes found in {self.results_dir}.\n"
                        "Pass --results-dir /path/to/Results or run Steps 01-08 to create an episode.",
                        style=MOCHA["subtext"],
                    )
                )
                return

            if ep["archived"]:
                panel.border_title = " Archived Episode "
                days_lbl = _format_archive_days(self.archive_days)
                out = Text()
                out.append_text(pill("ARCHIVED", MOCHA["base"], MOCHA["lavender"]))
                out.append("  ", style=MOCHA["base"])
                out.append(f"{ep['title']}\n\n", style=f"bold {MOCHA['text']}")

                if ep["slug"] in self.busy_slugs:
                    out.append("UNARCHIVING…\n", style=f"bold {MOCHA['peach']}")
                    out.append(f"  Extracting {ep['archivePath'].name} into Results/…\n\n", style=MOCHA["text"])
                else:
                    out.append("  Press ", style=MOCHA["text"])
                    out.append(" Enter ", style=f"bold {MOCHA['base']} on {MOCHA['green']}")
                    out.append(" to unarchive this episode\n\n", style=f"bold {MOCHA['green']}")

                out.append("ARCHIVE DETAILS\n", style=f"bold {MOCHA['subtext']}")
                out.append("  Slug         ", style=MOCHA["subtext"])
                out.append(f"{ep['slug']}\n", style=MOCHA["peach"])
                out.append("  Archive      ", style=MOCHA["subtext"])
                out.append(f"{ep['archivePath']}\n", style=MOCHA["blue"])
                out.append("  Size         ", style=MOCHA["subtext"])
                out.append(f"{format_bytes(ep['archiveSizeBytes'])}\n", style=MOCHA["teal"])
                out.append("  Compression  ", style=MOCHA["subtext"])
                out.append(f"tar + zstd level {ARCHIVE_ZSTD_LEVEL}\n", style=MOCHA["text"])
                if ep["archivedAt"]:
                    archived_str = datetime.fromtimestamp(ep["archivedAt"]).strftime("%Y-%m-%d %H:%M:%S")
                    out.append("  Archived At  ", style=MOCHA["subtext"])
                    out.append(f"{archived_str}\n", style=MOCHA["subtext"])

                out.append("\nAUTO-ARCHIVE POLICY\n", style=f"bold {MOCHA['subtext']}")
                out.append(
                    f"  Unarchiving restores the full episode folder so you can preview and copy\n"
                    f"  YouTube Studio metadata (t/d/g/a/p), open files (o), or rebuild Step 08 (r).\n"
                    f"  It will automatically archive back to .tar.zst after {days_lbl} without access.\n\n",
                    style=MOCHA["subtext"],
                )
                out.append("ACTIONS\n", style=f"bold {MOCHA['subtext']}")
                out.append("  Enter ", style=f"bold {MOCHA['lavender']}")
                out.append("Unarchive folder into Results/\n", style=MOCHA["text"])
                out.append("  o     ", style=f"bold {MOCHA['lavender']}")
                out.append("Reveal .tar.zst archive in file manager\n", style=MOCHA["text"])
                out.append("  x     ", style=f"bold {MOCHA['red']}")
                out.append("Permanently delete this archive from disk\n", style=MOCHA["text"])
                body.update(out)
                return

            panel.border_title = f" {self.TAB_NAMES[self.active_tab]} "
            out = Text()
            if self.active_tab == 0:
                out.append("PRIMARY TITLE  ", style=f"bold {MOCHA['subtext']}")
                out.append("(press t to copy)\n", style=MOCHA["mauve"])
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
                out.append(f"({len(desc)} chars, press d to copy)\n\n", style=MOCHA["mauve"])
                out.append(desc, style=MOCHA["text"])

            elif self.active_tab == 2:
                out.append("COMMA-SEPARATED TAGS  ", style=f"bold {MOCHA['subtext']}")
                out.append(f"({len(ep['tags'])} tags · {len(ep['tagsCsv'])}/500 chars · press g to copy)\n\n", style=MOCHA["mauve"])
                out.append(ep["tagsCsv"] or "(none)", style=MOCHA["teal"])
                out.append("\n\nCHAPTERS\n", style=f"bold {MOCHA['subtext']}")
                for ch in ep["chapters"]:
                    ts = ch.get("timestamp") or format_mmss(ch.get("startSec"))
                    lbl = ch.get("title") or ch.get("label") or ""
                    out.append(f"  {ts}  ", style=f"bold {MOCHA['blue']}")
                    out.append(f"{lbl}\n", style=MOCHA["text"])

            else:
                out.append("EPISODE FILES  ", style=f"bold {MOCHA['subtext']}")
                out.append("(press p to copy MP4 path, o to reveal, x to delete)\n\n", style=MOCHA["mauve"])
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
            ep = self.current_episode()
            if ep and ep["archived"]:
                dynamic = [
                    ("Tab", "Panel"),
                    ("Enter", "Unarchive"),
                    ("x", "Delete"),
                    ("/", "Find"),
                ]
                fixed = [
                    ("o", "Open"),
                    ("?", "Help"),
                    ("q", "Quit"),
                ]
            else:
                dynamic = [
                    ("Tab", "Panel"),
                    ("t", "Title"),
                    ("d", "Desc"),
                    ("g", "Tags"),
                    ("a", "All"),
                    ("x", "Delete"),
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
                self._render_shortcut_bar()

        @on(DataTable.RowSelected, "#episodes-table")
        def _on_row_selected(self, event: DataTable.RowSelected) -> None:
            if event.cursor_row is not None:
                self.selected_idx = event.cursor_row
            self._trigger_unarchive_if_archived()

        def action_enter_action(self) -> None:
            """Enter unarchives an archived episode, and does nothing on active entries."""
            if isinstance(self.focused, Input):
                return
            self._trigger_unarchive_if_archived()

        def _trigger_unarchive_if_archived(self) -> None:
            ep = self.current_episode()
            if not ep or not ep["archived"]:
                # Explicit no-op on non-archived entries
                return
            slug = ep["slug"]
            if slug in self.busy_slugs:
                return
            archive_path = ep["archivePath"]
            if not archive_path or not archive_path.is_file():
                self.last_action_ok = False
                self.last_action_msg = "Archive file missing"
                self._render_kpis()
                return
            self.run_worker(
                lambda: self._unarchive_worker(slug, archive_path),
                thread=True,
                exclusive=False,
                name=f"unarchive-{slug}",
            )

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

        def action_copy_field(self, field: str) -> None:
            ep = self.current_episode()
            if not ep:
                return
            if ep["archived"]:
                self.last_action_ok = False
                self.last_action_msg = "Episode is archived\nPress Enter to unarchive"
                self._render_kpis()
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
                if ok:
                    touch_folder_access(ep["dir"])
                    self.last_action_msg = f"Copied {label}\n({len(payload):,} chars via {info})"
                else:
                    self.last_action_msg = f"Copy failed: {info}"
            self._render_kpis()

        def action_request_delete(self) -> None:
            if isinstance(self.focused, Input):
                return
            ep = self.current_episode()
            if not ep:
                return
            if ep["slug"] in self.busy_slugs:
                self.last_action_ok = False
                self.last_action_msg = "Episode is busy\nWait for archive task"
                self._render_kpis()
                return
            if ep["archived"]:
                size_label = format_bytes(ep["archiveSizeBytes"])
            else:
                size_label = format_bytes(compute_dir_size(ep["dir"]))

            def _on_confirm(confirmed: bool | None) -> None:
                if not confirmed:
                    return
                with self._io_lock:
                    try:
                        msg = delete_episode_from_disk(self.results_dir, ep)
                        self.last_action_ok = True
                        self.last_action_msg = msg
                    except Exception as exc:
                        self.last_action_ok = False
                        self.last_action_msg = f"Delete failed:\n{str(exc)[:28]}"
                self._reload_episodes_preserving_selection(preferred_slug=None)

            self.push_screen(ConfirmDeleteModal(ep, size_label), _on_confirm)

        def action_open_folder(self) -> None:
            ep = self.current_episode()
            if not ep:
                return
            if ep["archived"]:
                target = ep["archivePath"]
            else:
                touch_folder_access(ep["dir"])
                target = ep["mp4Path"] if ep["hasMp4"] else ep["dir"]
            ok, info = reveal_in_file_manager(target)
            self.last_action_ok = ok
            self.last_action_msg = f"Opened in {info}" if ok else f"Open failed: {info}"
            self._render_kpis()

        def action_rebuild_metadata(self) -> None:
            ep = self.current_episode()
            if not ep:
                return
            if ep["archived"]:
                self.last_action_ok = False
                self.last_action_msg = "Episode is archived\nPress Enter to unarchive"
                self._render_kpis()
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
                touch_folder_access(ep["dir"])
                self.last_action_ok = True
                self.last_action_msg = f"Rebuilt {ep['slug'][:18]}…"
                self._reload_episodes_preserving_selection(preferred_slug=ep["slug"])
            else:
                err = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["unknown error"]
                self.last_action_ok = False
                self.last_action_msg = f"Rebuild err:\n{err[0][:28]}"
                self._render_kpis()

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

    return PopcatExportApp(results_dir, enable_auto_archive=auto_archive, idle_archive_days=archive_days)


def run_tui(
    results_dir: Path,
    *,
    auto_archive: bool = True,
    archive_days: float = DEFAULT_ARCHIVE_DAYS,
) -> None:
    app = build_tui_app(results_dir, auto_archive=auto_archive, archive_days=archive_days)
    app.run()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Popcat Studio Export TUI — browse episodes, auto-archive idle folders (.tar.zst), and copy YouTube Studio metadata."
    )
    parser.add_argument(
        "--results-dir",
        default=None,
        help="Path to Results/ folder (defaults to $POPCAT_RESULTS_DIR or OS app data directory).",
    )
    parser.add_argument(
        "--archive-days",
        type=float,
        default=None,
        help=f"Auto-archive folders idle for at least N days (default: {DEFAULT_ARCHIVE_DAYS:g}, or $POPCAT_ARCHIVE_DAYS).",
    )
    parser.add_argument(
        "--no-archive",
        action="store_true",
        help="Disable automatic zstd-19 archiving of idle folders on startup.",
    )
    parser.add_argument(
        "--archive",
        action="store_true",
        help="Run a one-shot auto-archive pass for idle folders and exit (non-interactive).",
    )
    parser.add_argument(
        "--archive-daemon",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--unarchive",
        default=None,
        metavar="SLUG",
        help="Unarchive a matching .tar.zst episode and exit (non-interactive).",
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
    archive_days = resolve_archive_days(args.archive_days)

    if args.archive_daemon:
        sys.exit(run_archive_daemon(results_dir, archive_days=archive_days))

    if args.archive:
        archived, errors = auto_archive_stale_episodes(results_dir, archive_days=archive_days)
        print(
            json.dumps(
                {
                    "resultsDir": str(results_dir),
                    "archiveDays": archive_days,
                    "zstdLevel": ARCHIVE_ZSTD_LEVEL,
                    "archivedCount": len(archived),
                    "archived": archived,
                    "errors": [{"slug": s, "error": e} for s, e in errors],
                },
                indent=2,
            )
        )
        if errors:
            sys.exit(1)
        return

    if args.unarchive:
        episodes = load_episodes(results_dir)
        q = args.unarchive.strip().lower()
        matches = [
            e
            for e in episodes
            if e["archived"] and (q == e["slug"].lower() or q in e["slug"].lower() or q in e["title"].lower())
        ]
        if not matches:
            print(f"No archived episode matching '{args.unarchive}' in {results_dir}", file=sys.stderr)
            sys.exit(1)
        ep = matches[0]
        restored = unarchive_episode_file(ep["archivePath"])
        print(f"Unarchived {ep['slug']} -> {restored}")
        return

    episodes = load_episodes(results_dir)

    if args.list:
        summary = [
            {
                "slug": e["slug"],
                "title": e["title"],
                "durationSec": e["durationSec"],
                "status": e["status"],
                "archived": e["archived"],
                "archivePath": str(e["archivePath"]) if e["archived"] else None,
                "archiveSizeBytes": e["archiveSizeBytes"],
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
            matches = [
                e
                for e in episodes
                if args.episode.lower() in e["slug"].lower() or args.episode.lower() in e["title"].lower()
            ]
            if not matches:
                print(f"No episode matching '{args.episode}' in {results_dir}", file=sys.stderr)
                sys.exit(1)
            ep = matches[0]
        if ep["archived"]:
            print(
                f"Episode '{ep['slug']}' is archived ({ep['archivePath']}). "
                f"Unarchive first via Enter in the TUI or `--unarchive {ep['slug']}`.",
                file=sys.stderr,
            )
            sys.exit(1)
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
        touch_folder_access(ep["dir"])
        print(f"Copied {args.copy} ({len(payload)} chars via {info}) for {ep['slug']}")
        return

    run_tui(results_dir, auto_archive=not args.no_archive, archive_days=archive_days)


if __name__ == "__main__":
    main()
