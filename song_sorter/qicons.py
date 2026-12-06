"""代码绘制的界面图标：Material Symbols 路径数据，全部画在 24×24 网格上。

不依赖图标字体、SVG 或 PNG 文件；解析一次成 ``QPainterPath``，按
（名称、尺寸、DPI、颜色）缓存成 ``QPixmap``。主题切换时调用 ``clear_cache()``。

路径数据取自 Google Material Symbols（Apache-2.0），见 README 的出处说明。
"""

from __future__ import annotations

import math
import re

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPainterPath, QPixmap

# 24×24 网格上的 SVG path 数据。
PATHS = {
    "music_note": "M12 3v10.55A4 4 0 1 0 14 17V7h4V3h-6z",
    "help": (
        "M11 18h2v-2h-2v2zm1-16C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z"
        "m0 18c-4.41 0-8-3.59-8-8s3.59-8 8-8 8 3.59 8 8-3.59 8-8 8zm0-14c-2.21 0-4 1.79-4 4h2"
        "c0-1.1.9-2 2-2s2 .9 2 2c0 2-3 1.75-3 5h2c0-2.25 3-2.5 3-5 0-2.21-1.79-4-4-4z"
    ),
    "arrow_downward": "M20 12l-1.41-1.41L13 16.17V4h-2v12.17l-5.58-5.59L4 12l8 8 8-8z",
    "folder_open": (
        "M20 6h-8l-2-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2z"
        "M20 18H4V8h16v10z"
    ),
    "refresh": (
        "M17.65 6.35A8 8 0 1 0 20 12h-2.08a6 6 0 1 1-1.77-4.24L13 11h7V4l-2.35 2.35z"
    ),
    "history": (
        "M13 3a9 9 0 0 0-9 9H1l3.96 3.96L9 12H6a7 7 0 1 1 2.05 4.95l-1.42 1.42"
        "A9 9 0 1 0 13 3zM12 8v5l4.28 2.54.72-1.21-3.5-2.08V8H12z"
    ),
    "light_mode": (
        "M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10z"
        "M11 1h2v3h-2zM11 20h2v3h-2zM1 11h3v2H1zM20 11h3v2h-3z"
        "M4.2 2.8l2.1 2.1-1.4 1.4-2.1-2.1zM17.7 16.3l2.1 2.1-1.4 1.4-2.1-2.1z"
        "M18.3 4.2l1.4 1.4-2.1 2.1-1.4-1.4zM5.6 17.7l1.4 1.4-2.1 2.1-1.4-1.4z"
    ),
    "dark_mode": (
        "M12 3a9 9 0 1 0 9 9c0-.46-.04-.92-.1-1.36A5.5 5.5 0 0 1 12 3z"
    ),
    "more_vert": (
        "M12 8a2 2 0 1 0 0-4 2 2 0 0 0 0 4zm0 2a2 2 0 1 0 0 4 2 2 0 0 0 0-4z"
        "m0 6a2 2 0 1 0 0 4 2 2 0 0 0 0-4z"
    ),
    "expand_more": "M16.59 8.59 12 13.17 7.41 8.59 6 10l6 6 6-6z",
    "close": (
        "M19 6.41 17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41"
        " 17.59 19 19 17.59 13.41 12 19 6.41z"
    ),
    "check": "M9 16.17 4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z",
    "error": (
        "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"
    ),
    "undo": (
        "M12.5 8A8.5 8.5 0 0 0 5.6 10.6L2 7v9h9l-3.62-3.62A6.5 6.5 0 1 1 20.1 13"
        "l2.37-.78A9 9 0 0 0 12.5 8z"
    ),
    "drive_file_move": (
        "M20 6h-8l-2-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2z"
        "m-6 12v-3h-3v-2h3V9l4 4.5-4 4.5z"
    ),
    "chevron_right": "M10 6 8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z",
    "edit": (
        "M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04a1 1 0 0 0 0-1.41"
        "l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z"
    ),
}

GRID = 24.0
_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|-?\d*\.?\d+(?:[eE][-+]?\d+)?")

_cache: dict[tuple, QPixmap] = {}


def _numbers(tokens: list[str], count: int) -> list[float]:
    values = [float(t) for t in tokens[:count]]
    if len(values) != count:
        raise ValueError(f"路径数据缺少参数：{tokens}")
    return values


