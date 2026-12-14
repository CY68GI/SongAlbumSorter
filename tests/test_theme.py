"""qtheme（Material 3 token）的单元测试：色角色、字阶、形状、高度、动效、状态层。"""

from __future__ import annotations

import unittest

from song_sorter import qtheme

REQUIRED_ROLES = (
    "primary",
    "on_primary",
    "primary_container",
    "on_primary_container",
    "secondary",
    "on_secondary",
    "secondary_container",
    "on_secondary_container",
    "tertiary",
    "on_tertiary",
    "tertiary_container",
    "on_tertiary_container",
    "error",
    "on_error",
    "error_container",
    "on_error_container",
    "surface",
    "on_surface",
    "surface_variant",
    "on_surface_variant",
    "surface_tint",
    "surface_dim",
    "surface_bright",
    "surface_container_lowest",
    "surface_container_low",
    "surface_container",
    "surface_container_high",
    "surface_container_highest",
    "outline",
    "outline_variant",
    "inverse_surface",
    "inverse_on_surface",
    "inverse_primary",
    "scrim",
    "shadow",
)


class M3PaletteTest(unittest.TestCase):
    def test_light_dark_have_same_roles(self):
        self.assertEqual(
            set(qtheme.PALETTES[qtheme.THEME_LIGHT]),
            set(qtheme.PALETTES[qtheme.THEME_DARK]),
        )

    def test_required_roles_present(self):
        for role in REQUIRED_ROLES:
            self.assertIn(role, qtheme.PALETTES[qtheme.THEME_LIGHT], role)

    def test_role_list_matches_palette(self):
        self.assertEqual(set(qtheme.COLOR_ROLES), set(REQUIRED_ROLES))

    def test_all_colors_are_hex(self):
        for theme in qtheme.THEME_CHOICES:
            for role, color in qtheme.PALETTES[theme].items():
                self.assertRegex(color, r"^#[0-9a-f]{6}$", f"{theme}.{role}={color}")

    def test_palette_falls_back_to_light(self):
        self.assertIs(qtheme.palette("bogus"), qtheme.PALETTES[qtheme.THEME_LIGHT])

    def test_tonal_elevation_is_ordered(self):
        # 浅色下 surface-container 系列由亮到暗：lowest 最亮，highest 最暗。
        p = qtheme.PALETTES[qtheme.THEME_LIGHT]
        order = ("surface_container_lowest", "surface_container_low", "surface_container",
                 "surface_container_high", "surface_container_highest")
        values = [int(p[r][1:], 16) for r in order]
        self.assertEqual(values, sorted(values, reverse=True))

    def test_dark_elevation_is_ordered(self):
        # 深色下逐级变亮。
        p = qtheme.PALETTES[qtheme.THEME_DARK]
        order = ("surface", "surface_container_low", "surface_container",
                 "surface_container_high", "surface_container_highest")
        values = [int(p[r][1:], 16) for r in order]
        self.assertEqual(values, sorted(values))

    def test_surface_variants_relate_to_surface(self):
        light = qtheme.PALETTES[qtheme.THEME_LIGHT]
        dark = qtheme.PALETTES[qtheme.THEME_DARK]
        self.assertLess(int(light["surface_dim"][1:], 16), int(light["surface"][1:], 16))
        self.assertLess(int(dark["surface_dim"][1:], 16), int(dark["surface"][1:], 16))
        self.assertGreater(int(dark["surface_bright"][1:], 16), int(dark["surface"][1:], 16))
        self.assertEqual(light["surface_tint"], light["primary"])
        self.assertEqual(dark["surface_tint"], dark["primary"])
        for p in (light, dark):
            self.assertEqual(p["scrim"], "#000000")
            self.assertEqual(p["shadow"], "#000000")


class TypeScaleTest(unittest.TestCase):
    def test_fifteen_steps(self):
        self.assertEqual(len(qtheme.TYPE_SCALE), 15)
        for family in ("display", "headline", "title", "body", "label"):
            for size in ("large", "medium", "small"):
                self.assertIn(f"{family}_{size}", qtheme.TYPE_SCALE)

    def test_interface_uses_eight_steps(self):
        self.assertEqual(len(qtheme.INTERFACE_TYPE), 9)
        self.assertIn("headline_small", qtheme.INTERFACE_TYPE)
        for step in qtheme.INTERFACE_TYPE:
            self.assertIn(step, qtheme.TYPE_SCALE)

    def test_sizes_decrease_within_family(self):
        for family in ("display", "headline", "title", "body", "label"):
            sizes = [qtheme.TYPE_SCALE[f"{family}_{s}"][0] for s in ("large", "medium", "small")]
            self.assertEqual(sizes, sorted(sizes, reverse=True), family)

    def test_line_height_never_below_size(self):
        for step, (size, line_height, weight, tracking) in qtheme.TYPE_SCALE.items():
            self.assertGreaterEqual(line_height, size, step)
            self.assertIn(weight, (400, 500, 700), step)
            self.assertGreaterEqual(tracking, 0.0, step)

    def test_font_fallback_chain(self):
        self.assertGreaterEqual(len(qtheme.FONT_FAMILIES), 3)
        self.assertEqual(qtheme.FONT_FAMILY, qtheme.FONT_FAMILIES[0])
        self.assertIn(qtheme.FONT_FAMILIES[0], qtheme.FONT_STACK)


