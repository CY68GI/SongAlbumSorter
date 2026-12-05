"""浅色 / 深色配色：给 ttk 控件和表格统一上色。

tkinter 的 ttk 主题里只有 clam 允许完全自定义颜色，所以两种模式都用 clam，
这样切换时尺寸和观感一致，也不会出现「深色模式下按钮还是白的」。
"""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from tkinter import ttk

THEME_LIGHT = "light"
THEME_DARK = "dark"
THEME_CHOICES = (THEME_LIGHT, THEME_DARK)
THEME_LABELS = {THEME_LIGHT: "浅色", THEME_DARK: "深色"}

PALETTES = {
    THEME_LIGHT: {
        "bg": "#F3F4F6",
        "surface": "#FFFFFF",
        "surface_alt": "#F7F8FA",
        "text": "#1F2328",
        "muted": "#6B7280",
        "border": "#D5D9DE",
        "hairline": "#E3E6EA",
        "accent": "#2F6FEB",
        "accent_fg": "#FFFFFF",
        "primary": "#2F6FEB",
        "primary_hover": "#2560D4",
        "primary_fg": "#FFFFFF",
        "danger_fg": "#B4232A",
        "hover": "#E8EDF5",
        "heading_bg": "#EAECEF",
        "heading_hover": "#E1E4E8",
        "sel_bg": "#2F6FEB",
        "sel_fg": "#FFFFFF",
        "skip_fg": "#8A9199",
        "skip_bg": "#F1F2F4",
        "conflict_bg": "#FBE4E4",
        "conflict_fg": "#8C2B2B",
        "warn_bg": "#FDF6DF",
        "warn_fg": "#7A5C12",
        "scroll": "#D6DBE1",
    },
    THEME_DARK: {
        "bg": "#17181A",
        "surface": "#212226",
        "surface_alt": "#26282C",
        "text": "#E8E9EB",
        "muted": "#9BA1A8",
        "border": "#3A3C42",
        "hairline": "#2C2E33",
        "accent": "#5B9BFF",
        "accent_fg": "#0F1115",
        "primary": "#4C86E8",
        "primary_hover": "#5B95F2",
        "primary_fg": "#0F1115",
        "danger_fg": "#F08A8A",
        "hover": "#2E3136",
        "heading_bg": "#2A2C31",
        "heading_hover": "#34373D",
        "sel_bg": "#2F5D9E",
        "sel_fg": "#FFFFFF",
        "skip_fg": "#7E848D",
        "skip_bg": "#26282C",
        "conflict_bg": "#4A2E2E",
        "conflict_fg": "#F0C0C0",
        "warn_bg": "#3F3826",
        "warn_fg": "#E8C78A",
        "scroll": "#3B3E44",
    },
}

FONT_FAMILY = "Microsoft YaHei UI"


def palette(theme: str) -> dict[str, str]:
    return PALETTES.get(theme, PALETTES[THEME_LIGHT])


