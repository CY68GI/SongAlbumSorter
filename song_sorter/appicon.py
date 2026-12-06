"""应用图标：圆角矩形底板 + 「音符 + 下行箭头」图案，全部由 QPainter 几何绘制。

设计要点（见 openspec/changes/app-icon/design.md）：

- 底板圆角 = 边长 22.5%，图案只用底板对比色一种颜色。
- 图案外接框 = 边长 56%（16–24 px 放大到 70%，否则细节会糊）。
- 三档细节：16–24 只画音符；32–64 音符 + 实心下箭头；96+ 再加一条专辑卡底纹。
- 运行时窗口图标与打包用的 .ico 都调用 ``paint``，保证同一份图案。

颜色取自 :mod:`song_sorter.qtheme` 的语义角色，不在这里写死色值。
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPixmap, QPolygonF

from .qtheme import FONT_FAMILY, PALETTES, THEME_LIGHT  # noqa: F401  (FONT_FAMILY 供调用方参考)

# 窗口 / 可执行文件需要的尺寸档位。
SIZES = (16, 24, 32, 48, 64, 128, 256)

# 底板与图案比例。
PLATE_RADIUS = 0.225
GLYPH_BOX = 0.62
GLYPH_BOX_SMALL = 0.70

# 小尺寸只画音符，中型以上才加箭头，最大的再挂一条底纹。
TIER_SMALL_MAX = 24
TIER_CARD_MIN = 96

# 音符（标准朝向：符头在左下、符干向上）。
HEAD_W = 0.52
HEAD_H = 0.42
HEAD_TILT = -20.0
STEM_W = 0.16

# 「音符 + 箭头」：符头挂在箭头杆左侧，杆底收成实心三角。
ARROW_STEM_W = 0.13
ARROW_TRI_HALF = 0.28

_card_alpha = 0.30

_pixmaps: dict[tuple[str, int], QPixmap] = {}
_icons: dict[str, QIcon] = {}


def _colors(theme: str) -> tuple[QColor, QColor]:
    palette = PALETTES[theme]
    return QColor(palette["primary"]), QColor(palette["on_primary"])


def _plate(painter: QPainter, size: float, color: QColor) -> None:
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    radius = size * PLATE_RADIUS
    painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)


def _head(painter: QPainter, cx: float, cy: float, w: float, h: float, color: QColor) -> None:
    painter.save()
    painter.translate(cx, cy)
    painter.rotate(HEAD_TILT)
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    painter.drawEllipse(QRectF(-w / 2, -h / 2, w, h))
    painter.restore()


def _bar(painter: QPainter, x: float, y: float, w: float, h: float, color: QColor) -> None:
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(x, y, w, h))


def _triangle(painter: QPainter, cx: float, top: float, bottom: float, half: float, color: QColor) -> None:
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    painter.drawPolygon(
        QPolygonF([QPointF(cx - half, top), QPointF(cx + half, top), QPointF(cx, bottom)])
    )


def _note_only(painter: QPainter, size: float, ink: QColor) -> None:
    """16–24 px：一个放大、加粗的四分音符，缩到 16 仍能看出是音符。"""
    g = size * GLYPH_BOX_SMALL
    hw, hh = g * HEAD_W, g * HEAD_H
    stem_w = max(g * STEM_W, size * 0.09)
    head_cx, head_cy = g * 0.34, g * 0.68
    stem_x, stem_y = head_cx + hw * 0.34, g * 0.10
    # 让图案外接框居中，避免视觉上偏到一侧。
    left, right = head_cx - hw / 2, stem_x + stem_w
    top, bottom = min(head_cy - hh / 2, stem_y), max(head_cy + hh / 2, stem_y + g * 0.60)
    painter.save()
    painter.translate(size / 2 - (left + right) / 2, size / 2 - (top + bottom) / 2)
    _head(painter, head_cx, head_cy, hw, hh, ink)
    _bar(painter, stem_x, stem_y, stem_w, g * 0.60, ink)
    painter.restore()


def _note_and_arrow(painter: QPainter, size: float, ink: QColor) -> None:
    """32 px 以上：符头挂在箭头杆左侧，杆向下收成实心三角。"""
    g = size * GLYPH_BOX
    stem_w = g * ARROW_STEM_W
    hw, hh = g * 0.40, g * 0.31
    shaft_x = g * 0.54
    tri_top, tip = g * 0.62, g * 0.92
    head_cx, head_cy = shaft_x - stem_w * 0.5 - hw * 0.40, g * 0.20
    left, right = head_cx - hw / 2, shaft_x + g * ARROW_TRI_HALF
    top, bottom = min(head_cy - hh / 2, g * 0.08), tip
    painter.save()
    painter.translate(size / 2 - (left + right) / 2, size / 2 - (top + bottom) / 2)
    _head(painter, head_cx, head_cy, hw, hh, ink)
    _bar(painter, shaft_x - stem_w / 2, g * 0.08, stem_w, tri_top - g * 0.08, ink)
    _triangle(painter, shaft_x, tri_top, tip, g * ARROW_TRI_HALF, ink)
    painter.restore()


def _card_stripe(painter: QPainter, size: float, ink: QColor) -> None:
    """96 px 以上：脚下一道专辑卡底纹，暗示「收进专辑文件夹」。"""
    color = QColor(ink)
    color.setAlphaF(_card_alpha)
    w = size * 0.44
    h = size * 0.045
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    painter.drawRoundedRect(QRectF((size - w) / 2, size * 0.845, w, h), h / 2, h / 2)


def paint(painter: QPainter, size: int, theme: str = THEME_LIGHT) -> None:
    """在 ``painter`` 上画一枚边长 ``size`` 的图标。"""
    plate_color, ink = _colors(theme)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    _plate(painter, size, plate_color)
    if size <= TIER_SMALL_MAX:
        _note_only(painter, size, ink)
    else:
        if size >= TIER_CARD_MIN:
            _card_stripe(painter, size, ink)
        _note_and_arrow(painter, size, ink)
    painter.restore()


def image(size: int, theme: str = THEME_LIGHT) -> QImage:
    """离屏渲染一张图标（供预览、测试与 .ico 生成使用）。"""
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    painter = QPainter(img)
    paint(painter, size, theme)
    painter.end()
    return img


def pixmap(size: int, theme: str = THEME_LIGHT) -> QPixmap:
    """按尺寸渲染并缓存 ``QPixmap``。"""
    key = (theme, size)
    cached = _pixmaps.get(key)
    if cached is not None:
        return cached
    pm = QPixmap.fromImage(image(size, theme))
    _pixmaps[key] = pm
    return pm


def icon(theme: str = THEME_LIGHT) -> QIcon:
    """七档尺寸的 ``QIcon``，供窗口 / 任务栏使用；同一主题只构建一次。"""
    cached = _icons.get(theme)
    if cached is not None:
        return cached
    ico = QIcon()
    for size in SIZES:
        ico.addPixmap(pixmap(size, theme))
    _icons[theme] = ico
    return ico


def clear_cache() -> None:
    """主题切换或测试之间清空缓存。"""
    _pixmaps.clear()
    _icons.clear()
