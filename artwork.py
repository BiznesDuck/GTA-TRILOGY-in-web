"""Hydra-inspired pure-tkinter Canvas widgets and cinematic GTA Trilogy artwork.

No third-party dependencies — 100% built-in tkinter.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

THEME = {
    "sidebar": "#0d0d10",
    "bg": "#131316",
    "surface": "#18181c",
    "surface_alt": "#1e1e24",
    "card": "#19191e",
    "card_hover": "#222229",
    "card_selected": "#212128",
    "input": "#0f0f12",
    "border": "#27272e",
    "border_light": "#383842",
    "text": "#f4f4f5",
    "text_dim": "#a1a1aa",
    "text_muted": "#71717a",
    "cta_bg": "#f4f4f5",
    "cta_hover": "#dcdce0",
    "cta_fg": "#0d0d10",
    "success": "#4ade80",
    "success_bg": "#112619",
    "success_border": "#1f4d30",
    "warning": "#fbbf24",
    "warning_bg": "#2b200d",
    "warning_border": "#5c4212",
    "danger": "#f87171",
    "danger_bg": "#2b1416",
    "danger_border": "#5c2126",
}

GAME_STYLES = {
    "gta3": {
        "accent": "#60a5fa",
        "accent_hover": "#93c5fd",
        "tag": "LIBERTY CITY",
        "roman": "III",
        "sky_top": "#070b14",
        "sky_mid": "#101c30",
        "sky_bot": "#1f2e47",
    },
    "gtavc": {
        "accent": "#f472b6",
        "accent_hover": "#f9a8d4",
        "tag": "VICE CITY",
        "roman": "VC",
        "sky_top": "#12081e",
        "sky_mid": "#3a1045",
        "sky_bot": "#a21caf",
    },
    "gtasa": {
        "accent": "#fb923c",
        "accent_hover": "#fdba74",
        "tag": "SAN ANDREAS",
        "roman": "SA",
        "sky_top": "#120906",
        "sky_mid": "#451b0b",
        "sky_bot": "#b45309",
    },
}


def draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    **kwargs: object,
) -> int:
    r = max(0.0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _lerp_color(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return (
        f"#{int(r1 + (r2 - r1) * t):02x}"
        f"{int(g1 + (g2 - g1) * t):02x}"
        f"{int(b1 + (b2 - b1) * t):02x}"
    )


def draw_gradient(canvas: tk.Canvas, w: int, h: int, top: str, mid: str, bot: str, bands: int = 44) -> None:
    band_h = h / bands
    for i in range(bands):
        t = i / max(1, bands - 1)
        color = _lerp_color(top, mid, t / 0.56) if t < 0.56 else _lerp_color(mid, bot, (t - 0.56) / 0.44)
        canvas.create_rectangle(0, i * band_h, w, (i + 1) * band_h + 1, fill=color, outline="")


def _draw_bottom_fade(canvas: tk.Canvas, w: int, h: int, start_ratio: float, target_hex: str, steps: int = 18) -> None:
    y0 = h * start_ratio
    sh = (h - y0) / steps
    for i in range(steps):
        t = i / max(1, steps - 1)
        stipple = "gray25" if t < 0.25 else ("gray50" if t < 0.55 else ("gray75" if t < 0.80 else ""))
        canvas.create_rectangle(0, y0 + i * sh, w, y0 + (i + 1) * sh + 1, fill=target_hex, outline="", stipple=stipple)


def _draw_left_fade(canvas: tk.Canvas, w: int, h: int, end_ratio: float, target_hex: str) -> None:
    x_end = w * end_ratio
    for a, b, stipple in ((0.0, 0.42, ""), (0.42, 0.64, "gray75"), (0.64, 0.84, "gray50"), (0.84, 1.0, "gray25")):
        canvas.create_rectangle(x_end * a, 0, x_end * b, h, fill=target_hex, outline="", stipple=stipple)


def _draw_palm(canvas: tk.Canvas, x: float, base_y: float, height: float, color: str, width_scale: float = 1.0) -> None:
    top_x = x + height * 0.11
    top_y = base_y - height
    canvas.create_line(
        x, base_y, x + height * 0.03, base_y - height * 0.52, top_x, top_y,
        smooth=True, fill=color, width=max(3, int(5 * width_scale)),
    )
    for dx1, dy1, dx2, dy2 in (
        (-0.50, -0.10, -0.82, 0.22), (-0.42, -0.34, -0.74, -0.18), (-0.18, -0.45, -0.40, -0.48),
        (0.24, -0.40, 0.64, -0.22), (0.40, -0.16, 0.78, 0.14), (0.18, -0.05, 0.50, 0.30),
    ):
        canvas.create_line(
            top_x, top_y, top_x + height * dx1, top_y + height * dy1, top_x + height * dx2, top_y + height * dy2,
            smooth=True, fill=color, width=max(2, int(4 * width_scale)),
        )


def _draw_gta3_scene(canvas: tk.Canvas, w: int, h: int, is_hero: bool = False) -> None:
    style = GAME_STYLES["gta3"]
    draw_gradient(canvas, w, h, style["sky_top"], style["sky_mid"], style["sky_bot"])
    mx, my, mr = w * (0.78 if is_hero else 0.76), h * 0.28, h * (0.18 if is_hero else 0.16)
    canvas.create_oval(mx - mr * 1.9, my - mr * 1.9, mx + mr * 1.9, my + mr * 1.9, fill="#162944", outline="")
    canvas.create_oval(mx - mr * 1.35, my - mr * 1.35, mx + mr * 1.35, my + mr * 1.35, fill="#1d3a5f", outline="")
    canvas.create_oval(mx - mr, my - mr, mx + mr, my + mr, fill="#bfdbfe", outline="")
    skyline = [
        (0.32, 0.52, 0.37), (0.37, 0.36, 0.43), (0.43, 0.46, 0.49), (0.49, 0.26, 0.55),
        (0.55, 0.40, 0.61), (0.61, 0.20, 0.67), (0.67, 0.38, 0.74), (0.74, 0.30, 0.80),
        (0.80, 0.44, 0.87), (0.87, 0.32, 0.93), (0.93, 0.48, 1.00),
    ]
    if not is_hero:
        skyline = [(0.00, 0.55, 0.10), (0.10, 0.38, 0.20), (0.20, 0.49, 0.32)] + skyline
    for x1f, yf, x2f in skyline:
        canvas.create_rectangle(x1f * w, yf * h, x2f * w, h, fill="#0b111d", outline="")
    win_start = 0.38 if is_hero else 0.12
    for row in range(6):
        wy = h * (0.32 + row * 0.08)
        for col in range(18):
            wx = w * (win_start + col * 0.036)
            if wx <= w * 0.98 and (row * 7 + col * 3) % 5 == 0:
                canvas.create_rectangle(wx, wy, wx + 4, wy + 3, fill="#fbbf24" if (row + col) % 3 == 0 else "#60a5fa", outline="")
    by = h * 0.78
    p1x, p2x = w * 0.48, w * 0.86
    canvas.create_line(0, by, w, by, fill="#1e2d44", width=3)
    canvas.create_line(p1x, h * 0.52, (p1x + p2x) / 2, by, fill="#334a6b", width=2)
    canvas.create_line((p1x + p2x) / 2, by, p2x, h * 0.52, fill="#334a6b", width=2)
    canvas.create_rectangle(p1x - 4, h * 0.50, p1x + 4, h, fill="#090e18", outline="")
    canvas.create_rectangle(p2x - 4, h * 0.50, p2x + 4, h, fill="#090e18", outline="")
    for rx in range(20, w, 30 if is_hero else 24):
        ry = (rx * 19) % int(h * 0.72)
        canvas.create_line(rx, ry, rx - 12, ry + 30, fill="#4f6d94", width=1)


def _draw_gtavc_scene(canvas: tk.Canvas, w: int, h: int, is_hero: bool = False) -> None:
    style = GAME_STYLES["gtavc"]
    draw_gradient(canvas, w, h, style["sky_top"], style["sky_mid"], style["sky_bot"])
    cx, cy, sun_r = w * (0.72 if is_hero else 0.58), h * 0.48, h * (0.31 if is_hero else 0.27)
    canvas.create_oval(cx - sun_r * 1.32, cy - sun_r * 1.32, cx + sun_r * 1.32, cy + sun_r * 1.32, fill="#86198f", outline="")
    canvas.create_oval(cx - sun_r, cy - sun_r, cx + sun_r, cy + sun_r, fill="#f472b6", outline="")
    canvas.create_oval(cx - sun_r * 0.86, cy - sun_r * 0.86, cx + sun_r * 0.86, cy + sun_r * 0.86, fill="#fde047", outline="")
    for i in range(5):
        sy = cy + i * (sun_r * 0.19)
        canvas.create_rectangle(cx - sun_r, sy, cx + sun_r, sy + 3 + i * 1.5, fill="#581c57", outline="")
    hy = h * 0.71
    canvas.create_rectangle(0, hy, w, h, fill="#160621", outline="")
    canvas.create_line(0, hy, w, hy, fill="#22d3ee", width=2)
    origin = w * (0.72 if is_hero else 0.55)
    for gx in range(-6, 13):
        canvas.create_line(origin, hy, gx * (w / 7), h, fill="#e879f9", width=1)
    for gy_f in (0.76, 0.82, 0.89, 0.96):
        canvas.create_line(0, h * gy_f, w, h * gy_f, fill="#22d3ee", width=1)
    for x1f, yf, x2f in ((0.79, 0.48, 0.85), (0.86, 0.38, 0.92), (0.93, 0.52, 1.00)):
        canvas.create_rectangle(x1f * w, yf * h, x2f * w, hy, fill="#110519", outline="")
        canvas.create_line(x1f * w, yf * h, x2f * w, yf * h, fill="#22d3ee", width=2)
    if is_hero:
        _draw_palm(canvas, w * 0.56, h * 0.96, h * 0.68, "#0e0316", 1.15)
        _draw_palm(canvas, w * 0.93, h * 0.95, h * 0.56, "#0e0316", 1.0)
    else:
        _draw_palm(canvas, w * 0.16, h * 0.94, h * 0.66, "#0e0316", 0.9)
        _draw_palm(canvas, w * 0.30, h * 0.88, h * 0.48, "#0e0316", 0.75)


def _draw_gtasa_scene(canvas: tk.Canvas, w: int, h: int, is_hero: bool = False) -> None:
    style = GAME_STYLES["gtasa"]
    draw_gradient(canvas, w, h, style["sky_top"], style["sky_mid"], style["sky_bot"])
    cx, cy, sun_r = w * (0.70 if is_hero else 0.50), h * 0.54, h * (0.33 if is_hero else 0.29)
    canvas.create_oval(cx - sun_r * 1.4, cy - sun_r * 1.4, cx + sun_r * 1.4, cy + sun_r * 1.4, fill="#9a3412", outline="")
    canvas.create_oval(cx - sun_r, cy - sun_r, cx + sun_r, cy + sun_r, fill="#fb923c", outline="")
    canvas.create_oval(cx - sun_r * 0.74, cy - sun_r * 0.74, cx + sun_r * 0.74, cy + sun_r * 0.74, fill="#fef08a", outline="")
    canvas.create_polygon(
        0, h * 0.76, w * 0.20, h * 0.60, w * 0.38, h * 0.68, w * 0.56, h * 0.54,
        w * 0.74, h * 0.64, w * 0.88, h * 0.50, w, h * 0.58, w, h, 0, h,
        smooth=True, fill="#1a0d06", outline="",
    )
    ls = [(0.62, 0.42, 0.66), (0.67, 0.27, 0.72), (0.73, 0.38, 0.77), (0.78, 0.46, 0.82)] if is_hero else [
        (0.58, 0.44, 0.64), (0.65, 0.29, 0.72), (0.73, 0.40, 0.79), (0.80, 0.48, 0.86),
    ]
    for x1f, yf, x2f in ls:
        canvas.create_rectangle(x1f * w, yf * h, x2f * w, h * 0.84, fill="#110905", outline="")
    canvas.create_rectangle(0, h * 0.80, w, h, fill="#0e0906", outline="")
    canvas.create_line(0, h * 0.80, w, h * 0.80, fill="#4ade80", width=2)
    if is_hero:
        _draw_palm(canvas, w * 0.54, h * 0.98, h * 0.76, "#0b0704", 1.2)
        _draw_palm(canvas, w * 0.60, h * 0.96, h * 0.54, "#0b0704", 0.95)
        _draw_palm(canvas, w * 0.90, h * 0.98, h * 0.70, "#0b0704", 1.15)
    else:
        _draw_palm(canvas, w * 0.13, h * 0.96, h * 0.74, "#0b0704", 0.95)
        _draw_palm(canvas, w * 0.26, h * 0.95, h * 0.52, "#0b0704", 0.75)
        _draw_palm(canvas, w * 0.90, h * 0.96, h * 0.62, "#0b0704", 0.9)


def draw_hero_banner(
    canvas: tk.Canvas, game_id: str, w: int, h: int, title: str, year: int,
    status_text: str, status_kind: str, url_text: str, meta_text: str,
    bg_photo: tk.PhotoImage | None = None,
) -> None:
    canvas.delete("all")
    if w < 100 or h < 80:
        return
    if bg_photo is not None:
        canvas.create_image(0, 0, anchor="nw", image=bg_photo)
    elif game_id == "gta3":
        _draw_gta3_scene(canvas, w, h, is_hero=True)
    elif game_id == "gtavc":
        _draw_gtavc_scene(canvas, w, h, is_hero=True)
    else:
        _draw_gtasa_scene(canvas, w, h, is_hero=True)

    style = GAME_STYLES[game_id]
    _draw_left_fade(canvas, w, h, 0.56 if bg_photo is None else 0.62, "#0d0d11")
    _draw_bottom_fade(canvas, w, h, 0.52 if bg_photo is None else 0.50, "#131316")
    canvas.create_line(0, 0, w, 0, fill=style["accent"], width=2)
    draw_rounded_rect(canvas, 1, 1, w - 1, h - 1, 14, fill="", outline=THEME["border"], width=1)

    px, py = 26, 22
    tag_w = max(100, len(style["tag"]) * 8 + 24)
    draw_rounded_rect(canvas, px, py, px + tag_w, py + 26, 12, fill="#0d0d10", outline=style["accent"], width=1)
    canvas.create_text(px + tag_w / 2, py + 13, text=style["tag"], fill=style["accent"], font=("Segoe UI", 8, "bold"))
    px += tag_w + 8

    draw_rounded_rect(canvas, px, py, px + 56, py + 26, 12, fill="#18181c", outline=THEME["border_light"], width=1)
    canvas.create_text(px + 28, py + 13, text=str(year), fill=THEME["text_dim"], font=("Segoe UI", 8, "bold"))
    px += 64

    if status_kind == "running":
        s_bg, s_fg, s_bd = THEME["success_bg"], THEME["success"], THEME["success"]
    elif status_kind == "ready":
        s_bg, s_fg, s_bd = THEME["success_bg"], THEME["success"], THEME["success_border"]
    else:
        s_bg, s_fg, s_bd = THEME["warning_bg"], THEME["warning"], THEME["warning_border"]

    sw = max(98, len(status_text) * 7 + 26)
    draw_rounded_rect(canvas, px, py, px + sw, py + 26, 12, fill=s_bg, outline=s_bd, width=1)
    canvas.create_text(px + sw / 2, py + 13, text=status_text, fill=s_fg, font=("Segoe UI", 8, "bold"))

    if bg_photo is None:
        canvas.create_text(w - 28, h * 0.34, anchor="e", text=style["roman"], fill="#000000", font=("Impact", 52, "bold"), stipple="gray25")
    canvas.create_text(26, h - 102, anchor="w", text=title, fill=THEME["text"], font=("Segoe UI", 22, "bold"))
    canvas.create_text(
        26, h - 62, anchor="w", width=435, text=url_text,
        fill=style["accent"] if status_kind != "soon" else THEME["warning"],
        font=("Consolas", 9) if status_kind != "soon" else ("Segoe UI", 9),
    )
    canvas.create_text(26, h - 26, anchor="w", width=435, text=meta_text, fill=THEME["text_dim"], font=("Segoe UI", 8))


def draw_card_banner(
    canvas: tk.Canvas, game_id: str, w: int, h: int, ready: bool, running: bool = False,
    bg_photo: tk.PhotoImage | None = None,
) -> None:
    canvas.delete("all")
    if bg_photo is not None:
        canvas.create_image(0, 0, anchor="nw", image=bg_photo)
    elif game_id == "gta3":
        _draw_gta3_scene(canvas, w, h, is_hero=False)
    elif game_id == "gtavc":
        _draw_gtavc_scene(canvas, w, h, is_hero=False)
    else:
        _draw_gtasa_scene(canvas, w, h, is_hero=False)

    style = GAME_STYLES[game_id]
    _draw_bottom_fade(canvas, w, h, 0.62, THEME["card"], steps=10)
    if running:
        pill_bg, pill_fg, pill_bd, label = THEME["success_bg"], THEME["success"], THEME["success"], "● W GRZE"
    elif ready:
        pill_bg, pill_fg, pill_bd, label = THEME["success_bg"], THEME["success"], THEME["success_border"], "● DOSTĘPNE"
    else:
        pill_bg, pill_fg, pill_bd, label = THEME["warning_bg"], THEME["warning"], THEME["warning_border"], "● WKRÓTCE"

    pw = max(86, len(label) * 7 + 16)
    draw_rounded_rect(canvas, w - pw - 10, 10, w - 10, 32, 10, fill=pill_bg, outline=pill_bd, width=1)
    canvas.create_text(w - pw / 2 - 10, 21, text=label, fill=pill_fg, font=("Segoe UI", 7, "bold"))
    canvas.create_line(0, h - 1, w, h - 1, fill=style["accent"], width=2)
    canvas.create_text(15, h - 24, anchor="w", text=style["roman"], fill="#000000", font=("Impact", 26, "bold"))
    canvas.create_text(13, h - 26, anchor="w", text=style["roman"], fill="#ffffff", font=("Impact", 26, "bold"))


class RoundedButton(tk.Canvas):
    def __init__(
        self, parent: tk.Misc, text: str, command: Callable[[], None] | None = None,
        width: int = 150, height: int = 38, radius: int = 9,
        bg_color: str = THEME["cta_bg"], hover_color: str = THEME["cta_hover"],
        fg_color: str = THEME["cta_fg"], border_color: str = "",
        font: tuple[str, int, str] = ("Segoe UI", 9, "bold"),
        parent_bg: str = THEME["bg"], disabled: bool = False,
    ) -> None:
        super().__init__(
            parent, width=width, height=height, bg=parent_bg,
            highlightthickness=0, bd=0, cursor="arrow" if disabled else "hand2",
        )
        self._text = text
        self._command = command
        self._width = width
        self._height = height
        self._radius = radius
        self._bg_color = bg_color
        self._hover_color = hover_color
        self._fg_color = fg_color
        self._border_color = border_color
        self._font = font
        self._disabled = disabled
        self._hovered = False
        self._pressed = False
        self.bind("<Enter>", lambda _e: self._set_state(hovered=True))
        self.bind("<Leave>", lambda _e: self._set_state(hovered=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda _e: None if self._disabled else self._set_state(pressed=True))
        self.bind("<ButtonRelease-1>", self._on_release)
        self._render()

    def _set_state(self, *, hovered: bool | None = None, pressed: bool | None = None) -> None:
        if hovered is not None:
            self._hovered = hovered
        if pressed is not None:
            self._pressed = pressed
        self._render()

    def configure_style(
        self, *, text: str | None = None, bg_color: str | None = None,
        hover_color: str | None = None, fg_color: str | None = None,
        border_color: str | None = None, disabled: bool | None = None,
        command: Callable[[], None] | None = None,
    ) -> None:
        if text is not None:
            self._text = text
        if bg_color is not None:
            self._bg_color = bg_color
        if hover_color is not None:
            self._hover_color = hover_color
        if fg_color is not None:
            self._fg_color = fg_color
        if border_color is not None:
            self._border_color = border_color
        if disabled is not None:
            self._disabled = disabled
            self.configure(cursor="arrow" if disabled else "hand2")
        if command is not None:
            self._command = command
        self._render()

    def _render(self) -> None:
        self.delete("all")
        if self._disabled:
            fill, fg, outline = "#1f1f26", THEME["text_muted"], THEME["border"]
        elif self._pressed:
            fill = _lerp_color(self._bg_color, "#000000", 0.14)
            fg, outline = self._fg_color, self._border_color or fill
        elif self._hovered:
            fill, fg, outline = self._hover_color, self._fg_color, self._border_color or self._hover_color
        else:
            fill, fg, outline = self._bg_color, self._fg_color, self._border_color or self._bg_color
        draw_rounded_rect(self, 1, 1, self._width - 1, self._height - 1, self._radius, fill=fill, outline=outline, width=1)
        self.create_text(self._width / 2, self._height / 2, text=self._text, fill=fg, font=self._font)

    def _on_release(self, _e: tk.Event[tk.Misc]) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._render()
        if was_pressed and not self._disabled and self._hovered and self._command:
            self._command()


class SidebarNavItem(tk.Canvas):
    def __init__(
        self, parent: tk.Misc, icon: str, label: str, command: Callable[[], None],
        width: int = 196, height: int = 38, dot_color: str = "",
    ) -> None:
        super().__init__(
            parent, width=width, height=height, bg=THEME["sidebar"],
            highlightthickness=0, bd=0, cursor="hand2",
        )
        self._icon = icon
        self._label = label
        self._command = command
        self._width = width
        self._height = height
        self._dot_color = dot_color
        self._status_dot = ""
        self._active = False
        self._hovered = False
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", lambda _e: self._command())
        self._render()

    def set_state(self, *, active: bool | None = None, status_dot: str | None = None) -> None:
        if active is not None:
            self._active = active
        if status_dot is not None:
            self._status_dot = status_dot
        self._render()

    def _set_hover(self, hovered: bool) -> None:
        self._hovered = hovered
        self._render()

    def _render(self) -> None:
        self.delete("all")
        if self._active:
            draw_rounded_rect(self, 1, 1, self._width - 1, self._height - 1, 8, fill=THEME["card_hover"], outline=THEME["border"], width=1)
            draw_rounded_rect(self, 3, 9, 6, self._height - 9, 2, fill=THEME["text"], outline="")
            text_color, icon_color = THEME["text"], THEME["text"]
        elif self._hovered:
            draw_rounded_rect(self, 1, 1, self._width - 1, self._height - 1, 8, fill="#17171c", outline="", width=0)
            text_color, icon_color = THEME["text"], THEME["text_dim"]
        else:
            text_color, icon_color = THEME["text_dim"], THEME["text_muted"]

        if self._dot_color:
            draw_rounded_rect(self, 14, 11, 30, 27, 4, fill=self._dot_color, outline="")
        else:
            self.create_text(22, self._height / 2, text=self._icon, fill=icon_color, font=("Segoe UI Symbol", 11))

        self.create_text(40, self._height / 2, anchor="w", text=self._label, fill=text_color, font=("Segoe UI", 9, "bold" if self._active else "normal"))
        if self._status_dot:
            self.create_oval(self._width - 18, self._height / 2 - 4, self._width - 10, self._height / 2 + 4, fill=self._status_dot, outline="")
