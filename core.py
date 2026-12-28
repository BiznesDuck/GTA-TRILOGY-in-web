"""Core logic for GTA Trilogy Launcher (v2.1).

Handles persistent %APPDATA% storage (so URLs, settings, stats, and saves
survive rebuilds and moving the .exe), smart URL normalization, browser
discovery (Edge / Chrome / Opera GX), isolated profile launching, and
ZIP backup / restore operations.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
import urllib.error
import urllib.request
from urllib.parse import urlparse

if sys.platform == "win32":
    import winreg
else:
    winreg = None  # type: ignore[assignment]

APP_NAME = "GTA Trilogy Launcher"
APP_VERSION = "2.1.0"

GAME_ORDER = ("gta3", "gtavc", "gtasa")

# Regenerable browser caches excluded during fast backup mode.
# Game saves (IndexedDB, Local Storage, File System, OPFS, Storage, Cookies)
# are ALWAYS preserved.
CACHE_DIR_NAMES = {
    "cache",
    "cache2",
    "code cache",
    "gpucache",
    "shadercache",
    "grshadercache",
    "dawncache",
    "dawngraphitecache",
    "dawnwebgpucache",
    "crashpad",
    "browsermetrics",
    "safebrowsing",
    "optimization_guide_model_store",
    "component_crx_cache",
}

TRANSIENT_LOCK_FILES = {
    "lockfile",
    "singletonlock",
    "singletoncookie",
    "singletonsocket",
    "parent.lock",
}


def get_portable_dir() -> Path:
    """Return directory containing the running script or frozen executable."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_base_dir() -> Path:
    """Return the single persistent user data directory for config, profiles, and backups.

    Using %APPDATA%\\GTA_Trilogy_Launcher ensures URLs, settings, stats, and saves
    survive PyInstaller rebuilds and are shared between launcher.py and
    GTA_Trilogy_Launcher.exe regardless of where the .exe is moved.
    """
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            data_dir = Path(appdata) / "GTA_Trilogy_Launcher"
            data_dir.mkdir(parents=True, exist_ok=True)
            return data_dir
    return get_portable_dir()