def _arc(path: QPainterPath, start: QPointF, end: QPointF, rx: float, ry: float,
         rotation: float, large: bool, sweep: bool) -> None:
    """SVG 椭圆弧（A/a）：按 F.6.5 换算后拆成不超过 90° 的三次贝塞尔。"""
    rx, ry = abs(rx), abs(ry)
    if start == end:
        return
    if rx == 0.0 or ry == 0.0:
        path.lineTo(end)
        return

    phi = math.radians(rotation % 360.0)
    cos_phi, sin_phi = math.cos(phi), math.sin(phi)
    dx2, dy2 = (start.x() - end.x()) / 2.0, (start.y() - end.y()) / 2.0
    x1 = cos_phi * dx2 + sin_phi * dy2
    y1 = -sin_phi * dx2 + cos_phi * dy2

    lam = (x1 * x1) / (rx * rx) + (y1 * y1) / (ry * ry)
    if lam > 1.0:
        scale = math.sqrt(lam)
        rx *= scale
        ry *= scale

    numerator = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
    denominator = rx * rx * y1 * y1 + ry * ry * x1 * x1
    factor = math.sqrt(max(0.0, numerator / denominator)) if denominator else 0.0
    if bool(large) == bool(sweep):
        factor = -factor
    cx1 = factor * rx * y1 / ry
    cy1 = -factor * ry * x1 / rx
    cx = cos_phi * cx1 - sin_phi * cy1 + (start.x() + end.x()) / 2.0
    cy = sin_phi * cx1 + cos_phi * cy1 + (start.y() + end.y()) / 2.0

    def angle(ux: float, uy: float, vx: float, vy: float) -> float:
        norm = math.hypot(ux, uy) * math.hypot(vx, vy)
        if not norm:
            return 0.0
        cos_value = max(-1.0, min(1.0, (ux * vx + uy * vy) / norm))
        value = math.acos(cos_value)
        return -value if ux * vy - uy * vx < 0 else value

    theta = angle(1.0, 0.0, (x1 - cx1) / rx, (y1 - cy1) / ry)
    delta = angle((x1 - cx1) / rx, (y1 - cy1) / ry, (-x1 - cx1) / rx, (-y1 - cy1) / ry)
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    elif sweep and delta < 0:
        delta += 2 * math.pi

    def point(t: float) -> QPointF:
        return QPointF(
            cx + rx * math.cos(t) * cos_phi - ry * math.sin(t) * sin_phi,
            cy + rx * math.cos(t) * sin_phi + ry * math.sin(t) * cos_phi,
        )

    def derivative(t: float) -> QPointF:
        return QPointF(
            -rx * math.sin(t) * cos_phi - ry * math.cos(t) * sin_phi,
            -rx * math.sin(t) * sin_phi + ry * math.cos(t) * cos_phi,
        )

    segments = max(1, int(math.ceil(abs(delta) / (math.pi / 2))))
    step = delta / segments
    handle = 4.0 / 3.0 * math.tan(step / 4.0)
    current = theta
    for _ in range(segments):
        nxt = current + step
        p_start, p_end = point(current), point(nxt)
        d_start, d_end = derivative(current), derivative(nxt)
        path.cubicTo(
            QPointF(p_start.x() + handle * d_start.x(), p_start.y() + handle * d_start.y()),
            QPointF(p_end.x() - handle * d_end.x(), p_end.y() - handle * d_end.y()),
            p_end,
        )
        current = nxt


