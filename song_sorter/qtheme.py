"""Material 3 设计 token：颜色角色、字阶、形状、高度、动效、状态层。

纯数据 + 三个纯函数，不碰 Qt。色值由 ``tools/gen_palette.py`` 从 seed 色生成，
写回 ``PALETTES``；运行时只读这份静态常量，零额外依赖、零计算。

布局代码只引用角色名（primary / on_surface / error-container …）与档位名
（title_large / medium / full …），绝不硬编码色值、字号或圆角。
"""

from __future__ import annotations

THEME_LIGHT = "light"
THEME_DARK = "dark"
THEME_SYSTEM = "system"
THEME_CHOICES = (THEME_LIGHT, THEME_DARK)
# 用户偏好：system 表示跟随操作系统，light/dark 是明确选择。
THEME_PREFERENCES = (THEME_SYSTEM, THEME_LIGHT, THEME_DARK)

# seed 色：生成整套 tonal palette 的起点（延续项目主蓝）。
SEED = "#2F6FEB"

# 字体族：系统中文界面字体优先，逐级回退；缺字环境下按顺序取第一个可用的。
FONT_FAMILIES = (
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "PingFang SC",
    "Noto Sans CJK SC",
    "Source Han Sans SC",
    "Segoe UI",
    "sans-serif",
)
FONT_FAMILY = FONT_FAMILIES[0]
FONT_STACK = ", ".join(f'"{name}"' if " " in name else name for name in FONT_FAMILIES)

# Material 3 语义色角色，浅深两套。键集合必须完全一致，tests/test_theme.py 会校验。
#
# 层级职责（设计 D2）：离 chrome 越远越重要，只有三档。
#   chrome（顶部应用栏 / 底部应用栏 / 窗口底色）= surface_container
#   设置面板                                  = surface_container_low
#   结果纸面                                  = surface_container_lowest（唯一带 1dp 描边）
# 方向约定：浅色下越重要越亮（纸面 #ffffff 最亮），深色下越重要越暗（纸面 #0d0e11 最暗）。
# 这与 M3“抬高表面更亮”的通用做法相反，是本界面的刻意选择——按“离 chrome 的距离”
# 排序能让浅深两套沿同一方向单调，避免深色下把纸面调亮后层级方向打结。
PALETTES = {
    "light": {
        "primary": "#0056cf",
        "on_primary": "#ffffff",
        "primary_container": "#dae2ff",
        "on_primary_container": "#001947",
        "secondary": "#585e71",
        "on_secondary": "#ffffff",
        "secondary_container": "#dce2f9",
        "on_secondary_container": "#151b2c",
        "tertiary": "#735572",
        "on_tertiary": "#ffffff",
        "tertiary_container": "#fed7fa",
        "on_tertiary_container": "#2a122c",
        "error": "#ba1a1a",
        "on_error": "#ffffff",
        "error_container": "#ffdad6",
        "on_error_container": "#410002",
        "surface": "#fefbff",
        "on_surface": "#1b1b1f",
        "surface_variant": "#e1e2ec",
        "on_surface_variant": "#44464f",
        "surface_tint": "#0056cf",
        "surface_dim": "#ded9e2",
        "surface_bright": "#fefbff",
        "outline": "#757780",
        "outline_variant": "#c5c6d0",
        "inverse_surface": "#303034",
        "inverse_on_surface": "#f2f0f4",
        "inverse_primary": "#b1c5ff",
        "scrim": "#000000",
        "shadow": "#000000",
        "surface_container_lowest": "#ffffff",
        "surface_container_low": "#f5f3f7",
        "surface_container": "#efedf1",
        "surface_container_high": "#e9e7ec",
        "surface_container_highest": "#e4e2e6",
    },
    "dark": {
        "primary": "#b1c5ff",
        "on_primary": "#002c71",
        "primary_container": "#00419f",
        "on_primary_container": "#dae2ff",
        "secondary": "#c0c6dc",
        "on_secondary": "#2a3042",
        "secondary_container": "#404659",
        "on_secondary_container": "#dce2f9",
        "tertiary": "#e0bbdd",
        "on_tertiary": "#412742",
        "tertiary_container": "#593d59",
        "on_tertiary_container": "#fed7fa",
        "error": "#ffb4ab",
        "on_error": "#690005",
        "error_container": "#93000a",
        "on_error_container": "#ffb4ab",
        "surface": "#131316",
        "on_surface": "#e4e2e6",
        "surface_variant": "#44464f",
        "on_surface_variant": "#c5c6d0",
        "surface_tint": "#b1c5ff",
        "surface_dim": "#0e0e11",
        "surface_bright": "#39393e",
        "outline": "#8f9099",
        "outline_variant": "#44464f",
        "inverse_surface": "#e4e2e6",
        "inverse_on_surface": "#303034",
        "inverse_primary": "#0056cf",
        "scrim": "#000000",
        "shadow": "#000000",
        "surface_container_lowest": "#0d0e11",
        "surface_container_low": "#1b1b1f",
        "surface_container": "#1f1f23",
        "surface_container_high": "#292a2d",
        "surface_container_highest": "#343438",
    },
}

