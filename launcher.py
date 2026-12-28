"""GTA Trilogy Launcher v2.1 (Hydra-inspired pure-tkinter Edition).

Features persistent %APPDATA% config/profiles/backups storage, auto-saving
URL links, Opera GX positional URL support, Edge/Chrome --app mode,
and a built-in ZIP backup manager.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

from artwork import (
    GAME_STYLES,
    THEME,
    RoundedButton,
    SidebarNavItem,
    draw_card_banner,
    draw_hero_banner,
    draw_rounded_rect,
)
from core import (
    APP_NAME,
    APP_VERSION,
    GAME_ORDER,
    BackupResult,
    check_url_status,
    create_saves_backup,
    detect_browsers,
    format_last_played,
    format_size,
    get_backups_dir,
    get_config_path,
    get_dir_size_bytes,
    get_game_profile_dir,
    get_profiles_root,
    get_resource_path,
    is_opera_browser,
    launch_game,
    list_backup_files,
    load_config,
    open_in_explorer,
    resolve_browser,
    restore_saves_backup,
    save_config,
    validate_url,
)

HERO_W = 868
HERO_H = 248
CARD_W = 276
CARD_H = 148
SIDEBAR_W = 224


def enable_windows_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def apply_dark_titlebar(window: tk.Misc) -> None:
    if sys.platform != "win32":
        return
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        value = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)
            )
    except Exception:
        pass


def center_window(win: tk.Tk, width: int, height: int) -> None:
    win.update_idletasks()
    x = max(0, (win.winfo_screenwidth() - width) // 2)
    y = max(0, (win.winfo_screenheight() - height) // 2)
    win.geometry(f"{width}x{height}+{x}+{y}")


class GameCard(tk.Frame):
    def __init__(self, parent: tk.Misc, app: GtaLauncherApp, game_id: str) -> None:
        super().__init__(
            parent, bg=THEME["card"], highlightbackground=THEME["border"],
            highlightthickness=1, cursor="hand2",
        )
        self.app = app
        self.game_id = game_id
        self.style = GAME_STYLES[game_id]
        self._selected = False
        self._hovered = False

        self.banner = tk.Canvas(self, width=CARD_W, height=CARD_H, bg=THEME["card"], highlightthickness=0, bd=0, cursor="hand2")
        self.banner.pack(fill="x")

        self.info = tk.Frame(self, bg=THEME["card"], padx=14, pady=12)
        self.info.pack(fill="both", expand=True)

        top_row = tk.Frame(self.info, bg=THEME["card"])
        top_row.pack(fill="x")
        self.title_lbl = tk.Label(top_row, text="", bg=THEME["card"], fg=THEME["text"], font=("Segoe UI", 11, "bold"), anchor="w")
        self.title_lbl.pack(side="left")
        self.year_lbl = tk.Label(top_row, text="", bg=THEME["card"], fg=THEME["text_muted"], font=("Segoe UI", 8, "bold"), anchor="e")
        self.year_lbl.pack(side="right")

        self.sub_lbl = tk.Label(self.info, text="", bg=THEME["card"], fg=THEME["text_dim"], font=("Segoe UI", 8), anchor="w")
        self.sub_lbl.pack(fill="x", pady=(2, 8))

        self.footer = tk.Frame(self.info, bg=THEME["card"])
        self.footer.pack(fill="x")
        self.url_lbl = tk.Label(self.footer, text="", bg=THEME["card"], fg=THEME["text_muted"], font=("Consolas", 8), anchor="w")
        self.url_lbl.pack(side="left")
        self.save_lbl = tk.Label(self.footer, text="", bg=THEME["card"], fg=THEME["text_muted"], font=("Segoe UI", 8), anchor="e")
        self.save_lbl.pack(side="right")

        self.card_action_row = tk.Frame(self.info, bg=THEME["card"])
        self.card_action_row.pack(fill="x", pady=(10, 0))
        self.card_launch_btn = RoundedButton(
            self.card_action_row,
            text="▶  Uruchom",
            command=lambda: self.app.on_primary_action(self.game_id),
            width=CARD_W - 28,
            height=30,
            radius=8,
            bg_color=THEME["cta_bg"],
            hover_color=THEME["cta_hover"],
            fg_color=THEME["cta_fg"],
            font=("Segoe UI", 9, "bold"),
            parent_bg=THEME["card"],
        )
        self.card_launch_btn.pack(fill="x")

        self._bind_recursive(self)

    def _bind_recursive(self, widget: tk.Misc) -> None:
        if widget is self.card_launch_btn:
            return
        widget.bind("<Button-1>", lambda _e: self.app.select_game(self.game_id))
        widget.bind("<Double-Button-1>", lambda _e: self.app.on_primary_action(self.game_id))
        widget.bind("<Enter>", lambda _e: self._set_hover(True))
        widget.bind("<Leave>", lambda _e: self._set_hover(False))
        for child in widget.winfo_children():
            self._bind_recursive(child)

    def _set_hover(self, hovered: bool) -> None:
        self._hovered = hovered
        self._apply_state()

    def _apply_state(self) -> None:
        if self._selected:
            bg, border = THEME["card_selected"], self.style["accent"]
        elif self._hovered:
            bg, border = THEME["card_hover"], THEME["border_light"]
        else:
            bg, border = THEME["card"], THEME["border"]
        self.configure(bg=bg, highlightbackground=border)
        self.banner.configure(bg=bg)
        for w in (self.info, self.title_lbl, self.year_lbl, self.sub_lbl, self.footer, self.url_lbl, self.save_lbl, self.card_action_row):
            w.configure(bg=bg)
        self.card_launch_btn.configure(bg=bg)

    def refresh(self, game_data: dict[str, Any], profile_bytes: int, selected: bool, running: bool) -> None:
        self._selected = selected
        url = str(game_data.get("url", "")).strip()
        ready = bool(url)
        draw_card_banner(
            self.banner, self.game_id, CARD_W, CARD_H, ready=ready, running=running,
            bg_photo=self.app.card_photos.get(self.game_id),
        )
        self.title_lbl.configure(text=game_data.get("short_title", self.game_id))
        self.year_lbl.configure(text=str(game_data.get("year", "")))
        self.sub_lbl.configure(text=game_data.get("subtitle", ""))
        if ready:
            shown = url.replace("https://", "").replace("http://", "")
            self.url_lbl.configure(text=shown if len(shown) <= 26 else shown[:23] + "...", fg=self.style["accent"])
            self.card_launch_btn.configure_style(
                text="▶  Uruchom ponownie" if running else "▶  Uruchom",
                bg_color=THEME["cta_bg"] if selected else "#25252e",
                hover_color=THEME["cta_hover"] if selected else "#32323e",
                fg_color=THEME["cta_fg"] if selected else THEME["text"],
                border_color="" if selected else THEME["border_light"],
            )
        else:
            self.url_lbl.configure(text="Wkrótce", fg=THEME["warning"])
            self.card_launch_btn.configure_style(
                text="Wkrótce — Dodaj link",
                bg_color=THEME["warning_bg"],
                hover_color="#3f2d11",
                fg_color=THEME["warning"],
                border_color=THEME["warning_border"],
            )
        self.save_lbl.configure(text=format_size(profile_bytes) if profile_bytes > 0 else "Brak save")
        self._apply_state()


class GtaLauncherApp(tk.Tk):
    def __init__(self) -> None:
        enable_windows_dpi_awareness()
        super().__init__()

        self.cfg, startup_warning = load_config()
        self.selected_game_id: str = str(self.cfg.get("last_selected", "gtasa"))
        if self.selected_game_id not in GAME_ORDER:
            self.selected_game_id = "gtasa"

        self.current_view = "library"
        self.library_filter = "all"
        self.running_procs: dict[str, subprocess.Popen[bytes]] = {}
        self._backup_busy = False

        self.nav_items: dict[str, SidebarNavItem] = {}
        self.game_nav_items: dict[str, SidebarNavItem] = {}
        self.views: dict[str, tk.Frame] = {}
        self.cards: dict[str, GameCard] = {}
        self.filter_btns: dict[str, RoundedButton] = {}
        self.link_vars: dict[str, tk.StringVar] = {}
        self.link_entries: dict[str, tk.Entry] = {}
        self.hero_photos: dict[str, tk.PhotoImage] = {}
        self.card_photos: dict[str, tk.PhotoImage] = {}
        self._load_artwork_images()

        self.search_var = tk.StringVar(value="")
        self.search_var.trace_add("write", lambda *_: self._refresh_library_grid())

        self.browser_var = tk.StringVar(value=str(self.cfg.get("browser", "auto")))
        self.custom_path_var = tk.StringVar(value=str(self.cfg.get("browser_path", "")))
        self.fullscreen_var = tk.BooleanVar(value=bool(self.cfg.get("fullscreen", True)))

        self.backup_scope_var = tk.StringVar(value="all")
        self.backup_skip_cache_var = tk.BooleanVar(value=True)

        self.title(f"{APP_NAME} — v{APP_VERSION}")
        self.configure(bg=THEME["bg"])
        self.resizable(False, False)

        icon_path = get_resource_path("assets/app_icon.ico")
        if icon_path.exists():
            try:
                self.iconbitmap(str(icon_path))
            except tk.TclError:
                pass

        self._build_shell()
        self._build_library_view()
        self._build_links_view()
        self._build_backups_view()
        self._build_settings_view()
        self._bind_shortcuts()

        self.switch_view("library")
        self.refresh_all()

        self.update_idletasks()
        center_window(self, max(1148, self.winfo_reqwidth()), max(708, self.winfo_reqheight()))
        apply_dark_titlebar(self)

        if startup_warning:
            self.set_status(startup_warning, THEME["warning"])
        else:
            browser = resolve_browser(self.cfg)
            if browser:
                self.set_status(f"Gotowy • {browser.name} • Dane: {get_config_path()}", THEME["text_dim"])
            else:
                self.set_status("Brak wykrytej przeglądarki — sprawdź zakładkę Ustawienia.", THEME["warning"])

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(2000, self._poll_running_processes)

    def _load_artwork_images(self) -> None:
        """Load bundled pre-sized PNG artwork using pure built-in tk.PhotoImage."""
        for gid in GAME_ORDER:
            hero_path = get_resource_path(f"assets/{gid}_hero.png")
            if hero_path.exists():
                try:
                    self.hero_photos[gid] = tk.PhotoImage(file=str(hero_path))
                except tk.TclError:
                    pass
            card_path = get_resource_path(f"assets/{gid}_card.png")
            if card_path.exists():
                try:
                    self.card_photos[gid] = tk.PhotoImage(file=str(card_path))
                except tk.TclError:
                    pass

    def _on_close(self) -> None:
        if self.current_view == "links":
            self._autosave_links_silent()
        self.destroy()

    def _build_shell(self) -> None:
        shell = tk.Frame(self, bg=THEME["bg"])
        shell.pack(fill="both", expand=True)

        sidebar = tk.Frame(shell, width=SIDEBAR_W, bg=THEME["sidebar"])
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        brand = tk.Frame(sidebar, bg=THEME["sidebar"], padx=16, pady=18)
        brand.pack(fill="x")
        logo = tk.Canvas(brand, width=38, height=38, bg=THEME["sidebar"], highlightthickness=0, bd=0)
        logo.pack(side="left", padx=(0, 10))
        draw_rounded_rect(logo, 1, 1, 37, 37, 10, fill="#1f1f26", outline="#383842", width=1)
        logo.create_polygon(14, 11, 28, 19, 14, 27, fill=THEME["cta_bg"], outline="")

        b_txt = tk.Frame(brand, bg=THEME["sidebar"])
        b_txt.pack(side="left")
        tk.Label(b_txt, text="GTA TRILOGY", bg=THEME["sidebar"], fg=THEME["text"], font=("Segoe UI", 12, "bold")).pack(anchor="w")
        tk.Label(b_txt, text=f"Hydra UI • v{APP_VERSION}", bg=THEME["sidebar"], fg=THEME["text_muted"], font=("Segoe UI", 8)).pack(anchor="w")

        tk.Frame(sidebar, bg=THEME["border"], height=1).pack(fill="x", padx=14)

        nav_wrap = tk.Frame(sidebar, bg=THEME["sidebar"], padx=14, pady=14)
        nav_wrap.pack(fill="x")
        tk.Label(nav_wrap, text="NAWIGACJA", bg=THEME["sidebar"], fg=THEME["text_muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=6, pady=(0, 6))

        for key, icon, label in (
            ("library", "▦", "Biblioteka"),
            ("links", "⇄", "Linki URL"),
            ("backups", "⛁", "Kopie zapasowe"),
            ("settings", "⚙", "Ustawienia"),
        ):
            item = SidebarNavItem(nav_wrap, icon, label, command=lambda k=key: self.switch_view(k), width=196)
            item.pack(pady=2)
            self.nav_items[key] = item

        games_wrap = tk.Frame(sidebar, bg=THEME["sidebar"], padx=14, pady=12)
        games_wrap.pack(fill="x")
        tk.Label(games_wrap, text="MOJE GRY", bg=THEME["sidebar"], fg=THEME["text_muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=6, pady=(0, 6))

        for gid in GAME_ORDER:
            item = SidebarNavItem(
                games_wrap, "", self.cfg["games"][gid]["short_title"],
                command=lambda g=gid: self._jump_to_game(g),
                width=196, dot_color=GAME_STYLES[gid]["accent"],
            )
            item.pack(pady=2)
            self.game_nav_items[gid] = item

        sys_card = tk.Frame(sidebar, bg="#141418", highlightbackground=THEME["border"], highlightthickness=1, padx=12, pady=10)
        sys_card.pack(side="bottom", fill="x", padx=14, pady=14)
        self.sb_browser_lbl = tk.Label(sys_card, text="Przeglądarka: ...", bg="#141418", fg=THEME["text"], font=("Segoe UI", 9, "bold"), anchor="w")
        self.sb_browser_lbl.pack(fill="x")
        self.sb_mode_lbl = tk.Label(sys_card, text="", bg="#141418", fg=THEME["text_muted"], font=("Segoe UI", 8), anchor="w")
        self.sb_mode_lbl.pack(fill="x", pady=(1, 4))
        self.sb_saves_lbl = tk.Label(sys_card, text="Save'y: 0 B", bg="#141418", fg=THEME["text_dim"], font=("Segoe UI", 8), anchor="w")
        self.sb_saves_lbl.pack(fill="x")

        tk.Frame(shell, bg=THEME["border"], width=1).pack(side="left", fill="y")

        main = tk.Frame(shell, bg=THEME["bg"])
        main.pack(side="left", fill="both", expand=True)

        topbar = tk.Frame(main, height=58, bg=THEME["bg"], padx=26)
        topbar.pack(fill="x")
        topbar.pack_propagate(False)

        left_tb = tk.Frame(topbar, bg=THEME["bg"])
        left_tb.pack(side="left", fill="y")
        self.topbar_title_lbl = tk.Label(left_tb, text="Biblioteka", bg=THEME["bg"], fg=THEME["text"], font=("Segoe UI", 14, "bold"))
        self.topbar_title_lbl.pack(side="left", pady=14)
        self.topbar_count_lbl = tk.Label(left_tb, text="3", bg="#222229", fg=THEME["text_dim"], font=("Segoe UI", 8, "bold"), padx=8, pady=2)
        self.topbar_count_lbl.pack(side="left", padx=(10, 0), pady=18)

        right_tb = tk.Frame(topbar, bg=THEME["bg"])
        right_tb.pack(side="right", fill="y")

        search_shell = tk.Frame(right_tb, bg=THEME["input"], highlightbackground=THEME["border"], highlightthickness=1, padx=10, pady=4)
        search_shell.pack(side="left", pady=13, padx=(0, 12))
        tk.Label(search_shell, text="⌕", bg=THEME["input"], fg=THEME["text_muted"], font=("Segoe UI Symbol", 11)).pack(side="left", padx=(0, 6))
        self.search_entry = tk.Entry(
            search_shell, textvariable=self.search_var, width=22,
            bg=THEME["input"], fg=THEME["text"], insertbackground=THEME["text"],
            relief="flat", font=("Segoe UI", 9),
        )
        self.search_entry.pack(side="left")

        self.top_status_pill = tk.Label(
            right_tb, text="● GOTOWY", bg=THEME["success_bg"], fg=THEME["success"],
            font=("Segoe UI", 8, "bold"), padx=10, pady=5,
            highlightbackground=THEME["success_border"], highlightthickness=1,
        )
        self.top_status_pill.pack(side="left", pady=14)

        tk.Frame(main, bg=THEME["border"], height=1).pack(fill="x")
        self.view_host = tk.Frame(main, bg=THEME["bg"])
        self.view_host.pack(fill="both", expand=True)

        tk.Frame(main, bg=THEME["border"], height=1).pack(fill="x")
        status_bar = tk.Frame(main, bg="#0d0d10", padx=26, pady=7)
        status_bar.pack(fill="x")
        self.status_lbl = tk.Label(status_bar, text="", bg="#0d0d10", fg=THEME["text_dim"], font=("Segoe UI", 8))
        self.status_lbl.pack(side="left")
        tk.Label(status_bar, text=f"1/2/3 gra • Enter uruchom • Ctrl+B kopia .zip • v{APP_VERSION}", bg="#0d0d10", fg=THEME["text_muted"], font=("Segoe UI", 8)).pack(side="right")

    def _build_library_view(self) -> None:
        view = tk.Frame(self.view_host, bg=THEME["bg"], padx=26, pady=20)
        self.views["library"] = view

        hero_wrap = tk.Frame(view, bg=THEME["bg"])
        hero_wrap.pack(fill="x")
        self.hero_canvas = tk.Canvas(hero_wrap, width=HERO_W, height=HERO_H, bg=THEME["card"], highlightthickness=0, bd=0)
        self.hero_canvas.pack()

        self.hero_actions = tk.Frame(self.hero_canvas, bg="#131316")
        self.hero_play_btn = RoundedButton(
            self.hero_actions, text="▶  Uruchom",
            command=lambda: self.on_primary_action(self.selected_game_id),
            width=158, height=40, radius=10,
            bg_color=THEME["cta_bg"], hover_color=THEME["cta_hover"], fg_color=THEME["cta_fg"],
            font=("Segoe UI", 10, "bold"), parent_bg="#131316",
        )
        self.hero_play_btn.pack(side="left", padx=(0, 8))

        RoundedButton(
            self.hero_actions, text="✎ URL", command=lambda: self._open_links_for(self.selected_game_id),
            width=74, height=40, radius=10, bg_color="#1f1f26", hover_color="#2a2a33",
            fg_color=THEME["text"], border_color=THEME["border_light"], parent_bg="#131316",
        ).pack(side="left", padx=(0, 6))

        RoundedButton(
            self.hero_actions, text="⛁ .zip", command=lambda: self.switch_view("backups"),
            width=74, height=40, radius=10, bg_color="#1f1f26", hover_color="#2a2a33",
            fg_color=THEME["text"], border_color=THEME["border_light"], parent_bg="#131316",
        ).pack(side="left", padx=(0, 6))

        RoundedButton(
            self.hero_actions, text="⌂", command=self._open_selected_profile,
            width=40, height=40, radius=10, bg_color="#1f1f26", hover_color="#2a2a33",
            fg_color=THEME["text"], border_color=THEME["border_light"],
            font=("Segoe UI Symbol", 11, "bold"), parent_bg="#131316",
        ).pack(side="left")

        self.hero_canvas.create_window(HERO_W - 22, HERO_H - 22, anchor="se", window=self.hero_actions)

        sec_hdr = tk.Frame(view, bg=THEME["bg"])
        sec_hdr.pack(fill="x", pady=(20, 12))
        tk.Label(sec_hdr, text="KOLEKCJA TRILOGY", bg=THEME["bg"], fg=THEME["text_muted"], font=("Segoe UI", 9, "bold")).pack(side="left")

        filter_row = tk.Frame(sec_hdr, bg=THEME["bg"])
        filter_row.pack(side="right")
        for fkey, flabel in (("all", "Wszystkie"), ("ready", "Dostępne"), ("soon", "Wkrótce")):
            btn = RoundedButton(
                filter_row, text=flabel, command=lambda k=fkey: self._set_filter(k),
                width=92, height=28, radius=14,
                bg_color=THEME["cta_bg"] if fkey == "all" else THEME["card"],
                hover_color=THEME["cta_hover"] if fkey == "all" else THEME["card_hover"],
                fg_color=THEME["cta_fg"] if fkey == "all" else THEME["text_dim"],
                border_color="" if fkey == "all" else THEME["border"],
                font=("Segoe UI", 8, "bold"), parent_bg=THEME["bg"],
            )
            btn.pack(side="left", padx=(6, 0))
            self.filter_btns[fkey] = btn

        self.cards_row = tk.Frame(view, bg=THEME["bg"])
        self.cards_row.pack(fill="both", expand=True)
        self.empty_filter_lbl = tk.Label(self.cards_row, text="Brak gier pasujących do filtra lub wyszukiwania.", bg=THEME["bg"], fg=THEME["text_muted"], font=("Segoe UI", 10))
        for gid in GAME_ORDER:
            self.cards[gid] = GameCard(self.cards_row, self, gid)

    def _build_links_view(self) -> None:
        view = tk.Frame(self.view_host, bg=THEME["bg"], padx=26, pady=22)
        self.views["links"] = view

        tk.Label(view, text="Adresy URL gier przeglądarkowych", bg=THEME["bg"], fg=THEME["text"], font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(
            view,
            text=f"Zapisywane automatycznie i na stałe w: {get_config_path()}  (wspólne dla .py i .exe).",
            bg=THEME["bg"], fg=THEME["text_dim"], font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(3, 16))

        for gid in GAME_ORDER:
            game = self.cfg["games"][gid]
            style = GAME_STYLES[gid]
            card = tk.Frame(view, bg=THEME["surface"], highlightbackground=THEME["border"], highlightthickness=1, padx=18, pady=14)
            card.pack(fill="x", pady=(0, 14))

            top = tk.Frame(card, bg=THEME["surface"])
            top.pack(fill="x")
            tk.Label(top, text="●", bg=THEME["surface"], fg=style["accent"], font=("Segoe UI", 11, "bold")).pack(side="left")
            tk.Label(top, text=game["title"], bg=THEME["surface"], fg=THEME["text"], font=("Segoe UI", 11, "bold")).pack(side="left", padx=(8, 0))
            tk.Label(top, text=game["subtitle"], bg=THEME["surface"], fg=THEME["text_muted"], font=("Segoe UI", 9)).pack(side="right")

            var = tk.StringVar(value=game.get("url", ""))
            self.link_vars[gid] = var
            row = tk.Frame(card, bg=THEME["surface"])
            row.pack(fill="x", pady=(10, 0))

            entry = tk.Entry(
                row, textvariable=var, bg=THEME["input"], fg=THEME["text"], insertbackground=THEME["text"],
                relief="flat", highlightbackground=THEME["border_light"], highlightcolor=style["accent"],
                highlightthickness=1, font=("Consolas", 10),
            )
            entry.pack(side="left", fill="x", expand=True, ipady=7)
            entry.bind("<Return>", lambda _e: self._save_links(stay=True))
            entry.bind("<FocusOut>", lambda _e: self._autosave_links_silent())
            self.link_entries[gid] = entry

            RoundedButton(
                row, text="▶ Uruchom", command=lambda g=gid: self._launch_from_links_row(g),
                width=92, height=34, radius=8, bg_color=THEME["cta_bg"], hover_color=THEME["cta_hover"],
                fg_color=THEME["cta_fg"], font=("Segoe UI", 8, "bold"), parent_bg=THEME["surface"],
            ).pack(side="left", padx=(8, 0))

            RoundedButton(
                row, text="Sprawdź", command=lambda g=gid: self._check_single_url(g),
                width=74, height=34, radius=8, bg_color=THEME["success_bg"], hover_color="#183b25",
                fg_color=THEME["success"], border_color=THEME["success_border"], parent_bg=THEME["surface"],
            ).pack(side="left", padx=(6, 0))

            RoundedButton(
                row, text="Wklej", command=lambda v=var: self._paste_and_save(v),
                width=66, height=34, radius=8, bg_color="#23232a", hover_color="#2e2e38",
                fg_color=THEME["text"], border_color=THEME["border_light"], parent_bg=THEME["surface"],
            ).pack(side="left", padx=(6, 0))

            RoundedButton(
                row, text="Wyczyść", command=lambda v=var: self._clear_and_save(v),
                width=74, height=34, radius=8, bg_color="#23232a", hover_color="#381d22",
                fg_color=THEME["text_dim"], border_color=THEME["border_light"], parent_bg=THEME["surface"],
            ).pack(side="left", padx=(6, 0))

            note = str(game.get("note", "")).strip()
            if note:
                tk.Label(
                    card, text=f"ℹ  {note}", bg=THEME["surface"], fg=THEME["warning"],
                    font=("Segoe UI", 8), anchor="w",
                ).pack(fill="x", pady=(8, 0))

        self.links_err_lbl = tk.Label(view, text="", bg=THEME["bg"], fg=THEME["danger"], font=("Segoe UI", 9))
        self.links_err_lbl.pack(anchor="w", pady=(2, 10))

        btn_row = tk.Frame(view, bg=THEME["bg"])
        btn_row.pack(fill="x")
        RoundedButton(
            btn_row, text="Zapisz zmiany w config.json", command=self._save_links,
            width=220, height=40, radius=10, bg_color=THEME["cta_bg"], hover_color=THEME["cta_hover"],
            fg_color=THEME["cta_fg"], font=("Segoe UI", 10, "bold"), parent_bg=THEME["bg"],
        ).pack(side="left", padx=(0, 10))
        RoundedButton(
            btn_row, text="Otwórz plik config.json", command=self._open_config_file,
            width=185, height=40, radius=10, bg_color=THEME["card"], hover_color=THEME["card_hover"],
            fg_color=THEME["text"], border_color=THEME["border_light"], parent_bg=THEME["bg"],
        ).pack(side="left")

    def _build_backups_view(self) -> None:
        view = tk.Frame(self.view_host, bg=THEME["bg"], padx=26, pady=22)
        self.views["backups"] = view

        tk.Label(view, text="Kopie zapasowe save'ów (.zip)", bg=THEME["bg"], fg=THEME["text"], font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(view, text="Archiwizuje izolowane profile przeglądarki (IndexedDB, LocalStorage, pliki gry).", bg=THEME["bg"], fg=THEME["text_dim"], font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 14))

        self.backup_warn_box = tk.Frame(view, bg=THEME["warning_bg"], highlightbackground=THEME["warning_border"], highlightthickness=1, padx=14, pady=8)
        self.backup_warn_lbl = tk.Label(self.backup_warn_box, text="", bg=THEME["warning_bg"], fg=THEME["warning"], font=("Segoe UI", 8, "bold"))
        self.backup_warn_lbl.pack(anchor="w")

        create_card = tk.Frame(view, bg=THEME["surface"], highlightbackground=THEME["border"], highlightthickness=1, padx=18, pady=15)
        create_card.pack(fill="x", pady=(0, 16))
        self._create_backup_card = create_card

        top = tk.Frame(create_card, bg=THEME["surface"])
        top.pack(fill="x")
        left_opts = tk.Frame(top, bg=THEME["surface"])
        left_opts.pack(side="left", fill="x", expand=True)

        self.rb_all_lbl = tk.Radiobutton(left_opts, text="Wszystkie profile", variable=self.backup_scope_var, value="all", bg=THEME["surface"], fg=THEME["text"], activebackground=THEME["surface"], activeforeground=THEME["text"], selectcolor=THEME["input"], font=("Segoe UI", 9, "bold"))
        self.rb_all_lbl.pack(anchor="w", pady=1)
        self.rb_sel_lbl = tk.Radiobutton(left_opts, text="Tylko wybrana gra", variable=self.backup_scope_var, value="selected", bg=THEME["surface"], fg=THEME["text"], activebackground=THEME["surface"], activeforeground=THEME["text"], selectcolor=THEME["input"], font=("Segoe UI", 9))
        self.rb_sel_lbl.pack(anchor="w", pady=1)
        tk.Checkbutton(left_opts, text="Pomiń cache przeglądarki (szybsza kopia — save'y zawsze zostają)", variable=self.backup_skip_cache_var, bg=THEME["surface"], fg=THEME["text_dim"], activebackground=THEME["surface"], activeforeground=THEME["text"], selectcolor=THEME["input"], font=("Segoe UI", 8)).pack(anchor="w", pady=(6, 0))

        right_btns = tk.Frame(top, bg=THEME["surface"])
        right_btns.pack(side="right", anchor="center")
        self.create_zip_btn = RoundedButton(right_btns, text="⛁  Utwórz kopię .zip", command=self._start_backup, width=182, height=42, radius=10, bg_color=THEME["cta_bg"], hover_color=THEME["cta_hover"], fg_color=THEME["cta_fg"], font=("Segoe UI", 10, "bold"), parent_bg=THEME["surface"])
        self.create_zip_btn.pack(pady=(0, 8))

        small_row = tk.Frame(right_btns, bg=THEME["surface"])
        small_row.pack()
        RoundedButton(small_row, text="Importuj...", command=lambda: self._restore_backup(None), width=88, height=30, radius=8, bg_color="#23232a", hover_color="#2e2e38", fg_color=THEME["text"], border_color=THEME["border_light"], font=("Segoe UI", 8, "bold"), parent_bg=THEME["surface"]).pack(side="left", padx=(0, 6))
        RoundedButton(small_row, text="Folder", command=lambda: open_in_explorer(get_backups_dir(self.cfg)), width=88, height=30, radius=8, bg_color="#23232a", hover_color="#2e2e38", fg_color=THEME["text"], border_color=THEME["border_light"], font=("Segoe UI", 8, "bold"), parent_bg=THEME["surface"]).pack(side="left")

        self.backup_progress_lbl = tk.Label(create_card, text="Gotowy do utworzenia kopii zapasowej.", bg=THEME["surface"], fg=THEME["text_muted"], font=("Segoe UI", 8))
        self.backup_progress_lbl.pack(anchor="w", pady=(8, 0))

        hdr = tk.Frame(view, bg=THEME["bg"])
        hdr.pack(fill="x", pady=(2, 8))
        tk.Label(hdr, text="HISTORIA KOPII W FOLDERZE backups\\", bg=THEME["bg"], fg=THEME["text_muted"], font=("Segoe UI", 8, "bold")).pack(side="left")

        self.backup_list_frame = tk.Frame(view, bg=THEME["surface"], highlightbackground=THEME["border"], highlightthickness=1, padx=14, pady=10)
        self.backup_list_frame.pack(fill="both", expand=True)

    def _build_settings_view(self) -> None:
        view = tk.Frame(self.view_host, bg=THEME["bg"], padx=26, pady=22)
        self.views["settings"] = view

        tk.Label(view, text="Ustawienia launchera", bg=THEME["bg"], fg=THEME["text"], font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(view, text="Wybierz przeglądarkę, tryb pełnego ekranu i zarządzaj katalogami danych.", bg=THEME["bg"], fg=THEME["text_dim"], font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 16))

        b_card = tk.Frame(view, bg=THEME["surface"], highlightbackground=THEME["border"], highlightthickness=1, padx=18, pady=14)
        b_card.pack(fill="x", pady=(0, 14))
        tk.Label(b_card, text="PRZEGLĄDARKA", bg=THEME["surface"], fg=THEME["text_muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 6))

        self.browser_rbs: dict[str, tk.Radiobutton] = {}
        for val in ("auto", "opera", "edge", "chrome", "custom"):
            rb = tk.Radiobutton(b_card, text="", variable=self.browser_var, value=val, bg=THEME["surface"], fg=THEME["text"], activebackground=THEME["surface"], activeforeground=THEME["text"], selectcolor=THEME["input"], font=("Segoe UI", 9), command=self._toggle_custom_browser)
            rb.pack(anchor="w", pady=2)
            self.browser_rbs[val] = rb

        custom_row = tk.Frame(b_card, bg=THEME["surface"])
        custom_row.pack(fill="x", pady=(8, 0))
        self.custom_entry = tk.Entry(custom_row, textvariable=self.custom_path_var, bg=THEME["input"], fg=THEME["text"], insertbackground=THEME["text"], disabledbackground="#121216", disabledforeground=THEME["text_muted"], relief="flat", highlightbackground=THEME["border_light"], highlightthickness=1, font=("Consolas", 9))
        self.custom_entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.browse_btn = RoundedButton(custom_row, text="Wybierz...", command=self._pick_browser_exe, width=90, height=32, radius=8, bg_color="#23232a", hover_color="#2e2e38", fg_color=THEME["text"], border_color=THEME["border_light"], parent_bg=THEME["surface"])
        self.browse_btn.pack(side="left", padx=(8, 0))

        fs_card = tk.Frame(view, bg=THEME["surface"], highlightbackground=THEME["border"], highlightthickness=1, padx=18, pady=12)
        fs_card.pack(fill="x", pady=(0, 14))
        tk.Checkbutton(fs_card, text="Uruchamiaj gry na pełnym ekranie (--start-fullscreen)", variable=self.fullscreen_var, bg=THEME["surface"], fg=THEME["text"], activebackground=THEME["surface"], activeforeground=THEME["text"], selectcolor=THEME["input"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(fs_card, text="Edge/Chrome używają trybu --app, a Opera / Opera GX osobnego okna na pełnym ekranie z izolowanym profilem.", bg=THEME["surface"], fg=THEME["text_muted"], font=("Segoe UI", 8)).pack(anchor="w", padx=(24, 0), pady=(2, 0))

        f_row = tk.Frame(view, bg=THEME["bg"])
        f_row.pack(fill="x", pady=(2, 16))
        for label, cmd in (
            ("Otwórz folder profili", lambda: open_in_explorer(get_profiles_root(self.cfg))),
            ("Otwórz folder kopii", lambda: open_in_explorer(get_backups_dir(self.cfg))),
            ("Otwórz config.json", self._open_config_file),
        ):
            RoundedButton(f_row, text=label, command=cmd, width=170, height=36, radius=9, bg_color=THEME["card"], hover_color=THEME["card_hover"], fg_color=THEME["text"], border_color=THEME["border_light"], parent_bg=THEME["bg"]).pack(side="left", padx=(0, 10))

        RoundedButton(view, text="Zapisz ustawienia", command=self._save_settings, width=180, height=40, radius=10, bg_color=THEME["cta_bg"], hover_color=THEME["cta_hover"], fg_color=THEME["cta_fg"], font=("Segoe UI", 10, "bold"), parent_bg=THEME["bg"]).pack(anchor="w")

    def _bind_shortcuts(self) -> None:
        self.bind("1", lambda _e: self._shortcut_select("gta3"))
        self.bind("2", lambda _e: self._shortcut_select("gtavc"))
        self.bind("3", lambda _e: self._shortcut_select("gtasa"))
        self.bind("<Return>", self._shortcut_enter)
        self.bind("<Control-b>", lambda _e: self.switch_view("backups"))
        self.bind("<Control-B>", lambda _e: self.switch_view("backups"))
        self.bind("<Control-e>", lambda _e: self.switch_view("links"))
        self.bind("<Control-E>", lambda _e: self.switch_view("links"))
        self.bind("<Control-comma>", lambda _e: self.switch_view("settings"))

    def _is_typing(self) -> bool:
        return isinstance(self.focus_get(), tk.Entry)

    def _shortcut_select(self, game_id: str) -> None:
        if not self._is_typing() and self.current_view == "library":
            self.select_game(game_id)

    def _shortcut_enter(self, _e: tk.Event[tk.Misc]) -> None:
        if not self._is_typing() and self.current_view == "library":
            self.on_primary_action(self.selected_game_id)

    def switch_view(self, view_key: str) -> None:
        if self.current_view == "links" and view_key != "links":
            self._autosave_links_silent()
        self.current_view = view_key
        for frame in self.views.values():
            frame.pack_forget()
        self.views[view_key].pack(fill="both", expand=True)

        titles = {
            "library": ("Biblioteka", str(len(GAME_ORDER))),
            "links": ("Linki URL", "APPDATA"),
            "backups": ("Kopie zapasowe", ".zip"),
            "settings": ("Ustawienia", f"v{APP_VERSION}"),
        }
        t, c = titles.get(view_key, (view_key, ""))
        self.topbar_title_lbl.configure(text=t)
        self.topbar_count_lbl.configure(text=c)
        for k, item in self.nav_items.items():
            item.set_state(active=(k == view_key))

        if view_key == "links":
            for gid in GAME_ORDER:
                self.link_vars[gid].set(self.cfg["games"][gid].get("url", ""))
            self.links_err_lbl.configure(text="")
        elif view_key == "backups":
            self._refresh_backups_view()
        elif view_key == "settings":
            self._refresh_settings_view()
        else:
            self._refresh_library_view()

    def _jump_to_game(self, game_id: str) -> None:
        self.selected_game_id = game_id
        self.cfg["last_selected"] = game_id
        save_config(self.cfg)
        self.switch_view("library")
        self.refresh_all()

    def _open_links_for(self, game_id: str) -> None:
        self.switch_view("links")
        if game_id in self.link_entries:
            self.link_entries[game_id].focus_set()
            self.link_entries[game_id].select_range(0, "end")

    def _set_filter(self, key: str) -> None:
        self.library_filter = key
        for k, btn in self.filter_btns.items():
            if k == key:
                btn.configure_style(bg_color=THEME["cta_bg"], hover_color=THEME["cta_hover"], fg_color=THEME["cta_fg"], border_color="")
            else:
                btn.configure_style(bg_color=THEME["card"], hover_color=THEME["card_hover"], fg_color=THEME["text_dim"], border_color=THEME["border"])
        self._refresh_library_grid()

    def set_status(self, text: str, color: str = THEME["text_dim"]) -> None:
        self.status_lbl.configure(text=text, fg=color)

    def _is_game_running(self, game_id: str) -> bool:
        proc = self.running_procs.get(game_id)
        if proc is None:
            return False
        if proc.poll() is None:
            return True
        del self.running_procs[game_id]
        return False

    def get_running_game_titles(self) -> list[str]:
        return [self.cfg["games"][gid]["short_title"] for gid in GAME_ORDER if self._is_game_running(gid)]

    def _poll_running_processes(self) -> None:
        changed = any(not self._is_game_running(gid) for gid in list(self.running_procs.keys()))
        if changed:
            self.refresh_all()
            self.set_status("Zamknięto okno gry — zapisy są bezpiecznie zachowane.", THEME["text_dim"])
        self.after(2000, self._poll_running_processes)

    def select_game(self, game_id: str) -> None:
        if game_id not in GAME_ORDER:
            return
        self.selected_game_id = game_id
        self.cfg["last_selected"] = game_id
        save_config(self.cfg)
        self.refresh_all()

    def refresh_all(self) -> None:
        browser = resolve_browser(self.cfg)
        total_bytes, _ = get_dir_size_bytes(get_profiles_root(self.cfg))
        mode_text = "Pełny ekran" if self.cfg.get("fullscreen", True) else "Okno"

        if browser:
            self.sb_browser_lbl.configure(text=browser.name, fg=THEME["text"])
            self.sb_mode_lbl.configure(text=f"{mode_text} • nowy profil" if is_opera_browser(browser) else f"--app • {mode_text}")
            self.top_status_pill.configure(text=f"● {browser.name.upper()}", bg=THEME["success_bg"], fg=THEME["success"], highlightbackground=THEME["success_border"])
        else:
            self.sb_browser_lbl.configure(text="Brak przeglądarki", fg=THEME["warning"])
            self.sb_mode_lbl.configure(text="Otwórz Ustawienia")
            self.top_status_pill.configure(text="● BRAK PRZEGLĄDARKI", bg=THEME["warning_bg"], fg=THEME["warning"], highlightbackground=THEME["warning_border"])

        self.sb_saves_lbl.configure(text=f"Save'y łącznie: {format_size(total_bytes)}")
        for gid in GAME_ORDER:
            has_url = bool(str(self.cfg["games"][gid].get("url", "")).strip())
            dot = THEME["success"] if (self._is_game_running(gid) or has_url) else THEME["warning"]
            self.game_nav_items[gid].set_state(active=(self.current_view == "library" and gid == self.selected_game_id), status_dot=dot)

        self._refresh_library_view()
        if self.current_view == "backups":
            self._refresh_backups_view()

    def _refresh_library_view(self) -> None:
        gid = self.selected_game_id
        sel = self.cfg["games"][gid]
        url = str(sel.get("url", "")).strip()
        ready = bool(url)
        running = self._is_game_running(gid)
        pbytes, _ = get_dir_size_bytes(get_game_profile_dir(self.cfg, gid))
        st_txt, st_kind = ("● URUCHOMIONA", "running") if running else (("● DOSTĘPNE", "ready") if ready else ("● WKRÓTCE", "soon"))
        note = str(sel.get("note", "")).strip()
        if ready:
            url_line = url
            meta = f"Ostatnio: {format_last_played(sel.get('last_played'))}   •   Uruchomień: {int(sel.get('play_count', 0))}   •   Save: {format_size(pbytes)} (profiles\\{gid})"
        else:
            url_line = note if note else "Brak linku — kliknij „Dodaj link” lub zakładkę Linki URL"
            meta = "Kliknij „Dodaj link”, gdy pojawi się działający adres — zapisze się automatycznie."
        draw_hero_banner(
            self.hero_canvas, gid, HERO_W, HERO_H, sel.get("title", gid),
            int(sel.get("year", 2000)), st_txt, st_kind,
            url_line, meta,
            bg_photo=self.hero_photos.get(gid),
        )
        if ready:
            self.hero_play_btn.configure_style(text="▶  Uruchom ponownie" if running else "▶  Uruchom", bg_color=THEME["cta_bg"], hover_color=THEME["cta_hover"], fg_color=THEME["cta_fg"], border_color="")
        else:
            self.hero_play_btn.configure_style(text="✎  Dodaj link", bg_color=THEME["warning_bg"], hover_color="#3f2d11", fg_color=THEME["warning"], border_color=THEME["warning_border"])
        self._refresh_library_grid()

    def _refresh_library_grid(self) -> None:
        query = self.search_var.get().strip().lower()
        for card in self.cards.values():
            card.pack_forget()
        self.empty_filter_lbl.pack_forget()

        shown = []
        for gid in GAME_ORDER:
            gdata = self.cfg["games"][gid]
            ready = bool(str(gdata.get("url", "")).strip())
            if (self.library_filter == "ready" and not ready) or (self.library_filter == "soon" and ready):
                continue
            haystack = f"{gdata.get('title', '')} {gdata.get('short_title', '')} {gdata.get('subtitle', '')} {gid}".lower()
            if query and query not in haystack:
                continue
            shown.append(gid)

        if not shown:
            self.empty_filter_lbl.pack(pady=40)
            return
        for idx, gid in enumerate(shown):
            gdata = self.cfg["games"][gid]
            pbytes, _ = get_dir_size_bytes(get_game_profile_dir(self.cfg, gid))
            self.cards[gid].refresh(gdata, pbytes, selected=(gid == self.selected_game_id), running=self._is_game_running(gid))
            self.cards[gid].pack(side="left", fill="y", padx=(0, 20 if idx < len(shown) - 1 else 0))

    def _refresh_backups_view(self) -> None:
        all_bytes, _ = get_dir_size_bytes(get_profiles_root(self.cfg))
        sel_id = self.selected_game_id
        sel_bytes, _ = get_dir_size_bytes(get_game_profile_dir(self.cfg, sel_id))
        self.rb_all_lbl.configure(text=f"Wszystkie profile (GTA III + VC + SA)  •  {format_size(all_bytes)}")
        self.rb_sel_lbl.configure(text=f"Tylko wybrana gra: {self.cfg['games'][sel_id]['short_title']}  •  {format_size(sel_bytes)}")

        running = self.get_running_game_titles()
        if running:
            self.backup_warn_lbl.configure(text=f"Uwaga: uruchomione gry ({', '.join(running)}). Zamknij je przed pełną kopią lub przywracaniem.")
            self.backup_warn_box.pack(fill="x", pady=(0, 12), before=self._create_backup_card)
        else:
            self.backup_warn_box.pack_forget()

        for child in self.backup_list_frame.winfo_children():
            child.destroy()

        backups = list_backup_files(self.cfg)
        if not backups:
            tk.Label(self.backup_list_frame, text="Nie masz jeszcze żadnych kopii zapasowych w folderze backups\\.", bg=THEME["surface"], fg=THEME["text_muted"], font=("Segoe UI", 9), pady=24).pack()
            return

        for b_path, b_size, b_date in backups[:6]:
            row = tk.Frame(self.backup_list_frame, bg=THEME["surface"], pady=7)
            row.pack(fill="x")
            info = tk.Frame(row, bg=THEME["surface"])
            info.pack(side="left", fill="x", expand=True)
            tk.Label(info, text=b_path.name, bg=THEME["surface"], fg=THEME["text"], font=("Consolas", 9, "bold"), anchor="w").pack(anchor="w")
            tk.Label(info, text=f"{b_date}  •  {format_size(b_size)}", bg=THEME["surface"], fg=THEME["text_muted"], font=("Segoe UI", 8), anchor="w").pack(anchor="w")
            RoundedButton(row, text="Przywróć", command=lambda p=b_path: self._restore_backup(p), width=86, height=30, radius=7, bg_color="#23232a", hover_color="#2e2e38", fg_color=THEME["text"], border_color=THEME["border_light"], font=("Segoe UI", 8, "bold"), parent_bg=THEME["surface"]).pack(side="left", padx=(0, 6))
            RoundedButton(row, text="Usuń", command=lambda p=b_path: self._delete_backup(p), width=64, height=30, radius=7, bg_color=THEME["danger_bg"], hover_color="#401b1f", fg_color=THEME["danger"], border_color=THEME["danger_border"], font=("Segoe UI", 8, "bold"), parent_bg=THEME["surface"]).pack(side="left")
            tk.Frame(self.backup_list_frame, bg=THEME["border"], height=1).pack(fill="x", pady=(4, 0))

    def _refresh_settings_view(self) -> None:
        detected = detect_browsers()
        self.browser_var.set(str(self.cfg.get("browser", "auto")))
        self.custom_path_var.set(str(self.cfg.get("browser_path", "")))
        self.fullscreen_var.set(bool(self.cfg.get("fullscreen", True)))

        def fmt(label: str, key: str) -> str:
            info = detected.get(key)
            return f"{label}  (wykryto: {info.name})" if info else f"{label}  (nie wykryto)"

        self.browser_rbs["auto"].configure(text="Automatycznie (Edge → Chrome → Opera)")
        self.browser_rbs["opera"].configure(text=fmt("Opera / Opera GX", "opera"))
        self.browser_rbs["edge"].configure(text=fmt("Microsoft Edge", "edge"))
        self.browser_rbs["chrome"].configure(text=fmt("Google Chrome", "chrome"))
        self.browser_rbs["custom"].configure(text="Własny plik wykonywalny (.exe)")
        self._toggle_custom_browser()

    def _paste_and_save(self, target_var: tk.StringVar) -> None:
        try:
            target_var.set(self.clipboard_get().strip())
        except tk.TclError:
            return
        self._autosave_links_silent()

    def _clear_and_save(self, target_var: tk.StringVar) -> None:
        target_var.set("")
        self._autosave_links_silent()

    def _autosave_links_silent(self) -> None:
        changed = False
        cleaned: dict[str, str] = {}
        for gid in GAME_ORDER:
            ok, res = validate_url(self.link_vars[gid].get())
            if not ok:
                return
            cleaned[gid] = res
            if res != self.cfg["games"][gid].get("url", ""):
                changed = True
        if changed:
            for gid, url in cleaned.items():
                self.cfg["games"][gid]["url"] = url
                if self.link_vars[gid].get() != url:
                    self.link_vars[gid].set(url)
            save_config(self.cfg)
            self.refresh_all()
            self.set_status(f"Auto-zapisano linki w {get_config_path()}", THEME["success"])

    def _launch_from_links_row(self, game_id: str) -> None:
        raw = self.link_vars[game_id].get()
        ok, normalized = validate_url(raw)
        name = self.cfg["games"][game_id]["short_title"]
        if not ok:
            self.links_err_lbl.configure(text=f"{name}: {normalized}", fg=THEME["danger"])
            return
        if not normalized:
            note = str(self.cfg["games"][game_id].get("note", "")).strip()
            msg = f"{name}: Wkrótce — {note}" if note else f"{name}: Wklej najpierw link URL."
            self.links_err_lbl.configure(text=msg, fg=THEME["warning"])
            return
        self.link_vars[game_id].set(normalized)
        self.cfg["games"][game_id]["url"] = normalized
        save_config(self.cfg)
        self.links_err_lbl.configure(text=f"{name}: zapisano i uruchamianie...", fg=THEME["success"])
        self.on_primary_action(game_id)

    def _check_single_url(self, game_id: str) -> None:
        raw = self.link_vars[game_id].get()
        ok, normalized = validate_url(raw)
        name = self.cfg["games"][game_id]["short_title"]
        if not ok:
            self.links_err_lbl.configure(text=f"{name}: {normalized}", fg=THEME["danger"])
            return
        if not normalized:
            note = str(self.cfg["games"][game_id].get("note", "")).strip()
            msg = f"{name}: Wkrótce" + (f" — {note}" if note else "")
            self.links_err_lbl.configure(text=msg, fg=THEME["warning"])
            return

        self.link_vars[game_id].set(normalized)
        self._autosave_links_silent()
        self.links_err_lbl.configure(text=f"{name}: sprawdzanie połączenia z {normalized}...", fg=THEME["text_dim"])

        def worker() -> None:
            kind, msg = check_url_status(normalized)
            color = THEME["success"] if kind == "ok" else (THEME["warning"] if kind == "warn" else THEME["danger"])
            self.after(0, lambda: self.links_err_lbl.configure(text=f"{name}: {msg}", fg=color))

        threading.Thread(target=worker, daemon=True).start()

    def _save_links(self, stay: bool = False) -> None:
        cleaned: dict[str, str] = {}
        for gid in GAME_ORDER:
            ok, res = validate_url(self.link_vars[gid].get())
            if not ok:
                self.links_err_lbl.configure(text=f"{self.cfg['games'][gid]['short_title']}: {res}", fg=THEME["danger"])
                self.link_entries[gid].focus_set()
                return
            cleaned[gid] = res
        for gid, url in cleaned.items():
            self.cfg["games"][gid]["url"] = url
            self.link_vars[gid].set(url)
        save_config(self.cfg)
        self.links_err_lbl.configure(text="✓ Linki sprawdzone i zapisane na stałe.", fg=THEME["success"])
        self.refresh_all()
        self.set_status(f"Zapisano linki na stałe w: {get_config_path()}", THEME["success"])
        if not stay:
            self.switch_view("library")

    def _toggle_custom_browser(self) -> None:
        is_custom = self.browser_var.get() == "custom"
        self.custom_entry.configure(state="normal" if is_custom else "disabled")
        self.browse_btn.configure_style(disabled=not is_custom)

    def _pick_browser_exe(self) -> None:
        path = filedialog.askopenfilename(parent=self, title="Wybierz plik wykonywalny przeglądarki", filetypes=[("Programy wykonywalne", "*.exe"), ("Wszystkie pliki", "*.*")])
        if path:
            self.custom_path_var.set(path)

    def _save_settings(self) -> None:
        choice = self.browser_var.get()
        custom_path = self.custom_path_var.get().strip()
        if choice == "custom" and (not custom_path or not Path(custom_path).is_file()):
            messagebox.showwarning("Brak pliku", "Wskaż istniejący plik .exe przeglądarki lub wybierz opcję Automatycznie.", parent=self)
            return
        self.cfg["browser"] = choice
        self.cfg["browser_path"] = custom_path
        self.cfg["fullscreen"] = bool(self.fullscreen_var.get())
        save_config(self.cfg)
        self.refresh_all()
        self.set_status("Zapisano ustawienia na stałe.", THEME["success"])

    def _open_config_file(self) -> None:
        cfg_path = get_config_path()
        if not cfg_path.exists():
            save_config(self.cfg)
        try:
            if sys.platform == "win32":
                os.startfile(str(cfg_path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(cfg_path)])
        except Exception as exc:
            messagebox.showerror("Błąd", f"Nie udało się otworzyć config.json:\n{exc}", parent=self)

    def _open_selected_profile(self) -> None:
        pdir = get_game_profile_dir(self.cfg, self.selected_game_id)
        open_in_explorer(pdir)
        self.set_status(f"Otwarto katalog profilu: {pdir}", THEME["text_dim"])

    def _start_backup(self) -> None:
        if self._backup_busy:
            return
        scope = self.backup_scope_var.get()
        game_ids = None if scope == "all" else [self.selected_game_id]
        backups_dir = get_backups_dir(self.cfg)
        backups_dir.mkdir(parents=True, exist_ok=True)
        default_name = f"GTA_Trilogy_Saves_{'all' if scope == 'all' else self.selected_game_id}_{datetime.now():%Y-%m-%d_%H-%M-%S}.zip"
        target_str = filedialog.asksaveasfilename(parent=self, title="Zapisz kopię zapasową save'ów", initialdir=str(backups_dir), initialfile=default_name, defaultextension=".zip", filetypes=[("Archiwum ZIP", "*.zip")])
        if not target_str:
            return
        output_zip = Path(target_str)
        skip_cache = bool(self.backup_skip_cache_var.get())
        self._backup_busy = True
        self.create_zip_btn.configure_style(disabled=True, text="Pakowanie...")
        self.backup_progress_lbl.configure(text="Przygotowywanie listy plików...", fg=THEME["text_dim"])

        def worker() -> None:
            try:
                res = create_saves_backup(self.cfg, output_zip=output_zip, game_ids=game_ids, skip_cache=skip_cache, progress_callback=lambda msg: self.after(0, lambda m=msg: self.backup_progress_lbl.configure(text=m)))
                self.after(0, lambda r=res: self._on_backup_done(r))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_backup_error(e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_backup_done(self, result: BackupResult) -> None:
        self._backup_busy = False
        self.create_zip_btn.configure_style(disabled=False, text="⛁  Utwórz kopię .zip")
        self._refresh_backups_view()
        if result.files_archived == 0:
            self.backup_progress_lbl.configure(text="Brak plików save'ów — utworzono puste archiwum.", fg=THEME["warning"])
            return
        msg = f"Gotowe! {result.files_archived} plików → {result.zip_path.name} ({format_size(result.zip_size_bytes)})"
        self.backup_progress_lbl.configure(text=msg, fg=THEME["success"])
        self.set_status(msg, THEME["success"])
        messagebox.showinfo("Kopia zapasowa gotowa", msg, parent=self)

    def _on_backup_error(self, exc: Exception) -> None:
        self._backup_busy = False
        self.create_zip_btn.configure_style(disabled=False, text="⛁  Utwórz kopię .zip")
        self.backup_progress_lbl.configure(text=f"Błąd: {exc}", fg=THEME["danger"])
        messagebox.showerror("Błąd kopii zapasowej", str(exc), parent=self)

    def _restore_backup(self, specific_path: Path | None) -> None:
        if self.get_running_game_titles():
            messagebox.showwarning("Gra uruchomiona", "Zamknij uruchomione gry przed przywracaniem kopii.", parent=self)
            return
        if specific_path is None:
            bdir = get_backups_dir(self.cfg)
            picked = filedialog.askopenfilename(parent=self, title="Wybierz kopię zapasową (.zip)", initialdir=str(bdir if bdir.exists() else Path.cwd()), filetypes=[("Archiwum ZIP", "*.zip")])
            if not picked:
                return
            zip_path = Path(picked)
        else:
            zip_path = specific_path
        if not messagebox.askyesno("Potwierdź", f"Przywrócić save'y z:\n{zip_path.name}?", parent=self):
            return
        try:
            restored, games = restore_saves_backup(self.cfg, zip_path)
            self.refresh_all()
            if restored == 0:
                messagebox.showwarning("Brak plików", "Archiwum nie zawiera folderów profili launchera.", parent=self)
            else:
                names = ", ".join(self.cfg["games"][g]["short_title"] for g in games)
                msg = f"Przywrócono {restored} plików ({names})."
                self.backup_progress_lbl.configure(text=msg, fg=THEME["success"])
                self.set_status(msg, THEME["success"])
                messagebox.showinfo("Gotowe", msg, parent=self)
        except Exception as exc:
            messagebox.showerror("Błąd przywracania", str(exc), parent=self)

    def _delete_backup(self, zip_path: Path) -> None:
        if not messagebox.askyesno("Usuń kopię", f"Usunąć plik {zip_path.name}?", parent=self):
            return
        try:
            zip_path.unlink()
            self._refresh_backups_view()
            self.set_status(f"Usunięto kopię: {zip_path.name}", THEME["text_dim"])
        except OSError as exc:
            messagebox.showerror("Błąd", str(exc), parent=self)

    def on_primary_action(self, game_id: str) -> None:
        if game_id != self.selected_game_id:
            self.select_game(game_id)
        if not str(self.cfg["games"][game_id].get("url", "")).strip():
            note = str(self.cfg["games"][game_id].get("note", "")).strip()
            if note:
                want_edit = messagebox.askyesno(
                    f"{self.cfg['games'][game_id]['short_title']} — Wkrótce",
                    f"{note}\n\nCzy chcesz teraz wkleić własny link URL?",
                    parent=self,
                )
                if not want_edit:
                    return
            self._open_links_for(game_id)
            return
        try:
            proc, browser, profile_dir = launch_game(self.cfg, game_id)
        except RuntimeError as exc:
            messagebox.showerror("Nie można uruchomić gry", str(exc), parent=self)
            self.set_status("Błąd uruchamiania gry — sprawdź Ustawienia.", THEME["danger"])
            return
        self.running_procs[game_id] = proc
        self.refresh_all()
        self.set_status(f"Uruchomiono {self.cfg['games'][game_id]['short_title']} w {browser.name} • Profil: {profile_dir.name}", THEME["success"])


def main() -> None:
    app = GtaLauncherApp()
    app.mainloop()


if __name__ == "__main__":
    main()