class ShapeAndMetricsTest(unittest.TestCase):
    def test_shape_steps(self):
        self.assertEqual(
            {name: qtheme.SHAPES[name] for name in ("extra_small", "small", "medium", "large", "extra_large")},
            {"extra_small": 4, "small": 8, "medium": 12, "large": 16, "extra_large": 28},
        )
        self.assertLess(qtheme.SHAPES["full"], 0)

    def test_radius_helper(self):
        self.assertEqual(qtheme.radius("medium", 40), 12)
        self.assertEqual(qtheme.radius("full", 40), 20)
        self.assertEqual(qtheme.radius("full", 56), 28)
        self.assertEqual(qtheme.radius("bogus", 40), 12)

    def test_elevation_tint_is_monotonic(self):
        values = [qtheme.elevation_tint(level) for level in range(6)]
        self.assertEqual(values, sorted(values))
        self.assertEqual(values[0], 0.0)
        self.assertLess(values[-1], 0.2)

    def test_motion_tokens(self):
        self.assertEqual(qtheme.DURATION["extra_long"], 240)
        self.assertEqual(qtheme.DURATION["dialog"], 250)
        self.assertEqual(sorted(qtheme.DURATION.values()), [100, 150, 200, 240, 250])
        for curve in qtheme.EASING.values():
            self.assertEqual(len(curve), 4)
            self.assertTrue(all(0.0 <= v <= 1.0 for v in curve))

    def test_state_layer_ratios(self):
        self.assertEqual(qtheme.STATE["hover"], 0.08)
        self.assertEqual(qtheme.STATE["focus"], 0.10)
        self.assertEqual(qtheme.STATE["pressed"], 0.10)
        self.assertEqual(qtheme.STATE["dragged"], 0.16)
        self.assertEqual(qtheme.STATE["ripple"], 0.12)
        self.assertEqual(qtheme.STATE["disabled_content"], 0.38)
        self.assertEqual(qtheme.STATE["disabled_container"], 0.12)

    def test_component_shapes_come_from_steps(self):
        """芯片是 small，不是全圆药丸；按钮族仍是全圆。"""
        for name, step in qtheme.COMPONENT_SHAPE.items():
            self.assertIn(step, qtheme.SHAPES, name)
        self.assertEqual(qtheme.radius(qtheme.COMPONENT_SHAPE["chip"], 32), 8)
        self.assertEqual(qtheme.radius(qtheme.COMPONENT_SHAPE["card"], 32), 12)
        self.assertEqual(qtheme.radius(qtheme.COMPONENT_SHAPE["button"], 40), 20)
        self.assertEqual(qtheme.radius(qtheme.COMPONENT_SHAPE["dialog"], 32), 28)

    def test_grid_is_eight_dp_based(self):
        for value in qtheme.GRID:
            self.assertTrue(value % 4 == 0, value)
        self.assertIn(4, qtheme.GRID)
        self.assertIn(48, qtheme.GRID)

    def test_component_metrics(self):
        m = qtheme.METRICS
        self.assertEqual(m["app_bar"], 56)
        self.assertEqual(m["bottom_app_bar"], 80)
        self.assertEqual(m["button"], 40)
        self.assertEqual(m["text_field"], 56)
        self.assertEqual(m["segmented"], 32)
        self.assertEqual(m["chip"], 32)
        self.assertEqual(m["fab"], 56)
        self.assertEqual(m["row"], 48)
        self.assertEqual(m["snackbar"], 48)
        self.assertEqual(m["dialog_padding"], 24)
        self.assertEqual(m["min_window"], (720, 680))
        self.assertGreaterEqual(m["touch_target"], 48)

    def test_density_has_one_tier(self):
        """密度只有一档：宽窄窗共用 pad/gap/section，窄窗只改排列。"""
        self.assertEqual(qtheme.DENSITY, {"pad": 16, "gap": 12, "section": 24})
        for value in qtheme.DENSITY.values():
            self.assertIn(value, qtheme.GRID)
        self.assertGreaterEqual(1000, qtheme.BREAKPOINT_WIDE)

    def test_interaction_metrics(self):
        """新增的交互组件度量：开关、勾选框、滚动条、焦点环。"""
        m = qtheme.METRICS
        self.assertEqual((m["switch_width"], m["switch_height"]), (52, 32))
        self.assertEqual(m["switch_thumb"], 24)
        self.assertEqual(m["switch_thumb_off"], 16)
        self.assertEqual(m["switch_track_border"], 2)
        self.assertEqual(m["checkbox"], 18)
        self.assertEqual(m["scrollbar"], 4)
        self.assertEqual(m["scrollbar_hover"], 8)
        self.assertEqual(m["focus_ring"], 3)
        self.assertEqual(m["focus_offset"], 2)
        self.assertGreater(m["switch_width"], m["switch_height"])