# 全部角色名，按定义顺序；供测试与生成脚本使用。
COLOR_ROLES = tuple(PALETTES[THEME_LIGHT].keys())

# ---------------------------------------------------------------- 字阶

# M3 的 15 档；界面实际用其中 8 档（INTERFACE_TYPE）。
# 值为 (字号, 行高, 字重, 字距 em)。
TYPE_SCALE = {
    "display_large": (57, 64, 400, 0.0),
    "display_medium": (45, 52, 400, 0.0),
    "display_small": (36, 44, 400, 0.0),
    "headline_large": (32, 40, 400, 0.0),
    "headline_medium": (28, 36, 400, 0.0),
    "headline_small": (24, 32, 400, 0.0),
    "title_large": (22, 28, 400, 0.0),
    "title_medium": (16, 24, 500, 0.15),
    "title_small": (14, 20, 500, 0.1),
    "body_large": (16, 24, 400, 0.5),
    "body_medium": (14, 20, 400, 0.25),
    "body_small": (12, 16, 400, 0.4),
    "label_large": (14, 20, 500, 0.1),
    "label_medium": (12, 16, 500, 0.5),
    "label_small": (11, 16, 500, 0.5),
}

# 界面真实使用的 9 档。
INTERFACE_TYPE = (
    "headline_small",
    "title_large",
    "title_medium",
    "body_large",
    "body_medium",
    "body_small",
    "label_large",
    "label_medium",
    "label_small",
)

# ---------------------------------------------------------------- 形状

# 圆角档位（逻辑像素）；full 表示"高度的一半"，运行时用 radius() 换算。
SHAPES = {
    "extra_small": 4,
    "small": 8,
    "medium": 12,
    "large": 16,
    "extra_large": 28,
    "full": -1,
}

# 组件 → 形状档位。半径一律从这里取，各处不再写死数字。
COMPONENT_SHAPE = {
    "text_field": "extra_small",
    "snackbar": "extra_small",
    "menu": "medium",  # 12dp：弹出菜单比芯片更"厚"，靠更大圆角区分层级
    "chip": "small",
    "card": "medium",
    "fab": "large",
    "dialog": "extra_large",
    "button": "full",
    "icon_button": "full",
    "segmented": "full",
}

# ---------------------------------------------------------------- 高度

# M3 elevation 档位 0–5 对应的 surface-tint 叠加比例。
ELEVATION = {
    0: 0.0,
    1: 0.05,
    2: 0.08,
    3: 0.11,
    4: 0.12,
    5: 0.14,
}

# ---------------------------------------------------------------- 动效

# 时长（毫秒）；界面动画不得超过 extra_long。
DURATION = {"short": 100, "medium": 150, "long": 200, "extra_long": 240, "dialog": 250}

# 缓动：强调曲线与标准曲线（都以"慢出"结尾）。
EASING = {
    "emphasized": (0.2, 0.0, 0.0, 1.0),
    "standard": (0.2, 0.0, 0.0, 1.0),
    "decelerate": (0.0, 0.0, 0.0, 1.0),
}

# ---------------------------------------------------------------- 状态层

# 状态层叠加比例；禁用态是"内容 38% 不透明度、容器 12%"。
STATE = {
    "hover": 0.08,
    "focus": 0.10,
    "pressed": 0.10,
    "dragged": 0.16,
    "ripple": 0.12,
    "disabled_content": 0.38,
    "disabled_container": 0.12,
}

# ---------------------------------------------------------------- 间距与度量

# 8dp 网格档位，4 是允许的子网格。
GRID = (4, 8, 12, 16, 24, 32, 48)

