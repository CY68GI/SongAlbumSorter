"""应用图标：深墨蓝底板 + macOS 风格分层文件夹 + 斜插进去的八分音符。

设计见 ``openspec/changes/app-icon-v2/design.md``：

- 图案外接框约 67% × 65%，四边留白 ≥12%，比旧版更饱满；
- 颜色是图标自己的品牌色（下面的 ``ICON_*`` 常量），不取自
  :mod:`song_sorter.qtheme`；``theme`` 参数为兼容保留，两个主题的渲染结果完全一致；
- 三档细节：16–24 简化（去 tab / 描边 / 高光）、32–48 去描边与高光、≥64 完整版
  （三层渐变 + tab + 描边 + 接缝高光）。
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)

from .qtheme import THEME_LIGHT

SIZES = (16, 24, 32, 48, 64, 128, 256)

# —— 品牌色：图标自带色板，与主题语义色无关（design.md D5）——
ICON_PLATE = "#16233a"
ICON_FOLDER_BACK = "#1a5288"
ICON_FOLDER_TOP = "#57a9f5"
ICON_FOLDER_BOTTOM = "#2c7fdc"
ICON_FOLDER_FRONT = "#3f8fe6"
ICON_NOTE_TOP = "#ffc247"
ICON_NOTE_BOTTOM = "#ff5f6d"
ICON_NOTE = "#ffbe4d"

# —— 几何：全部以图标边长 S 为基准（design.md D4）——
PLATE_RADIUS = 0.225
FOLDER_X = 0.170
FOLDER_Y = 0.430
FOLDER_W = 0.660
FOLDER_H = 0.440
FOLDER_RADIUS = 0.062
FLAP_BOTTOM_RADIUS = 0.058
TAB_H = 0.130
TAB_W_RATIO = 0.46
TAB_RADIUS = 0.050
SEAM_Y = 0.673
FLAP_RADIUS = 0.018
STROKE = 0.012
HIGHLIGHT_ALPHA = 0.24
HIGHLIGHT_H = 0.010

TIER_SMALL_MAX = 24
TIER_MID_MAX = 48

# —— 音符字形：手写 24 × 24 网格，符杆顶(3) 到符头底(21) 共 18 单位 ——
GLYPH_UNITS = 18.0
NOTE_H = 0.500
NOTE_H_SMALL = 0.580
NOTE_ANGLE = -16.0
NOTE_HEAD_X = 0.470
NOTE_HEAD_Y = 0.640
HEAD_UNITS = 4.0
HEAD_CX = 10.0         # 网格上的符头圆心
HEAD_CY = 17.0
STEM_TOP = 14.0        # 相对符头圆心：(3 - 17) 取绝对值
STEM_RIGHT = 4.1       # 14.1 - 10
STEM_W_UNITS = 1.4
MIN_STEM_PX = 1.4
MIN_STEM_PX_SMALL = 1.5
MIN_HEAD_PX_SMALL = 2.4

_pixmaps: dict[tuple[str, int], QPixmap] = {}
_icons: dict[str, QIcon] = {}


def _plate(painter: QPainter, size: float) -> None:
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(ICON_PLATE))
    painter.drawRoundedRect(
        QRectF(0.0, 0.0, size, size), size * PLATE_RADIUS, size * PLATE_RADIUS
    )


def _folder_path(size: float, with_tab: bool) -> QPainterPath:
    """文件夹外壳轮廓：主体圆角矩形与左上 tab 合成一条闭合路径。"""
    x0 = size * FOLDER_X
    y0 = size * FOLDER_Y
    x1 = x0 + size * FOLDER_W
    y1 = y0 + size * FOLDER_H
    r = size * FOLDER_RADIUS

    path = QPainterPath()
    if with_tab:
        tw = size * FOLDER_W * TAB_W_RATIO
        ty = y0 - size * TAB_H
        tr = size * TAB_RADIUS
        path.moveTo(x0, ty + tr)
        path.arcTo(QRectF(x0, ty, 2 * tr, 2 * tr), 180, -90)
        path.lineTo(x0 + tw - tr, ty)
        path.arcTo(QRectF(x0 + tw - 2 * tr, ty, 2 * tr, 2 * tr), 90, -90)
        path.lineTo(x0 + tw, y0)
        path.lineTo(x1 - r, y0)
        path.arcTo(QRectF(x1 - 2 * r, y0, 2 * r, 2 * r), 90, -90)
    else:
        path.moveTo(x0, y0 + r)
        path.arcTo(QRectF(x0, y0, 2 * r, 2 * r), 180, -90)
        path.lineTo(x1 - r, y0)
        path.arcTo(QRectF(x1 - 2 * r, y0, 2 * r, 2 * r), 90, -90)
    path.lineTo(x1, y1 - r)
    path.arcTo(QRectF(x1 - 2 * r, y1 - 2 * r, 2 * r, 2 * r), 0, -90)
    path.lineTo(x0 + r, y1)
    path.arcTo(QRectF(x0, y1 - 2 * r, 2 * r, 2 * r), 270, -90)
    path.closeSubpath()
    return path


def _flap_path(size: float) -> QPainterPath:
    """前挡板：从接缝一直盖到文件夹底部，上沿小圆角。"""
    x0 = size * FOLDER_X
    x1 = x0 + size * FOLDER_W
    y1 = size * (FOLDER_Y + FOLDER_H)
    seam = size * SEAM_Y
    rt = size * FLAP_RADIUS
    rb = size * FLAP_BOTTOM_RADIUS

    path = QPainterPath()
    path.moveTo(x0 + rt, seam)
    path.lineTo(x1 - rt, seam)
    path.arcTo(QRectF(x1 - 2 * rt, seam, 2 * rt, 2 * rt), 90, -90)
    path.lineTo(x1, y1 - rb)
    path.arcTo(QRectF(x1 - 2 * rb, y1 - 2 * rb, 2 * rb, 2 * rb), 0, -90)
    path.lineTo(x0 + rb, y1)
    path.arcTo(QRectF(x0, y1 - 2 * rb, 2 * rb, 2 * rb), 270, -90)
    path.lineTo(x0, seam + rt)
    path.arcTo(QRectF(x0, seam, 2 * rt, 2 * rt), 180, -90)
    path.closeSubpath()
    return path


def _note_shapes(
    stem_w: float, head_r: float
) -> tuple[QPainterPath, QPainterPath, QPainterPath]:
    """24×24 网格上的三个子路径：符头、符杆、弯符尾（绝对网格坐标）。

    网格里符头圆心 (10, 17)、半径 4，符杆 x 12.7 起、顶端 y 3，符尾从杆顶
    向右下扫成月牙——符尾不用方块，放大后不至于像锤子头。
    """
    top = HEAD_CY - STEM_TOP

    head = QPainterPath()
    head.addEllipse(QRectF(HEAD_CX - head_r, HEAD_CY - head_r, 2 * head_r, 2 * head_r))

    stem = QPainterPath()
    stem.addRect(QRectF(HEAD_CX + STEM_RIGHT - stem_w, top, stem_w, STEM_TOP))

    flag = QPainterPath()
    flag.moveTo(HEAD_CX + STEM_RIGHT - STEM_W_UNITS, top)
    flag.lineTo(HEAD_CX + STEM_RIGHT, top)
    flag.cubicTo(17.6, 3.7, 19.4, 6.6, 19.2, 10.8)
    flag.cubicTo(17.7, 8.6, 16.0, 7.1, 13.5, 6.2)
    flag.closeSubpath()
    return head, stem, flag


def _note(painter: QPainter, size: float, small: bool) -> None:
    """八分音符：符头、符杆、符尾三个子路径分别填充。

    合并成一条路径填充会按默认的奇偶规则在符头与符杆的重叠处挖出空洞，
    所以这里逐个 ``drawPath``，共用同一个画刷。渐变沿整颗音符的外接框对角
    线（与定稿草图一致）：符尾取顶端琥珀，符头拿到底端珊瑚。
    """
    scale = size * (NOTE_H_SMALL if small else NOTE_H) / GLYPH_UNITS
    head_r = HEAD_UNITS
    stem_w = STEM_W_UNITS
    if small:
        head_r = max(head_r, MIN_HEAD_PX_SMALL / scale)
        stem_w = max(stem_w, MIN_STEM_PX_SMALL / scale)
    else:
        stem_w = max(stem_w, MIN_STEM_PX / scale)

    transform = QTransform()
    transform.translate(size * NOTE_HEAD_X, size * NOTE_HEAD_Y)
    transform.rotate(NOTE_ANGLE)
    transform.scale(scale, scale)
    transform.translate(-HEAD_CX, -HEAD_CY)
    shapes = [transform.map(shape) for shape in _note_shapes(stem_w, head_r)]

    painter.save()
    painter.setPen(Qt.NoPen)
    box = shapes[0].boundingRect()
    for shape in shapes[1:]:
        box = box.united(shape.boundingRect())
    gradient = QLinearGradient(box.topLeft(), box.bottomRight())
    # 小档位避开最亮的顶端色：橙黄在十几个像素里容易与前挡板抢对比。
    gradient.setColorAt(0.0, QColor(ICON_NOTE if small else ICON_NOTE_TOP))
    gradient.setColorAt(1.0, QColor(ICON_NOTE_BOTTOM))
    painter.setBrush(gradient)

    for shape in shapes:
        painter.drawPath(shape)
    painter.restore()


def paint(painter: QPainter, size: int, theme: str = THEME_LIGHT) -> None:
    """在 ``painter`` 的 (0, 0, size, size) 区域画一个图标。

    ``theme`` 仅为兼容旧调用保留，两个主题渲染结果一致。
    """
    del theme
    length = float(size)
    small = size <= TIER_SMALL_MAX
    complete = size > TIER_MID_MAX

    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)

    _plate(painter, length)

    # 外壳：深色内壁，完整档再加一圈浅蓝描边
    shell = _folder_path(length, with_tab=not small)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(ICON_FOLDER_BACK))
    painter.drawPath(shell)
    if complete:
        stroke = max(1.0, length * STROKE)
        painter.setPen(QPen(QColor(ICON_FOLDER_TOP).lighter(112), stroke))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(shell)
        painter.setPen(Qt.NoPen)

    # 音符：从上方插进文件夹
    _note(painter, length, small)

    # 前挡板：盖住符头下方约 35%
    x0 = length * FOLDER_X
    seam = length * SEAM_Y
    if small:
        painter.setBrush(QColor(ICON_FOLDER_FRONT))
    else:
        gradient = QLinearGradient(x0, seam, x0, length * (FOLDER_Y + FOLDER_H))
        gradient.setColorAt(0.0, QColor(ICON_FOLDER_TOP))
        gradient.setColorAt(1.0, QColor(ICON_FOLDER_BOTTOM))
        painter.setBrush(gradient)
    painter.drawPath(_flap_path(length))

    # 接缝上沿的白色高光
    if complete:
        band = max(1.0, length * HIGHLIGHT_H)
        inset = length * 0.05
        painter.setBrush(QColor(255, 255, 255, round(255 * HIGHLIGHT_ALPHA)))
        painter.drawRoundedRect(
            QRectF(
                x0 + inset,
                seam,
                length * FOLDER_W - 2 * inset,
                band,
            ),
            band / 2,
            band / 2,
        )

    painter.restore()


def image(size: int, theme: str = THEME_LIGHT) -> QImage:
    out = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    try:
        paint(painter, size, theme)
    finally:
        painter.end()
    return out


def pixmap(size: int, theme: str = THEME_LIGHT) -> QPixmap:
    key = (theme, size)
    cached = _pixmaps.get(key)
    if cached is None:
        cached = QPixmap.fromImage(image(size, theme))
        _pixmaps[key] = cached
    return cached


def icon(theme: str = THEME_LIGHT) -> QIcon:
    cached = _icons.get(theme)
    if cached is None:
        cached = QIcon()
        for size in SIZES:
            cached.addPixmap(pixmap(size, theme))
        _icons[theme] = cached
    return cached


def clear_cache() -> None:
    _pixmaps.clear()
    _icons.clear()
