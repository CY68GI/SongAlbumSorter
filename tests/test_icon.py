"""应用图标的测试：图案几何、七档尺寸、深色配色、以及打包用 .ico 的结构。"""

from __future__ import annotations

import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from song_sorter import appicon, qtheme  # noqa: E402

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def setUpModule() -> None:
    # 整个测试进程共用一个 QApplication，避免和 test_theme 抢实例
    QApplication.instance() or QApplication([])


def ink_pixels(img: QImage, min_alpha: int = 128) -> list[tuple[int, int]]:
    """返回图案色（白色）像素坐标；底板和透明区都不算。"""
    out: list[tuple[int, int]] = []
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() >= min_alpha and c.red() > 200 and c.green() > 200 and c.blue() > 200:
                out.append((x, y))
    return out


def first_opaque_x(img: QImage, y: int, min_alpha: int = 128) -> int:
    for x in range(img.width()):
        if img.pixelColor(x, y).alpha() >= min_alpha:
            return x
    return -1


class GlyphTest(unittest.TestCase):
    def test_small_size_keeps_note_shape(self):
        """16 px 只画音符：图案必须比底板小，且比宽更高（符干 + 符头）。"""
        ink = ink_pixels(appicon.image(16))
        self.assertGreaterEqual(len(ink), 20, "16 px 的图案要有足够墨量才看得清")
        xs = [x for x, _ in ink]
        ys = [y for _, y in ink]
        left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
        self.assertGreater(bottom - top, right - left, "音符应上下长于左右（符头 + 符干）")
        self.assertGreaterEqual(left, 3, "图案应留出底板边距")
        self.assertLessEqual(right, 12, "图案应留出底板边距")

    def test_plate_visible_outside_glyph(self):
        """图案外接框以外仍是纯底板色，说明底板没被图案盖满。"""
        size = 256
        img = appicon.image(size)
        plate = QColor(qtheme.PALETTES[qtheme.THEME_LIGHT]["primary"]).name()
        mid = size // 2
        for x, y in ((mid, 12), (mid, size - 13), (12, mid), (size - 13, mid)):
            self.assertEqual(img.pixelColor(x, y).name(), plate, f"({x},{y}) 应为底板色")

    def test_corner_radius_is_22_5_percent(self):
        img = appicon.image(256)
        # 沿 45° 对角线找到底板边界：距角点 (1 - 1/√2) × 半径
        offset = 0
        while offset < img.width() and img.pixelColor(offset, offset).alpha() < 128:
            offset += 1
        radius = offset / (1 - 2 ** -0.5)
        self.assertGreaterEqual(radius, 56, f"256 px 圆角应约 58（22.5%），实测 {radius:.1f}")
        self.assertLessEqual(radius, 60, f"256 px 圆角应约 58（22.5%），实测 {radius:.1f}")

    def test_corners_are_transparent(self):
        img = appicon.image(64)
        for x, y in ((0, 0), (63, 0), (0, 63), (63, 63)):
            self.assertEqual(img.pixelColor(x, y).alpha(), 0, f"({x},{y}) 应透明")

    def test_dark_theme_uses_dark_primary(self):
        light = appicon.image(64, qtheme.THEME_LIGHT)
        dark = appicon.image(64, qtheme.THEME_DARK)
        center = 32
        light_plate = light.pixelColor(6, 6).name()
        dark_plate = dark.pixelColor(6, 6).name()
        self.assertEqual(light_plate, qtheme.PALETTES[qtheme.THEME_LIGHT]["primary"])
        self.assertEqual(dark_plate, qtheme.PALETTES[qtheme.THEME_DARK]["primary"])
        self.assertNotEqual(light_plate, dark_plate)
        self.assertIsNotNone(center)


class IconTest(unittest.TestCase):
    def setUp(self):
        appicon.clear_cache()

    def test_icon_has_all_sizes(self):
        ico = appicon.icon()
        sizes = {(s.width(), s.height()) for s in ico.availableSizes()}
        for size in appicon.SIZES:
            self.assertIn((size, size), sizes, f"缺少 {size} px")
        self.assertFalse(ico.isNull())

    def test_icon_pixmap_not_null_for_every_size(self):
        for size in appicon.SIZES:
            self.assertFalse(appicon.pixmap(size).isNull(), f"{size} px 渲染为空")

    def test_icon_is_cached(self):
        self.assertIs(appicon.icon(), appicon.icon())


class IcoFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools import gen_icon

        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "app-icon.ico"
        gen_icon.write_ico(cls.path, sizes=(16, 32, 48, 256))
        cls.data = cls.path.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def entries(self) -> list[tuple[int, int, int, int]]:
        """解析 ICONDIR / ICONDIRENTRY，返回 (边长, 字节数, 偏移)。"""
        reserved, kind, count = struct.unpack("<HHH", self.data[:6])
        self.assertEqual((reserved, kind), (0, 1), "ICONDIR 头应为 0/1")
        out = []
        for index in range(count):
            start = 6 + index * 16
            width, height, colors, res, planes, bpp, length, offset = struct.unpack(
                "<BBBBHHII", self.data[start:start + 16]
            )
            self.assertEqual((width, height, colors, res, planes, bpp), (width, height, 0, 0, 1, 32))
            out.append((width or 256, length, offset))
        return out

    def test_contains_required_sizes(self):
        sizes = [size for size, _, _ in self.entries()]
        self.assertEqual(sizes, [16, 32, 48, 256])

    def test_each_payload_decodes(self):
        for size, length, offset in self.entries():
            blob = self.data[offset:offset + length]
            self.assertEqual(blob[:8], PNG_MAGIC, f"{size} px 载荷应为 PNG")
            img = QImage()
            self.assertTrue(img.loadFromData(blob, "PNG"), f"{size} px 载荷解码失败")
            self.assertEqual((img.width(), img.height()), (size, size))
            self.assertGreater(img.pixelColor(size // 2, size // 2).alpha(), 0, "中心不应透明")

    def test_offsets_match_payload_sizes(self):
        entries = self.entries()
        expected_start = 6 + 16 * len(entries)
        self.assertEqual(entries[0][2], expected_start)
        for (size, length, offset), (_, next_length, next_offset) in zip(entries, entries[1:]):
            self.assertEqual(offset + length, next_offset, f"{size} px 之后偏移不连续")


if __name__ == "__main__":
    unittest.main()