# 组件固定度量（逻辑像素）；material-theme 规格逐项校验。
METRICS = {
    # 56dp = M3 桌面密度的顶部应用栏；矮下来的 8dp 全给了结果视口。
    "app_bar": 56,
    "bottom_app_bar": 80,
    "button": 40,
    "icon_button": 40,
    "touch_target": 48,
    "text_field": 56,
    # 套在 M3Labeled 里用：56dp 外壳里标签占顶上 16dp，控件只剩 32dp。
    # 40dp 的分段按钮会顶到标签的下沿，字被框线压住。
    "segmented": 32,
    "switch_width": 52,
    "switch_height": 32,
    "switch_thumb": 24,
    "switch_thumb_off": 16,
    "switch_track_border": 2,
    "checkbox": 18,
    "chip": 32,
    "scrollbar": 4,
    "scrollbar_hover": 8,
    "focus_ring": 3,
    "focus_offset": 2,
    "fab": 56,
    "row": 48,
    "row_two_line": 56,
    "snackbar": 48,
    "snackbar_max": 560,
    "dialog_padding": 24,
    "dialog_min_width": 360,
    "dialog_max_width": 560,
    "menu_min_width": 160,
    # 最小窗口按“最挤的排法”算：顶栏 56 + 上边距 16 + 设置面板 229（窄窗两行选项）
    # + 两区间距 16 + 纸面 262（10 胶囊带 + 40 表头 + 132 视口 + 80 主操作让位带）
    # + 底栏 80 = 659，取 680 留一点呼吸；宽窗面板只有 161，更宽松。
    "min_window": (720, 680),
}

# 内容区密度只有一档（设计 D3）：
# pad 容器内边、gap 同级控件间距、section 分组之间。
# 宽窗与窄窗共用这一组数值，窄窗只改变排列（选项由一行改成两行），不改内边距。
DENSITY = {"pad": 16, "gap": 12, "section": 24}

# 窄于这个宽度就把选项折成两行；只影响排列，不影响内边距。
BREAKPOINT_WIDE = 1000


def palette(theme: str) -> dict[str, str]:
    """按主题名取整套色角色；未知主题回落到浅色。"""
    return PALETTES.get(theme, PALETTES[THEME_LIGHT])


# 当前生效的主题（设计 D1）：自绘控件在构造时从这里取调色板，
# 而不是各自写死浅色再等外部补刷——否则漏一次遍历就留下旧主题色。
_CURRENT_THEME = THEME_LIGHT


def set_current(theme: str) -> str:
    """记下当前生效的主题；未知主题回落到浅色。返回实际生效的值。"""
    global _CURRENT_THEME
    _CURRENT_THEME = theme if theme in PALETTES else THEME_LIGHT
    return _CURRENT_THEME


def current() -> str:
    """当前生效的主题名。"""
    return _CURRENT_THEME


def current_palette() -> dict[str, str]:
    """当前生效主题的整套色角色。"""
    return PALETTES[_CURRENT_THEME]


def _rgb(color: str) -> tuple[int, int, int]:
    text = color.lstrip("#")
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def mix(first: str, second: str, amount: float) -> str:
    """把 ``first`` 向 ``second`` 线性插值 ``amount``（0–1），返回 ``#rrggbb``。"""
    ratio = 0.0 if amount < 0 else 1.0 if amount > 1 else float(amount)
    a, b = _rgb(first), _rgb(second)
    channels = (round(x + (y - x) * ratio) for x, y in zip(a, b))
    return "#" + "".join(f"{c:02x}" for c in channels)


def state(base: str, overlay: str, alpha: float) -> str:
    """状态层复合色：在 ``base`` 上叠 ``overlay``，比例为 ``alpha``（0–1）。"""
    if alpha > 1:  # 允许直接传 8 / 10 / 16 这样的百分数
        alpha = alpha / 100
    return mix(base, overlay, alpha)


def radius(shape: str, height: int | None = None) -> int:
    """形状档位换算成像素半径；``full`` 取高度的一半。"""
    value = SHAPES.get(shape, SHAPES["medium"])
    if value >= 0:
        return value
    return max(0, int(height or 0) // 2)


def relative_luminance(color: str) -> float:
    """WCAG 2.x 相对亮度（已按 sRGB 反伽马）。只用于对比度校验，不参与绘制。"""
    channels = []
    for value in _rgb(color):
        c = value / 255.0
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(first: str, second: str) -> float:
    """WCAG 2.x 对比度，1.0–21.0。正文要求 ≥4.5，次要文字 ≥3.0。"""
    a, b = relative_luminance(first), relative_luminance(second)
    lighter, darker = (a, b) if a >= b else (b, a)
    return (lighter + 0.05) / (darker + 0.05)


def elevation_tint(level: int) -> float:
    """elevation 档位对应的 surface-tint 叠加比例。"""
    return ELEVATION.get(int(level), 0.0)


def font_css(step: str) -> str:
    """把字阶写进 QSS 片段；QSS 只认字号与字重，行高由绘制方按 TYPE_SCALE 用。"""
    size, _line_height, weight, _tracking = TYPE_SCALE.get(step, TYPE_SCALE["body_medium"])
    return f"font-size: {size}px; font-weight: {weight};"


def type_metrics(step: str) -> tuple[int, int, int, float]:
    """取字阶的 (字号, 行高, 字重, 字距)，供自绘文字使用。"""
    return TYPE_SCALE.get(step, TYPE_SCALE["body_medium"])
