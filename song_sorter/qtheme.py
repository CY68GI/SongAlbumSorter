"""Material 3 配色：语义色角色（color roles），浅色与深色各一套。

色值由 ``tools/gen_palette.py`` 从 seed 色用 ``material_color_utilities`` 生成，
写回 ``PALETTES``；运行时只读这份静态常量，零额外依赖、零计算。

布局代码只引用角色名（primary / on_surface / error-container …），绝不硬编码色值。
"""

from __future__ import annotations

THEME_LIGHT = "light"
THEME_DARK = "dark"
THEME_CHOICES = (THEME_LIGHT, THEME_DARK)

# seed 色：生成整套 tonal palette 的起点（延续项目主蓝）。
SEED = "#2F6FEB"

FONT_FAMILY = "Microsoft YaHei UI"

# Material 3 语义色角色，浅深两套。键集合必须完全一致，tests/test_theme.py 会校验。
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
        "outline": "#757780",
        "outline_variant": "#c5c6d0",
        "inverse_surface": "#303034",
        "inverse_on_surface": "#f2f0f4",
        "inverse_primary": "#b1c5ff",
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
        "surface": "#1b1b1f",
        "on_surface": "#e4e2e6",
        "surface_variant": "#44464f",
        "on_surface_variant": "#c5c6d0",
        "outline": "#8f9099",
        "outline_variant": "#44464f",
        "inverse_surface": "#e4e2e6",
        "inverse_on_surface": "#303034",
        "inverse_primary": "#0056cf",
        "surface_container_lowest": "#0d0e11",
        "surface_container_low": "#1b1b1f",
        "surface_container": "#1f1f23",
        "surface_container_high": "#292a2d",
        "surface_container_highest": "#343438",
    },
}

# 全部角色名，按定义顺序；供测试与生成脚本使用。
COLOR_ROLES = tuple(PALETTES[THEME_LIGHT].keys())


def palette(theme: str) -> dict[str, str]:
    """按主题名取整套色角色；未知主题回落到浅色。"""
    return PALETTES.get(theme, PALETTES[THEME_LIGHT])
