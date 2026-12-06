"""qtheme（Material 3 配色）的单元测试：色角色完整性、浅深一致、状态层。"""

from __future__ import annotations

import unittest

from song_sorter import qtheme

REQUIRED_ROLES = (
    "primary",
    "on_primary",
    "primary_container",
    "on_primary_container",
    "error",
    "on_error",
    "error_container",
    "on_error_container",
    "surface",
    "on_surface",
    "surface_variant",
    "on_surface_variant",
    "surface_container_lowest",
    "surface_container_low",
    "surface_container",
    "surface_container_high",
    "surface_container_highest",
    "outline",
    "outline_variant",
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


class StateLayerTest(unittest.TestCase):
    def test_qss_has_state_pseudo_states_and_radius(self):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        from song_sorter.qgui import MainWindow

        win = MainWindow()
        qss = win._qss()
        self.assertIn(":hover", qss)
        self.assertIn(":pressed", qss)
        self.assertIn("border-radius", qss)
        win.close()


if __name__ == "__main__":
    unittest.main()
