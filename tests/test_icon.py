"""应用图标的测试：图案几何、七档尺寸、品牌配色、以及打包用 .ico 的结构。"""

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

# 三层判定的色相区间（design.md D7）。音符渐变末端 #ff5f6d 的色相约 355°，
# 所以暖色带除了 15°–50° 还接受 345°–360°。
FOLDER_HUE = (195.0, 225.0)
NOTE_HUE = (15.0, 50.0)
NOTE_HUE_WRAP = 345.0
MIN_SATURATION = 40
PLATE_TOLERANCE = 6


def setUpModule() -> None:
    # 整个测试进程共用一个 QApplication，避免和 test_theme 抢实例
    QApplication.instance() or QApplication([])


def _is_plate(color: QColor) -> bool:
    target = QColor(appicon.ICON_PLATE)
    return (
        abs(color.red() - target.red()) <= PLATE_TOLERANCE
        and abs(color.green() - target.green()) <= PLATE_TOLERANCE
        and abs(color.blue() - target.blue()) <= PLATE_TOLERANCE
    )


def _is_folder(color: QColor) -> bool:
    if color.saturation() < MIN_SATURATION:
        return False
    low, high = FOLDER_HUE
    return low <= color.hue() <= high


def _is_note(color: QColor) -> bool:
    if color.saturation() < MIN_SATURATION:
        return False
    hue = color.hue()
    low, high = NOTE_HUE
    return low <= hue <= high or hue >= NOTE_HUE_WRAP


def classify(img: QImage, min_alpha: int = 128) -> dict[str, list[tuple[int, int]]]:
    """把图案像素分成三层：folder / note / other；底板与透明区都不返回。

    ``other`` 是抗锯齿混出的低饱和过渡色，只用于核对包围盒，不要求归零。
    """
    out: dict[str, list[tuple[int, int]]] = {"folder": [], "note": [], "other": []}
    for y in range(img.height()):
        for x in range(img.width()):
            color = img.pixelColor(x, y)
            if color.alpha() < min_alpha or _is_plate(color):
                continue
            if _is_folder(color):
                out["folder"].append((x, y))
            elif _is_note(color):
                out["note"].append((x, y))
            else:
                out["other"].append((x, y))
    return out


def bbox(points: list[tuple[int, int]]) -> tuple[int, int, int, int]:
    xs = [x for x, _ in points]
    ys = [y for _, y in points]
    return min(xs), min(ys), max(xs), max(ys)


def first_opaque_x(img: QImage, y: int, min_alpha: int = 128) -> int:
    for x in range(img.width()):
        if img.pixelColor(x, y).alpha() >= min_alpha:
            return x
    return -1


class GlyphTest(unittest.TestCase):
    def test_small_size_keeps_both_colors(self):
        """16 px 也要同时看到文件夹蓝和音符暖色，否则缩小后糊成一块。"""
        layers = classify(appicon.image(16))
        self.assertGreaterEqual(len(layers["folder"]), 20, "16 px 的文件夹色太少")
        self.assertGreaterEqual(len(layers["note"]), 8, "16 px 的音符色太少")

    def test_plate_visible_outside_glyph(self):
        """图案外接框以外仍是纯底板色，说明底板没被图案盖满。"""
        size = 256
        img = appicon.image(size)
        plate = QColor(appicon.ICON_PLATE).name()
        mid = size // 2
        for x, y in ((mid, 12), (mid, size - 13), (12, mid), (size - 13, mid)):
            self.assertEqual(img.pixelColor(x, y).name(), plate, f"({x},{y}) 应为底板色")

    def test_glyph_bbox_and_margins(self):
        """图案外接框 ≤68%，四边留白 ≥12%（design.md D4）。

        只在 256 px 上断言：小尺寸的抗锯齿会把包围盒往外推一两个像素，
        比例断言在小图上没有意义。
        """
        size = 256
        layers = classify(appicon.image(size))
        ink = layers["folder"] + layers["note"] + layers["other"]
        left, top, right, bottom = bbox(ink)
        width = right - left + 1
        height = bottom - top + 1

        self.assertLessEqual(width / size, 0.68, f"图案宽 {width} 超过 68%")
        self.assertLessEqual(height / size, 0.68, f"图案高 {height} 超过 68%")
        self.assertGreaterEqual(left / size, 0.12, f"左留白 {left} 不足 12%")
        self.assertGreaterEqual(top / size, 0.12, f"上留白 {top} 不足 12%")
        self.assertGreaterEqual((size - 1 - right) / size, 0.12, f"右留白不足 12%")
        self.assertGreaterEqual((size - 1 - bottom) / size, 0.12, f"下留白不足 12%")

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

    def test_theme_is_ignored(self):
        """图标自带品牌色，浅色与深色渲染必须逐像素一致。"""
        light = appicon.image(64, qtheme.THEME_LIGHT)
        dark = appicon.image(64, qtheme.THEME_DARK)
        self.assertEqual(light, dark)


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