def build_path(data: str) -> QPainterPath:
    """把 SVG path 字符串解析成 QPainterPath（M/L/H/V/C/S/Q/T/A/Z 及相对写法）。"""
    tokens = _TOKEN.findall(data)
    path = QPainterPath()
    cursor = QPointF(0.0, 0.0)
    start = QPointF(0.0, 0.0)
    last_cubic = None
    last_quad = None
    command = ""
    index = 0

    def rel(point: QPointF) -> QPointF:
        return QPointF(cursor.x() + point.x(), cursor.y() + point.y())

    while index < len(tokens):
        token = tokens[index]
        if token.isalpha():
            command = token
            index += 1
            if command in "Zz":
                path.closeSubpath()
                cursor = QPointF(start)
                last_cubic = last_quad = None
                continue
        if not command:
            raise ValueError(f"路径数据格式错误：{data}")

        upper = command.upper()
        relative = command.islower()
        if upper == "M":
            point = _numbers(tokens[index:], 2)
            index += 2
            target = QPointF(*point)
            if relative:
                target = rel(target)
            path.moveTo(target)
            cursor = start = QPointF(target)
            command = "l" if relative else "L"  # 后续隐式 lineto
            last_cubic = last_quad = None
        elif upper == "L":
            point = QPointF(*_numbers(tokens[index:], 2))
            index += 2
            target = rel(point) if relative else point
            path.lineTo(target)
            cursor = target
            last_cubic = last_quad = None
        elif upper == "H":
            x = _numbers(tokens[index:], 1)[0]
            index += 1
            target = QPointF(cursor.x() + x if relative else x, cursor.y())
            path.lineTo(target)
            cursor = target
            last_cubic = last_quad = None
        elif upper == "V":
            y = _numbers(tokens[index:], 1)[0]
            index += 1
            target = QPointF(cursor.x(), cursor.y() + y if relative else y)
            path.lineTo(target)
            cursor = target
            last_cubic = last_quad = None
        elif upper == "C":
            raw = _numbers(tokens[index:], 6)
            index += 6
            c1, c2, end = QPointF(*raw[0:2]), QPointF(*raw[2:4]), QPointF(*raw[4:6])
            if relative:
                c1, c2, end = rel(c1), rel(c2), rel(end)
            path.cubicTo(c1, c2, end)
            cursor = end
            last_cubic, last_quad = c2, None
        elif upper == "S":
            raw = _numbers(tokens[index:], 4)
            index += 4
            c2, end = QPointF(*raw[0:2]), QPointF(*raw[2:4])
            if relative:
                c2, end = rel(c2), rel(end)
            c1 = QPointF(2 * cursor.x() - last_cubic.x(), 2 * cursor.y() - last_cubic.y()) if last_cubic else cursor
            path.cubicTo(c1, c2, end)
            cursor = end
            last_cubic, last_quad = c2, None
        elif upper == "Q":
            raw = _numbers(tokens[index:], 4)
            index += 4
            c, end = QPointF(*raw[0:2]), QPointF(*raw[2:4])
            if relative:
                c, end = rel(c), rel(end)
            path.quadTo(c, end)
            cursor = end
            last_quad, last_cubic = c, None
        elif upper == "T":
            end = QPointF(*_numbers(tokens[index:], 2))
            index += 2
            if relative:
                end = rel(end)
            c = QPointF(2 * cursor.x() - last_quad.x(), 2 * cursor.y() - last_quad.y()) if last_quad else cursor
            path.quadTo(c, end)
            cursor = end
            last_quad, last_cubic = c, None
        elif upper == "A":
            raw = _numbers(tokens[index:], 7)
            index += 7
            end = QPointF(raw[5], raw[6])
            if relative:
                end = rel(end)
            _arc(path, cursor, end, raw[0], raw[1], raw[2], raw[3] != 0, raw[4] != 0)
            cursor = end
            last_cubic = last_quad = None
        else:  # 兜底跳过未知命令，避免死循环
            raise ValueError(f"不支持的路径命令：{command}")

    return path


_PARSED: dict[str, QPainterPath] = {}


def path_of(name: str) -> QPainterPath:
    """取图标路径（解析结果也缓存，24 网格坐标）。"""
    cached = _PARSED.get(name)
    if cached is None:
        data = PATHS.get(name)
        if data is None:
            raise KeyError(f"没有这个图标：{name}")
        cached = build_path(data)
        _PARSED[name] = cached
    return cached


def default_dpr() -> float:
    app = QGuiApplication.instance()
    if app is None:
        return 1.0
    screen = app.primaryScreen()
    return float(screen.devicePixelRatio()) if screen is not None else 1.0


def pixmap(name: str, size: int, color: str, dpr: float | None = None) -> QPixmap:
    """画一个 ``size`` 逻辑像素的图标，按 DPI 渲染成高清位图。"""
    ratio = default_dpr() if dpr is None else float(dpr)
    key = (name, int(size), color.lower(), round(ratio, 3))
    cached = _cache.get(key)
    if cached is not None:
        return cached

    physical = max(1, int(round(size * ratio)))
    pix = QPixmap(physical, physical)
    pix.setDevicePixelRatio(ratio)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    painter.scale(physical / GRID, physical / GRID)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    painter.drawPath(path_of(name))
    painter.end()
    _cache[key] = pix
    return pix


def icon(name: str, size: int, color: str, dpr: float | None = None) -> QIcon:
    """取一个可点击图标（QIcon 会在不同 DPI 下自动取最合适的位图）。"""
    result = QIcon()
    for scale in (1.0, 1.5, 2.0, 3.0):
        result.addPixmap(pixmap(name, size, color, dpr=scale))
    return result


def names() -> tuple[str, ...]:
    return tuple(PATHS)


def clear_cache() -> None:
    """主题切换后调用：清掉按颜色缓存的位图。"""
    _cache.clear()


def paint(painter: QPainter, name: str, rect: QRectF, color: str) -> None:
    """把一个图标画进 ``rect``（保持等比、居中）。"""
    side = min(rect.width(), rect.height())
    if side <= 0:
        return
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.translate(rect.center().x() - side / 2, rect.center().y() - side / 2)
    painter.scale(side / GRID, side / GRID)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    painter.drawPath(path_of(name))
    painter.restore()