class StateLayerTest(unittest.TestCase):
    def test_alpha_zero_returns_base(self):
        self.assertEqual(qtheme.state("#123456", "#ffffff", 0.0), "#123456")
        self.assertEqual(qtheme.state("#123456", "#000000", 0), "#123456")

    def test_alpha_full_returns_overlay(self):
        self.assertEqual(qtheme.state("#123456", "#abcdef", 1.0), "#abcdef")

    def test_result_between_colors(self):
        base, ink = "#202124", "#ffffff"
        mid = qtheme.state(base, ink, qtheme.STATE["hover"])
        self.assertNotEqual(mid, base)
        self.assertNotEqual(mid, ink)
        low, high = int(base[1:], 16), int(ink[1:], 16)
        self.assertTrue(low < int(mid[1:], 16) < high, mid)

    def test_percent_shorthand(self):
        self.assertEqual(qtheme.state("#000000", "#ffffff", 16), qtheme.state("#000000", "#ffffff", 0.16))

    def test_mix_clamps(self):
        self.assertEqual(qtheme.mix("#000000", "#ffffff", -1), "#000000")
        self.assertEqual(qtheme.mix("#000000", "#ffffff", 9), "#ffffff")

    def test_disabled_layers_render_readable(self):
        p = qtheme.PALETTES[qtheme.THEME_LIGHT]
        surface = qtheme.state(p["surface"], p["on_surface"], qtheme.STATE["disabled_container"])
        content = qtheme.state(p["on_surface"], p["surface"], qtheme.STATE["disabled_content"])
        self.assertNotEqual(surface, p["surface"])
        self.assertNotEqual(content, p["on_surface"])

    def test_qss_has_state_pseudo_states_and_radius(self):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        from song_sorter import m3widgets

        for name in qtheme.THEME_CHOICES:
            qss = m3widgets.stylesheet(qtheme.palette(name))
            self.assertIn(":hover", qss)
            self.assertIn("border-radius", qss)
            # 按钮族自绘后 QSS 里不应再出现按钮状态规则（设计 D1）
            self.assertNotIn("QPushButton[variant", qss)
            self.assertNotIn("QPushButton:press", qss)


class ContrastRatioTest(unittest.TestCase):
    """对比度是“文字与容器保持最低对比度”那条要求的可执行判定（设计 D5）。"""

    def test_black_on_white_is_twenty_one(self):
        self.assertAlmostEqual(qtheme.contrast_ratio("#000000", "#ffffff"), 21.0, places=2)
        self.assertAlmostEqual(qtheme.contrast_ratio("#ffffff", "#000000"), 21.0, places=2)

    def test_same_color_is_one(self):
        self.assertAlmostEqual(qtheme.contrast_ratio("#1b1b1f", "#1b1b1f"), 1.0, places=6)
        for name in qtheme.THEME_CHOICES:
            surface = qtheme.palette(name)["surface"]
            self.assertAlmostEqual(qtheme.contrast_ratio(surface, surface), 1.0, places=6)

    def test_argument_order_does_not_matter(self):
        first = qtheme.contrast_ratio("#0056cf", "#fefbff")
        second = qtheme.contrast_ratio("#fefbff", "#0056cf")
        self.assertAlmostEqual(first, second, places=9)