def apply_theme(root: tk.Misc, style: ttk.Style, theme: str) -> dict[str, str]:
    """把整套配色刷到 root 和 ttk 样式上，返回当前调色板。"""
    p = palette(theme)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    root.configure(background=p["bg"])
    # 下拉框弹出的列表是 Listbox，不走 ttk 样式，只能用 option 数据库。
    root.option_add("*TCombobox*Listbox.background", p["surface"])
    root.option_add("*TCombobox*Listbox.foreground", p["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", p["sel_bg"])
    root.option_add("*TCombobox*Listbox.selectForeground", p["sel_fg"])
    root.option_add("*Listbox.background", p["surface"])
    root.option_add("*Listbox.foreground", p["text"])
    root.option_add("*Toplevel.background", p["bg"])

    style.configure(
        ".",
        background=p["bg"],
        foreground=p["text"],
        fieldbackground=p["surface"],
        bordercolor=p["border"],
        focuscolor=p["accent"],
        troughcolor=p["bg"],
    )
    style.configure("TFrame", background=p["bg"])
    style.configure("TLabel", background=p["bg"], foreground=p["text"])
    style.configure("Hint.TLabel", background=p["bg"], foreground=p["muted"])
    style.configure("Summary.TLabel", background=p["bg"], foreground=p["text"], font=(FONT_FAMILY, 10, "bold"))

    # —— 版面层级用的样式（D2 / D10）——
    style.configure("Header.TLabel", background=p["bg"], foreground=p["text"], font=(FONT_FAMILY, 15, "bold"))
    style.configure("Footer.TLabel", background=p["bg"], foreground=p["muted"])
    style.configure("Status.TLabel", background=p["bg"], foreground=p["text"])
    style.configure("Card.TFrame", background=p["bg"], bordercolor=p["border"])
    style.configure("Hairline.TFrame", background=p["hairline"])
    style.configure("Banner.TLabel", background=p["warn_bg"], foreground=p["warn_fg"], padding=(10, 6))
    style.configure("Empty.TLabel", background=p["surface"], foreground=p["muted"])

    # 深色切换用：无边框、透明底，hover 才显底色，不跟「执行移动」抢注意力。
    style.configure(
        "Ghost.TButton",
        background=p["bg"],
        foreground=p["muted"],
        bordercolor=p["bg"],
        lightcolor=p["bg"],
        darkcolor=p["bg"],
        padding=(8, 3),
    )
    style.map(
        "Ghost.TButton",
        background=[("active", p["hover"]), ("pressed", p["hover"])],
        foreground=[("active", p["text"]), ("pressed", p["text"])],
        bordercolor=[("focus", p["bg"]), ("active", p["bg"])],
        lightcolor=[("active", p["hover"])],
        darkcolor=[("active", p["hover"])],
    )

    # 主色按钮：lightcolor/darkcolor 必须与底色同值，否则 clam 会描一圈浅色边。
    style.configure(
        "Primary.TButton",
        background=p["primary"],
        foreground=p["primary_fg"],
        bordercolor=p["primary"],
        lightcolor=p["primary"],
        darkcolor=p["primary"],
        padding=(14, 5),
        font=(FONT_FAMILY, 10, "bold"),
    )
    style.map(
        "Primary.TButton",
        background=[("disabled", p["heading_bg"]), ("pressed", p["primary_hover"]), ("active", p["primary_hover"])],
        foreground=[("disabled", p["muted"]), ("pressed", p["primary_fg"]), ("active", p["primary_fg"])],
        bordercolor=[("disabled", p["heading_bg"]), ("pressed", p["primary"]), ("active", p["primary"])],
        lightcolor=[("disabled", p["heading_bg"]), ("pressed", p["primary_hover"]), ("active", p["primary_hover"])],
        darkcolor=[("disabled", p["heading_bg"]), ("pressed", p["primary_hover"]), ("active", p["primary_hover"])],
    )

    style.configure(
        "TButton",
        background=p["surface_alt"],
        foreground=p["text"],
        bordercolor=p["border"],
        lightcolor=p["surface_alt"],
        darkcolor=p["surface_alt"],
        padding=(10, 4),
    )
    style.map(
        "TButton",
        background=[("pressed", p["heading_bg"]), ("active", p["hover"]), ("disabled", p["bg"])],
        foreground=[("disabled", p["muted"])],
        bordercolor=[("focus", p["accent"])],
    )

    style.configure(
        "TEntry",
        fieldbackground=p["surface"],
        foreground=p["text"],
        insertcolor=p["text"],
        bordercolor=p["border"],
        lightcolor=p["accent"],
        darkcolor=p["border"],
    )
    style.map("TEntry", fieldbackground=[("disabled", p["bg"])], foreground=[("disabled", p["muted"])])

    style.configure(
        "TCombobox",
        fieldbackground=p["surface"],
        background=p["surface_alt"],
        foreground=p["text"],
        arrowcolor=p["text"],
        bordercolor=p["border"],
        lightcolor=p["surface"],
        darkcolor=p["surface"],
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", p["surface"]), ("disabled", p["bg"])],
        foreground=[("readonly", p["text"]), ("disabled", p["muted"])],
        selectbackground=[("readonly", p["surface"])],
        selectforeground=[("readonly", p["text"])],
        arrowcolor=[("disabled", p["muted"])],
    )

    style.configure(
        "TCheckbutton",
        background=p["bg"],
        foreground=p["text"],
        indicatorbackground=p["surface"],
        indicatorforeground=p["accent_fg"],
        bordercolor=p["border"],
    )
    style.map(
        "TCheckbutton",
        background=[("active", p["bg"])],
        foreground=[("disabled", p["muted"])],
        indicatorbackground=[("selected", p["accent"]), ("active", p["hover"])],
        indicatorforeground=[("selected", p["accent_fg"])],
    )

    style.configure(
        "Treeview",
        background=p["surface"],
        fieldbackground=p["surface"],
        foreground=p["text"],
        bordercolor=p["border"],
        lightcolor=p["surface"],
        darkcolor=p["surface"],
        rowheight=26,
    )
    style.map(
        "Treeview",
        background=[("selected", p["sel_bg"])],
        foreground=[("selected", p["sel_fg"])],
    )
    style.configure(
        "Treeview.Heading",
        background=p["heading_bg"],
        foreground=p["text"],
        bordercolor=p["border"],
        lightcolor=p["heading_bg"],
        darkcolor=p["heading_bg"],
        relief="flat",
        font=(FONT_FAMILY, 10, "bold"),
    )
    style.map(
        "Treeview.Heading",
        background=[("active", p["heading_hover"])],
        foreground=[("disabled", p["muted"])],
        relief=[("pressed", "flat"), ("active", "flat")],
    )

    for orient in ("Vertical", "Horizontal"):
        style.configure(
            f"{orient}.TScrollbar",
            background=p["scroll"],
            troughcolor=p["bg"],
            bordercolor=p["border"],
            arrowcolor=p["text"],
            lightcolor=p["scroll"],
            darkcolor=p["scroll"],
        )
        style.map(
            f"{orient}.TScrollbar",
            background=[("active", p["hover"]), ("pressed", p["heading_bg"])],
            arrowcolor=[("disabled", p["muted"])],
        )

    return p


def tree_tags(p: dict[str, str]) -> dict[str, dict[str, str]]:
    """表格每行状态对应的颜色。"""
    return {
        "move": {"background": p["surface"], "foreground": p["text"]},
        "skip": {"background": p["skip_bg"], "foreground": p["skip_fg"]},
        "conflict": {"background": p["conflict_bg"], "foreground": p["conflict_fg"]},
        "warn": {"background": p["warn_bg"], "foreground": p["warn_fg"]},
    }


def set_titlebar_dark(root: tk.Misc, dark: bool) -> None:
    """让 Windows 的标题栏也跟着变深（Win10 1809+ / Win11）。

    Win10 上这个属性只在窗口隐藏时设置才会生效，所以可见时要先藏一下再显示，
    代价是切换深/浅色时标题栏闪一下。
    """
    if sys.platform != "win32":
        return
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        value = ctypes.c_int(1 if dark else 0)

        visible = bool(root.winfo_ismapped())
        if visible:
            root.withdraw()
            root.update_idletasks()

        applied = False
        for attribute in (20, 19):  # 20=新版本，19=旧版本 Win10
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
            ) == 0:
                applied = True
                break

        if visible:
            root.deiconify()
            root.update_idletasks()
        if not applied and visible:
            root.lift()
    except Exception:  # noqa: BLE001 - 改不了标题栏也不影响使用
        pass