def get_resource_path(relative_path: str) -> Path:
    """Return path to a bundled read-only resource (supports PyInstaller)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / relative_path
    return Path(__file__).resolve().parent / relative_path


def default_config() -> dict[str, Any]:
    return {
        "browser": "auto",
        "browser_path": "",
        "fullscreen": True,
        "profiles_dir": "profiles",
        "backups_dir": "backups",
        "last_selected": "gtasa",
        "games": {
            "gta3": {
                "title": "Grand Theft Auto III",
                "short_title": "GTA III",
                "subtitle": "Liberty City • 2001",
                "url": "",
                "note": "Wklej swój link URL w zakładce Linki URL, aby uruchomić grę.",
                "year": 2001,
                "last_played": None,
                "play_count": 0,
            },
            "gtavc": {
                "title": "Grand Theft Auto: Vice City",
                "short_title": "GTA: Vice City",
                "subtitle": "Vice City • 2002",
                "url": "",
                "note": "Projekt przeglądarkowej wersji Vice City może nie wyjść — jak wyjdzie, dam update!",
                "year": 2002,
                "last_played": None,
                "play_count": 0,
            },
            "gtasa": {
                "title": "Grand Theft Auto: San Andreas",
                "short_title": "GTA: San Andreas",
                "subtitle": "San Andreas • 2004",
                "url": "",
                "note": "Wklej swój link URL w zakładce Linki URL, aby uruchomić grę.",
                "year": 2004,
                "last_played": None,
                "play_count": 0,
            },
        },
    }


def _deep_merge_defaults(target: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for key, default_val in defaults.items():
        if key not in target:
            merged[key] = default_val
        elif isinstance(default_val, dict) and isinstance(target[key], dict):
            merged[key] = _deep_merge_defaults(target[key], default_val)
        else:
            merged[key] = target[key]
    for key, val in target.items():
        if key not in merged:
            merged[key] = val
    return merged


def _normalize_config(raw: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    merged = _deep_merge_defaults(raw, defaults)
    if merged.get("last_selected") not in GAME_ORDER:
        merged["last_selected"] = "gtasa"
    if merged.get("browser") not in {"auto", "opera", "edge", "chrome", "custom"}:
        merged["browser"] = "auto"
    if not isinstance(merged.get("fullscreen"), bool):
        merged["fullscreen"] = True
    for gid in GAME_ORDER:
        game = merged["games"].get(gid, {})
        url = game.get("url", "")
        game["url"] = str(url).strip() if url is not None else ""
        if not isinstance(game.get("play_count"), int):
            game["play_count"] = 0
        merged["games"][gid] = game
    return merged


def get_config_path() -> Path:
    return get_base_dir() / "config.json"


def load_config() -> tuple[dict[str, Any], str | None]:
    """Load persistent config.json, migrating a legacy local config if present."""
    cfg_path = get_config_path()
    defaults = default_config()
    if not cfg_path.exists():
        legacy_path = get_portable_dir() / "config.json"
        if legacy_path.exists() and legacy_path.resolve() != cfg_path.resolve():
            try:
                legacy_raw = json.loads(legacy_path.read_text(encoding="utf-8"))
                if isinstance(legacy_raw, dict):
                    migrated = _normalize_config(legacy_raw, defaults)
                    save_config(migrated)
                    return migrated, None
            except Exception:
                pass
        save_config(defaults)
        return defaults, None

    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("config.json nie jest obiektem JSON")
    except Exception as exc:
        backup_path = cfg_path.with_suffix(".json.bak")
        try:
            shutil.copy2(cfg_path, backup_path)
        except OSError:
            pass
        save_config(defaults)
        return (
            defaults,
            f"Plik config.json był uszkodzony ({exc}). Przywrócono domyślne ustawienia.",
        )

    return _normalize_config(raw, defaults), None


def save_config(cfg: dict[str, Any]) -> None:
    cfg_path = get_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = cfg_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_path.replace(cfg_path)


def validate_url(url: str) -> tuple[bool, str]:
    """Validate and normalize any http/https game URL.

    Empty string is allowed (means 'Wkrótce').
    Automatically adds https:// when the user pastes a link without a scheme.
    """
    cleaned = url.strip()
    if not cleaned:
        return True, ""
    if "://" not in cleaned:
        cleaned = "https://" + cleaned
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False, "Podaj poprawny adres URL (np. https://strona.pl/gta)."
    host = parsed.hostname or ""
    if "." not in host and host not in {"localhost", "127.0.0.1"}:
        return False, "Podaj poprawny adres URL (np. https://strona.pl/gta)."
    return True, cleaned


def check_url_status(url: str, timeout: float = 4.0) -> tuple[str, str]:
    """Check whether a URL responds over HTTP(S).

    Returns (status_kind, polish_message) where status_kind is
    'ok' | 'warn' | 'error'.
    """
    ok, normalized = validate_url(url)
    if not ok:
        return "error", normalized
    if not normalized:
        return "warn", "Puste pole — status: Wkrótce."

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(normalized, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = getattr(resp, "status", 200)
                return "ok", f"Poprawny link — strona odpowiada (HTTP {code})."
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403, 405, 429}:
                return "warn", f"Serwer odpowiada (HTTP {exc.code}) — w przeglądarce powinno działać."
            if exc.code == 404:
                return "error", "Strona nie istnieje (błąd HTTP 404)."
            return "warn", f"Odpowiedź serwera: HTTP {exc.code}."
        except urllib.error.URLError as exc:
            if method == "HEAD":
                continue
            return "error", f"Nie udało się połączyć ze stroną ({exc.reason})."
        except Exception as exc:
            if method == "HEAD":
                continue
            return "error", f"Błąd sprawdzania linku: {exc}"
    return "error", "Nie udało się połączyć ze stroną."


def _resolve_dir(raw_path: str, fallback_name: str) -> Path:
    value = (raw_path or fallback_name).strip()
    path = Path(value)
    if not path.is_absolute():
        path = get_base_dir() / path
    return path


def get_profiles_root(cfg: dict[str, Any]) -> Path:
    return _resolve_dir(str(cfg.get("profiles_dir", "profiles")), "profiles")


def get_game_profile_dir(cfg: dict[str, Any], game_id: str) -> Path:
    return get_profiles_root(cfg) / game_id


def get_backups_dir(cfg: dict[str, Any]) -> Path:
    return _resolve_dir(str(cfg.get("backups_dir", "backups")), "backups")


def get_dir_size_bytes(directory: Path) -> tuple[int, int]:
    if not directory.exists():
        return 0, 0
    total = 0
    count = 0
    for root, _dirs, files in os.walk(directory):
        for name in files:
            fp = Path(root) / name
            try:
                total += fp.stat().st_size
                count += 1
            except OSError:
                continue
    return total, count


def format_size(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB")
    size = float(num_bytes)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{num_bytes} B"


def format_last_played(iso_str: str | None) -> str:
    if not iso_str:
        return "Jeszcze nie uruchamiano"
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%d.%m.%Y, %H:%M")
    except ValueError:
        return iso_str


@dataclass(frozen=True)
class BrowserInfo:
    key: str
    name: str
    path: Path


def _query_app_path(exe_name: str) -> list[Path]:
    found: list[Path] = []
    if winreg is None:
        return found
    subkey = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | view) as key:
                    val, _ = winreg.QueryValueEx(key, None)
                    if val:
                        p = Path(str(val).strip('"'))
                        if p.is_file():
                            found.append(p)
            except OSError:
                continue
    return found


def _expand_candidates(patterns: list[str]) -> list[Path]:
    results: list[Path] = []
    seen: set[str] = set()
    for raw in patterns:
        expanded = os.path.expandvars(raw)
        if not expanded or "%" in expanded:
            continue
        p = Path(expanded)
        norm = str(p).lower()
        if norm not in seen and p.is_file():
            seen.add(norm)
            results.append(p)
    return results


def _dedupe_paths(paths: list[Path]) -> list[Path]:
    unique: list[Path] = []
    seen: set[str] = set()
    for p in paths:
        norm = str(p.resolve() if p.exists() else p).lower()
        if norm not in seen and p.is_file():
            seen.add(norm)
            unique.append(p)
    return unique


def _find_opera_candidates() -> list[Path]:
    candidates = [
        r"%LOCALAPPDATA%\Programs\Opera GX\opera.exe",
        r"%LOCALAPPDATA%\Programs\Opera\opera.exe",
        r"%PROGRAMFILES%\Opera GX\opera.exe",
        r"%PROGRAMFILES%\Opera\opera.exe",
        r"%PROGRAMFILES(X86)%\Opera GX\opera.exe",
        r"%PROGRAMFILES(X86)%\Opera\opera.exe",
        r"%LOCALAPPDATA%\Programs\Opera GX\launcher.exe",
        r"%LOCALAPPDATA%\Programs\Opera\launcher.exe",
    ]
    paths = _expand_candidates(candidates)
    paths.extend(_query_app_path("opera.exe"))
    which_opera = shutil.which("opera")
    if which_opera:
        paths.append(Path(which_opera))
    deduped = _dedupe_paths(paths)
    deduped.sort(key=lambda p: 0 if p.name.lower() == "opera.exe" else 1)
    return deduped


def _find_edge_candidates() -> list[Path]:
    candidates = [
        r"%PROGRAMFILES(X86)%\Microsoft\Edge\Application\msedge.exe",
        r"%PROGRAMFILES%\Microsoft\Edge\Application\msedge.exe",
        r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe",
    ]
    paths = _expand_candidates(candidates)
    paths.extend(_query_app_path("msedge.exe"))
    which_edge = shutil.which("msedge")
    if which_edge:
        paths.append(Path(which_edge))
    return _dedupe_paths(paths)


def _find_chrome_candidates() -> list[Path]:
    candidates = [
        r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe",
        r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe",
        r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
    ]
    paths = _expand_candidates(candidates)
    paths.extend(_query_app_path("chrome.exe"))
    which_chrome = shutil.which("chrome")
    if which_chrome:
        paths.append(Path(which_chrome))
    return _dedupe_paths(paths)


def detect_browsers() -> dict[str, BrowserInfo]:
    found: dict[str, BrowserInfo] = {}
    opera = _find_opera_candidates()
    if opera:
        label = "Opera GX" if "opera gx" in str(opera[0]).lower() else "Opera"
        found["opera"] = BrowserInfo("opera", label, opera[0])
    edge = _find_edge_candidates()
    if edge:
        found["edge"] = BrowserInfo("edge", "Microsoft Edge", edge[0])
    chrome = _find_chrome_candidates()
    if chrome:
        found["chrome"] = BrowserInfo("chrome", "Google Chrome", chrome[0])
    return found


def resolve_browser(cfg: dict[str, Any]) -> BrowserInfo | None:
    choice = str(cfg.get("browser", "auto")).lower()
    custom_raw = str(cfg.get("browser_path", "")).strip()

    if choice == "custom":
        if custom_raw:
            p = Path(custom_raw)
            if p.is_file():
                return BrowserInfo("custom", p.stem, p)
        return None

    detected = detect_browsers()
    if choice in detected:
        return detected[choice]
    if choice == "auto":
        # Prefer browsers with native frameless --app=<url> support first;
        # Opera / Opera GX ignore --app= and fall back to positional URL + fullscreen.
        for key in ("edge", "chrome", "opera"):
            if key in detected:
                return detected[key]
    return None


def is_opera_browser(browser: BrowserInfo) -> bool:
    if browser.key == "opera":
        return True
    name_lower = browser.path.name.lower()
    path_lower = str(browser.path).lower()
    return "opera" in name_lower or "\\opera" in path_lower or "/opera" in path_lower


def build_launch_args(
    browser: BrowserInfo,
    url: str,
    profile_dir: Path,
    fullscreen: bool = True,
) -> list[str]:
    """Build Chromium flags tailored to the target browser."""
    args = [
        str(browser.path),
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-session-crashed-bubble",
        "--disable-features=Translate",
    ]
    if fullscreen:
        args.append("--start-fullscreen")

    if is_opera_browser(browser):
        args.append("--new-window")
        args.append(url)
    else:
        args.append(f"--app={url}")
    return args


def launch_game(
    cfg: dict[str, Any],
    game_id: str,
) -> tuple[subprocess.Popen[bytes], BrowserInfo, Path]:
    game = cfg.get("games", {}).get(game_id)
    if not game:
        raise RuntimeError(f"Nieznana gra: {game_id}")

    url = str(game.get("url", "")).strip()
    if not url:
        raise RuntimeError(
            f"{game.get('short_title', game_id)} nie ma jeszcze ustawionego linku URL (Wkrótce)."
        )
    ok, cleaned_url = validate_url(url)
    if not ok:
        raise RuntimeError(cleaned_url)

    browser = resolve_browser(cfg)
    if browser is None:
        selected = str(cfg.get("browser", "auto"))
        if selected == "custom":
            raise RuntimeError(
                "Nie znaleziono wskazanej przeglądarki. Sprawdź ścieżkę w Ustawieniach."
            )
        raise RuntimeError(
            "Nie wykryto przeglądarki Opera, Microsoft Edge ani Google Chrome.\n"
            "Możesz wskazać własny plik .exe w Ustawieniach."
        )

    profile_dir = get_game_profile_dir(cfg, game_id)
    profile_dir.mkdir(parents=True, exist_ok=True)

    args = build_launch_args(
        browser=browser,
        url=cleaned_url,
        profile_dir=profile_dir,
        fullscreen=bool(cfg.get("fullscreen", True)),
    )

    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

    try:
        proc = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
            close_fds=True,
        )
    except OSError as exc:
        raise RuntimeError(f"Nie udało się uruchomić przeglądarki:\n{exc}") from exc

    game["last_played"] = datetime.now().isoformat(timespec="seconds")
    game["play_count"] = int(game.get("play_count", 0)) + 1
    cfg["last_selected"] = game_id
    save_config(cfg)

    return proc, browser, profile_dir


@dataclass
class BackupResult:
    zip_path: Path
    files_archived: int
    files_skipped: int
    total_bytes_raw: int
    zip_size_bytes: int
    game_ids: list[str]


def _should_skip_relpath(rel_parts: tuple[str, ...], skip_cache: bool) -> bool:
    if not rel_parts:
        return True
    if rel_parts[-1].lower() in TRANSIENT_LOCK_FILES:
        return True
    if skip_cache:
        for part in rel_parts[:-1]:
            if part.lower() in CACHE_DIR_NAMES:
                return True
    return False


def create_saves_backup(
    cfg: dict[str, Any],
    output_zip: Path,
    game_ids: list[str] | None = None,
    skip_cache: bool = True,
    progress_callback: Callable[[str], None] | None = None,
) -> BackupResult:
    profiles_root = get_profiles_root(cfg)
    selected_ids = list(game_ids) if game_ids else list(GAME_ORDER)

    candidates: list[tuple[str, Path, Path]] = []
    for gid in selected_ids:
        pdir = profiles_root / gid
        if not pdir.exists():
            continue
        for root, dirs, files in os.walk(pdir):
            root_path = Path(root)
            rel_root = root_path.relative_to(pdir)
            if skip_cache:
                dirs[:] = [d for d in dirs if d.lower() not in CACHE_DIR_NAMES]
            for fname in files:
                rel_file = rel_root / fname
                if _should_skip_relpath(rel_file.parts, skip_cache=skip_cache):
                    continue
                candidates.append((gid, root_path / fname, Path("profiles") / gid / rel_file))

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = output_zip.with_suffix(output_zip.suffix + ".tmp")

    archived = 0
    skipped = 0
    raw_bytes = 0
    included_games: set[str] = set()

    try:
        with zipfile.ZipFile(tmp_zip, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            total = len(candidates)
            for idx, (gid, src_file, arc_path) in enumerate(candidates, start=1):
                if progress_callback and (idx == 1 or idx % 25 == 0 or idx == total):
                    progress_callback(f"Pakowanie plików: {idx}/{total}...")
                try:
                    stat = src_file.stat()
                    zf.write(src_file, arcname=arc_path.as_posix())
                    archived += 1
                    raw_bytes += stat.st_size
                    included_games.add(gid)
                except (PermissionError, OSError):
                    skipped += 1

            manifest = {
                "app": APP_NAME,
                "version": APP_VERSION,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "skip_cache": skip_cache,
                "games_requested": selected_ids,
                "games_included": sorted(included_games),
                "files_archived": archived,
                "files_skipped": skipped,
            }
            zf.writestr("backup_manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        tmp_zip.replace(output_zip)
    except Exception:
        if tmp_zip.exists():
            try:
                tmp_zip.unlink()
            except OSError:
                pass
        raise

    zip_size = output_zip.stat().st_size if output_zip.exists() else 0
    return BackupResult(
        zip_path=output_zip,
        files_archived=archived,
        files_skipped=skipped,
        total_bytes_raw=raw_bytes,
        zip_size_bytes=zip_size,
        game_ids=sorted(included_games),
    )


def restore_saves_backup(cfg: dict[str, Any], backup_zip: Path) -> tuple[int, list[str]]:
    """Safely restore profiles from a backup .zip (prevents Zip Slip)."""
    profiles_root = get_profiles_root(cfg).resolve()
    restored = 0
    restored_games: set[str] = set()

    with zipfile.ZipFile(backup_zip, mode="r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            parts = Path(member.filename).parts
            if len(parts) < 3 or parts[0].lower() != "profiles":
                continue
            gid = parts[1]
            if gid not in GAME_ORDER:
                continue
            target = (profiles_root / gid / Path(*parts[2:])).resolve()
            if profiles_root not in target.parents:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            restored += 1
            restored_games.add(gid)

    return restored, sorted(restored_games)


def list_backup_files(cfg: dict[str, Any]) -> list[tuple[Path, int, str]]:
    """Return existing .zip backups sorted newest-first as (path, size_bytes, formatted_date)."""
    bdir = get_backups_dir(cfg)
    if not bdir.exists():
        return []
    items: list[tuple[float, Path, int, str]] = []
    for entry in bdir.glob("*.zip"):
        if not entry.is_file():
            continue
        try:
            st = entry.stat()
            dt_str = datetime.fromtimestamp(st.st_mtime).strftime("%d.%m.%Y, %H:%M")
            items.append((st.st_mtime, entry, st.st_size, dt_str))
        except OSError:
            continue
    items.sort(key=lambda t: t[0], reverse=True)
    return [(p, sz, dt) for _, p, sz, dt in items]


def open_in_explorer(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