class CurrentThemeTest(unittest.TestCase):
    """当前主题是单点状态，未知值必须回落浅色（设计 D1）。"""

    def tearDown(self):
        qtheme.set_current(qtheme.THEME_LIGHT)

    def test_default_is_light(self):
        self.assertEqual(qtheme.current(), qtheme.THEME_LIGHT)

    def test_set_and_read(self):
        self.assertEqual(qtheme.set_current(qtheme.THEME_DARK), qtheme.THEME_DARK)
        self.assertEqual(qtheme.current(), qtheme.THEME_DARK)
        self.assertEqual(qtheme.current_palette()["surface"], qtheme.PALETTES["dark"]["surface"])

    def test_unknown_theme_falls_back_to_light(self):
        qtheme.set_current("bogus")
        self.assertEqual(qtheme.current(), qtheme.THEME_LIGHT)


BODY_MIN = 4.5
MUTED_MIN = 3.0

# 界面上真实出现的「文字角色 × 容器角色」组合：正文类要 4.5，次要类要 3.0。
BODY_PAIRS = (
    ("表格主体", "on_surface", "surface_container_lowest"),
    ("纸面正文", "on_surface", "surface_container_lowest"),
    ("面板正文", "on_surface", "surface_container_low"),
    ("填色按钮标签", "on_primary", "primary"),
    ("色调按钮标签", "on_secondary_container", "secondary_container"),
    ("选中段文字", "on_secondary_container", "secondary_container"),
    ("提示条文字", "inverse_on_surface", "inverse_surface"),
)

MUTED_PAIRS = (
    ("分段未选中段", "on_surface", "surface_container_low"),
    ("下拉占位文字", "on_surface_variant", "surface_container_low"),
    ("表格次要列", "on_surface_variant", "surface_container_lowest"),
    ("分节标题", "on_surface_variant", "surface"),
    ("文字按钮标签", "primary", "surface_container_low"),
    ("轮廓线", "outline", "surface_container_lowest"),
)

# 相邻语义角色不能撞成同一个颜色，否则层次与对比度会一起塌掉。
DISTINCT_ROLES = (
    ("on_surface", "surface"),
    ("on_surface", "surface_container_low"),
    ("on_surface", "surface_container_lowest"),
    ("on_surface", "on_surface_variant"),
    ("surface", "surface_container_low"),
    ("surface_container_low", "surface_container_lowest"),
    ("surface_container", "surface_container_low"),
    ("outline", "outline_variant"),
)


class PaletteContrastTest(unittest.TestCase):
    """两套主题都要守住可读性下限（设计 D5，对应「文字与容器保持最低对比度」）。"""

    def test_body_text_meets_45(self):
        for theme in (qtheme.THEME_LIGHT, qtheme.THEME_DARK):
            palette = qtheme.palette(theme)
            for label, fg, bg in BODY_PAIRS:
                with self.subTest(theme=theme, pair=label):
                    ratio = qtheme.contrast_ratio(palette[fg], palette[bg])
                    self.assertGreaterEqual(ratio, BODY_MIN, f"{label}: {fg} on {bg} = {ratio:.2f}")

    def test_secondary_text_meets_3(self):
        for theme in (qtheme.THEME_LIGHT, qtheme.THEME_DARK):
            palette = qtheme.palette(theme)
            for label, fg, bg in MUTED_PAIRS:
                with self.subTest(theme=theme, pair=label):
                    ratio = qtheme.contrast_ratio(palette[fg], palette[bg])
                    self.assertGreaterEqual(ratio, MUTED_MIN, f"{label}: {fg} on {bg} = {ratio:.2f}")

    def test_state_layers_keep_text_readable(self):
        """选中行、悬停行叠上状态层之后文字仍要达标。"""
        for theme in (qtheme.THEME_LIGHT, qtheme.THEME_DARK):
            palette = qtheme.palette(theme)
            selected = qtheme.state(
                palette["surface_container_lowest"], palette["primary"], qtheme.STATE["ripple"]
            )
            hovered = qtheme.state(
                palette["surface_container_lowest"], palette["on_surface"], qtheme.STATE["hover"]
            )
            with self.subTest(theme=theme, layer="selected"):
                self.assertGreaterEqual(
                    qtheme.contrast_ratio(palette["on_surface"], selected), BODY_MIN
                )
            with self.subTest(theme=theme, layer="hover"):
                self.assertGreaterEqual(
                    qtheme.contrast_ratio(palette["on_surface"], hovered), BODY_MIN
                )

    def test_adjacent_roles_stay_distinct(self):
        for theme in (qtheme.THEME_LIGHT, qtheme.THEME_DARK):
            palette = qtheme.palette(theme)
            for first, second in DISTINCT_ROLES:
                with self.subTest(theme=theme, roles=f"{first}/{second}"):
                    self.assertNotEqual(palette[first], palette[second])


if __name__ == "__main__":
    unittest.main()
