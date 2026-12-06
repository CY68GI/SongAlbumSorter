"""qicons（代码绘制图标）的测试：数量、网格边界、渲染非空、颜色与缓存。"""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from song_sorter import qicons, qtheme  # noqa: E402

REQUIRED = (
    "check",
    "arrow_downward",
    "folder_open",
    "refresh",
    "history",
    "light_mode",
    "dark_mode",
    "more_vert",
    "expand_more",
    "close",
    "error",
    "undo",
    "drive_file_move",
    "chevron_right",
    "music_note",
)


def setUpModule() -> None:
    # 与 test_theme / test_icon 共用同一个 QApplication 单例
    global _app
    _app = QGuiApplication.instance() or QApplication([])


def _opaque(pixmap, threshold: int = 0) -> int:
    image = pixmap.toImage()
    return sum(
        1
        for y in range(image.height())
        for x in range(image.width())
        if image.pixelColor(x, y).alpha() > threshold
    )


def _glyph_pixels(image, color: str) -> int:
    from PySide6.QtGui import QColor

    want = QColor(color)
    return sum(
        1
        for y in range(image.height())
        for x in range(image.width())
        if abs(image.pixelColor(x, y).red() - want.red()) < 24
        and abs(image.pixelColor(x, y).green() - want.green()) < 24
        and abs(image.pixelColor(x, y).blue() - want.blue()) < 24
        and image.pixelColor(x, y).alpha() > 200
    )


class PathTest(unittest.TestCase):
    def test_all_required_icons_exist(self):
        for name in REQUIRED:
            self.assertIn(name, qicons.PATHS, name)
            self.assertTrue(qicons.PATHS[name].strip(), name)

    def test_unknown_icon_raises(self):
        with self.assertRaises(KeyError):
            qicons.path_of("no_such_icon")

    def test_paths_stay_inside_24_grid(self):
        for name in qicons.names():
            rect = qicons.path_of(name).boundingRect()
            self.assertGreaterEqual(rect.left(), -0.5, name)
            self.assertGreaterEqual(rect.top(), -0.5, name)
            self.assertLessEqual(rect.right(), 24.5, name)
            self.assertLessEqual(rect.bottom(), 24.5, name)
            self.assertGreater(rect.width(), 3.0, name)
            self.assertGreater(rect.height(), 3.0, name)

    def test_path_parser_handles_relative_and_curves(self):
        path = qicons.build_path("M2 12h4l2-4 2 8z")
        self.assertAlmostEqual(path.boundingRect().left(), 2.0, places=3)
        self.assertAlmostEqual(path.boundingRect().right(), 10.0, places=3)
        arc = qicons.build_path("M4 12a8 8 0 1 0 16 0a8 8 0 1 0 -16 0z")
        self.assertAlmostEqual(arc.boundingRect().width(), 16.0, places=2)
        self.assertAlmostEqual(arc.boundingRect().height(), 16.0, places=2)


class RenderTest(unittest.TestCase):
    def test_every_icon_renders_at_three_sizes(self):
        for name in qicons.names():
            for size in (16, 20, 24):
                pix = qicons.pixmap(name, size, "#000000", dpr=1.0)
                self.assertFalse(pix.isNull(), f"{name}@{size}")
                self.assertEqual(pix.width(), size, f"{name}@{size}")
                self.assertGreater(_opaque(pix), 3, f"{name}@{size}")

    def test_dark_and_light_colors_differ(self):
        for name in qicons.names():
            light = qicons.pixmap(name, 24, "#1b1b1f", dpr=1.0).toImage()
            dark = qicons.pixmap(name, 24, "#e4e2e6", dpr=1.0).toImage()
            self.assertGreater(_glyph_pixels(light, "#1b1b1f"), 3, name)
            self.assertGreater(_glyph_pixels(dark, "#e4e2e6"), 3, name)
            self.assertEqual(_glyph_pixels(light, "#e4e2e6"), 0, name)

    def test_icons_are_transparent_outside_glyph(self):
        pix = qicons.pixmap("check", 24, "#000000", dpr=1.0)
        image = pix.toImage()
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(image.pixelColor(23, 23).alpha(), 0)

    def test_high_dpi_renders_physical_pixels(self):
        pix = qicons.pixmap("check", 20, "#000000", dpr=2.0)
        self.assertEqual(pix.width(), 40)
        self.assertEqual(pix.devicePixelRatio(), 2.0)

    def test_cache_returns_same_pixmap(self):
        first = qicons.pixmap("undo", 24, "#0056cf", dpr=1.0)
        second = qicons.pixmap("undo", 24, "#0056cf", dpr=1.0)
        self.assertIs(first, second)
        qicons.clear_cache()
        third = qicons.pixmap("undo", 24, "#0056cf", dpr=1.0)
        self.assertIsNot(first, third)

    def test_icon_wraps_multiple_scales(self):
        icon = qicons.icon("error", 20, qtheme.PALETTES["light"]["error"])
        self.assertFalse(icon.isNull())
        self.assertTrue(icon.availableSizes())


class PaintTest(unittest.TestCase):
    def test_paint_keeps_aspect_ratio(self):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QPainter, QPixmap

        canvas = QPixmap(40, 20)
        canvas.fill(QColor("#ffffff"))
        painter = QPainter(canvas)
        qicons.paint(painter, "close", QRectF(0, 0, 40, 20), "#000000")
        painter.end()
        painted = _glyph_pixels(canvas.toImage(), "#000000")
        self.assertGreater(painted, 10)
        self.assertLess(painted, 40 * 20)


if __name__ == "__main__":
    unittest.main()
