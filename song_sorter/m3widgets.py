"""Material 3 组件层：QSS 优先，QSS 表达不了的（图标、勾选、开关、遮罩、表格行）自绘。

本模块只认 token 名（``qtheme``），不出现字面色值；所有颜色在 ``apply_theme``
时按当前 palette 预先算成复合色写进 QSS，控件运行时不叠加半透明层。

组件清单固定为 material-theme 规格里的那些；超出的一律用组合，不新增种类。
"""

from __future__ import annotations

import math
import weakref
from string import Template

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QEventLoop,
    QObject,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from . import qicons, qtheme

COLUMNS = ("移动", "文件名", "歌手", "专辑", "目标文件夹", "说明")
COL_SELECT, COL_NAME, COL_ARTIST, COL_ALBUM, COL_TARGET, COL_NOTE = range(6)
ROW_HEIGHT = qtheme.METRICS["row"]
HEADER_HEIGHT = 40


# ---------------------------------------------------------------- 当前主题
#
# 每个自绘控件在构造时把当前主题的调色板抄进 ``self._palette``，并把自己登记进
# 这张弱引用表。主题切换靠遍历这张表，不再从主窗口往下 ``findChildren``——
# 那种做法会漏掉"应用主题时还没挂进布局"的控件（设计 D2）。
_LIVE_WIDGETS: "weakref.WeakSet[QWidget]" = weakref.WeakSet()


def track(widget: QWidget) -> None:
    """把自己画、但不属于组件层的宿主登记进来。

    整理记录对话框这类独立顶层窗口不在主窗口的子树上，主题切换时需要一个
    不依赖树形的通道（设计 D3）。
    """
    _LIVE_WIDGETS.add(widget)


def _adopt(widget: QWidget) -> dict[str, str]:
    """构造时取当前主题并登记；返回值由调用方存进 ``_palette``。"""
    track(widget)
    return qtheme.current_palette()


def live_widgets() -> list[QWidget]:
    """当前存活、跟随主题重刷的自绘控件。"""
    return list(_LIVE_WIDGETS)


def apply_palette_everywhere(palette: dict[str, str]) -> int:
    """把调色板刷到每个存活控件上，返回刷新的个数。

    已销毁的 C++ 对象（关掉的对话框留下的包装对象）调方法会抛 ``RuntimeError``，
    捕获后从表里剔掉，避免一次主题切换被一具尸体打断（设计 D2 的风险项）。
    """
    updated = 0
    for widget in list(_LIVE_WIDGETS):
        setter = getattr(widget, "set_palette", None)
        if setter is None:
            _LIVE_WIDGETS.discard(widget)
            continue
        try:
            setter(palette)
        except RuntimeError:
            _LIVE_WIDGETS.discard(widget)
            continue
        updated += 1
    return updated


# ---------------------------------------------------------------- 字体与颜色


def ui_font(step: str = "body_medium", weight: int | None = None) -> QFont:
    """按字阶造 QFont：字号、字重、字距都来自 token 表。"""
    size, _line, default_weight, tracking = qtheme.type_metrics(step)
    font = QFont(qtheme.FONT_FAMILY)
    font.setPixelSize(size)
    font.setWeight(QFont.Weight(weight if weight is not None else default_weight))
    font.setLetterSpacing(QFont.AbsoluteSpacing, tracking)
    font.setStyleStrategy(QFont.PreferAntialias)
    return font


def _state(base: str, overlay: str, alpha: float) -> str:
    return qtheme.state(base, overlay, alpha)


def _derived(palette: dict[str, str]) -> dict[str, str]:
    """QSS 模板还需要的复合色。

    按钮族自绘后不再预烘焙状态层色（设计 D2），这里只剩菜单与标签用的
    少量静态派生色；按钮、开关、勾选框的状态层在绘制时按 alpha 叠加。
    """
    values = dict(palette)
    values.update(
        {
            "font_stack": qtheme.FONT_STACK,
            "hover_on_surface": _state(palette["surface"], palette["on_surface"], qtheme.STATE["hover"]),
            "disabled_content": _state(
                palette["on_surface"], palette["surface"], qtheme.STATE["disabled_content"]
            ),
        }
    )
    return values


QSS_TEMPLATE = Template(
    """
    QWidget {
        background: transparent;
        color: $on_surface;
        font-family: $font_stack;
        font-size: $body_size;
    }
    QMainWindow, QDialog {
        background: $surface_container;
    }
    QToolTip {
        background: $inverse_surface;
        color: $inverse_on_surface;
        border: none;
        border-radius: $radius_tooltip;
        padding: 6px 10px;
        font-size: $label_size;
    }

    /* ---------- 卡片 / 面板 ---------- */
    QFrame#m3Card {
        background: $surface_container_low;
        border: none;
        border-radius: $radius_card;
    }
    QFrame#m3CardRaised {
        background: $surface_container;
        border: none;
        border-radius: $radius_card;
    }
    /* 设置面板：仅比 chrome 高一档的色调；纸面由 M3Paper 自绘（要带 1dp 描边）。 */
    QFrame#m3Panel {
        background: $surface_container_low;
        border: none;
        border-radius: $radius_card;
    }
    QFrame#m3Divider {
        background: $outline_variant;
    }

    /* ---------- 按钮 ---------- */
    /* 按钮族（含分段、FAB、图标按钮）全部由 paintEvent 自绘（设计 D1），
       QSS 里不再有 QPushButton 的外观规则；只保留不会出现交互叠层的下拉按钮外壳。 */
    QPushButton#m3Select {
        background: transparent;
        border: none;
        border-radius: $radius_field;
        padding: 0;
    }

    /* ---------- 芯片 ---------- */
    QLabel#m3Chip {
        background: transparent;
        color: $on_surface_variant;
        padding: 0 12px;
        font-size: $label_size;
    }
    QLabel#m3ChipAccent {
        background: transparent;
        color: $on_secondary_container;
        padding: 0 12px;
        font-size: $label_size;
    }

    /* ---------- 文本框与下拉 ---------- */
    QLineEdit {
        background: transparent;
        border: none;
        color: $on_surface;
        selection-background-color: $primary;
        selection-color: $on_primary;
        font-size: $body_size;
    }
    QLineEdit#delegateEditor {
        background: $surface_container_lowest;
        border: 2px solid $primary;
        border-radius: $radius_field;
        padding: 0 8px;
    }
    /* ---------- 菜单 ---------- */
    QMenu {
        background: $surface_container;
        border: 1px solid $outline_variant;
        border-radius: $radius_menu;
        padding: 8px;
    }
    QMenu::item {
        background: transparent;
        color: $on_surface;
        padding: 10px 16px;
        border-radius: $radius_menu_item;
        font-size: $body_size;
    }
    QMenu::item:selected { background: $hover_on_surface; }
    QMenu::item:disabled { color: $disabled_content; }
    QMenu::separator { height: 1px; background: $outline_variant; margin: 6px 8px; }

    /* ---------- 数据表 ---------- */
    /* 表格的焦点指示由 TrackTable 自绘（设计 D5）：QSS 边框会挤掉视口宽度，
       所以这里不占位，border 归零。 */
    QTableView {
        background: transparent;
        border: none;
        border-radius: 12px;
        gridline-color: transparent;
        color: $on_surface;
        selection-background-color: transparent;
        selection-color: $on_surface;
    }
    QTableView::item { border: none; padding: 0; }
    QHeaderView { background: transparent; }
    QHeaderView::section {
        background: transparent;
        color: $on_surface_variant;
        border: none;
        border-bottom: 1px solid $outline_variant;
        padding: 0 16px;
        min-height: 40px;
        font-size: $label_size;
        font-weight: 500;
    }
    QTableCornerButton::section { background: transparent; border: none; }

    /* ---------- 滚动条 ---------- */
    /* 滚动条：轨道不画，滑块常态 4dp、悬停 8dp（M3 窄条） */
    QScrollBar:vertical {
        background: transparent;
        width: 12px;
        margin: 0;
    }
    QScrollBar::handle:vertical {
        background: $outline_variant;
        border-radius: 2px;
        min-height: 40px;
        margin: 4px;
    }
    QScrollBar::handle:vertical:hover {
        background: $outline;
        border-radius: 4px;
        margin: 2px;
    }
    QScrollBar:horizontal {
        background: transparent;
        height: 12px;
    }
    QScrollBar::handle:horizontal {
        background: $outline_variant;
        border-radius: 2px;
        min-width: 40px;
        margin: 4px;
    }
    QScrollBar::handle:horizontal:hover {
        background: $outline;
        border-radius: 4px;
        margin: 2px;
    }
    QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
    QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

    /* ---------- 文字层级 ---------- */
    QLabel#headlineSmall { font-size: $headline_size; font-weight: $headline_weight; color: $on_surface; }
    QLabel#titleLarge { font-size: $title_size; font-weight: $title_weight; color: $on_surface; }
    QLabel#titleMedium { font-size: $title_medium_size; font-weight: $title_medium_weight; color: $on_surface; }
    QLabel#bodyMedium { font-size: $body_size; color: $on_surface; }
    QLabel#bodySmall { font-size: $body_small_size; color: $on_surface_variant; }
    QLabel#labelLarge { font-size: $label_size; font-weight: $label_weight; color: $on_surface; }
    QLabel#mutedText { color: $on_surface_variant; }
    QLabel#errorText { color: $error; }

    /* ---------- 外壳 ---------- */
    /* 应用栏与窗口底色同属 chrome，都是 surface_container；层级靠面板与纸面往
       “远离 chrome” 的方向走一档，不再让应用栏随滚动变色。 */
    QFrame#m3AppBar { background: $surface_container; border: none; }
    QFrame#m3BottomBar { background: $surface_container; border: none; }
    QLabel#m3Stats { color: $on_surface_variant; font-size: $body_small_size; }
    QLabel#m3HelpText { color: $on_surface_variant; font-size: $body_small_size; }

    /* ---------- 整理记录（无边框双栏） ---------- */
    QFrame#recordsCard {
        background: $surface_container_low;
        border: none;
        border-radius: $radius_dialog;
    }
    QListWidget#recordsList {
        background: transparent;
        border: none;
        outline: none;
    }
    QListWidget#recordsList::item { border: none; }

    /* ---------- 对话框 ---------- */
    QFrame#m3DialogCard {
        background: $surface_container_high;
        border: none;
        border-radius: $radius_dialog;
    }

    /* ---------- 提示条 ---------- */
    QFrame#m3Snackbar {
        background: $inverse_surface;
        border: none;
        border-radius: $radius_snackbar;
    }
    QFrame#m3Snackbar QLabel {
        color: $inverse_on_surface;
        font-size: $body_size;
    }
    """
)

# 模板里用到的名字：字号/字重来自 TYPE_SCALE，圆角来自 COMPONENT_SHAPE。
def _radius_px(component: str) -> str:
    value = qtheme.SHAPES[qtheme.COMPONENT_SHAPE[component]]
    return "9999px" if value < 0 else f"{value}px"


def _weight(step: str) -> str:
    return str(qtheme.TYPE_SCALE[step][2])


def _qss_numbers() -> dict[str, str]:
    return {
    "body_size": f"{qtheme.TYPE_SCALE['body_medium'][0]}px",
    "body_small_size": f"{qtheme.TYPE_SCALE['body_small'][0]}px",
    "headline_size": f"{qtheme.TYPE_SCALE['headline_small'][0]}px",
    "title_size": f"{qtheme.TYPE_SCALE['title_large'][0]}px",
    "title_medium_size": f"{qtheme.TYPE_SCALE['title_medium'][0]}px",
    "label_size": f"{qtheme.TYPE_SCALE['label_medium'][0]}px",
    "headline_weight": _weight("headline_small"),
    "title_weight": _weight("title_large"),
    "title_medium_weight": _weight("title_medium"),
    "label_weight": _weight("label_large"),
    "radius_tooltip": _radius_px("text_field"),
    "radius_field": _radius_px("text_field"),
    "radius_card": _radius_px("card"),
    "radius_menu": _radius_px("menu"),
    "radius_menu_item": f"{qtheme.SHAPES['small']}px",
    "radius_dialog": _radius_px("dialog"),
    "radius_snackbar": _radius_px("snackbar"),
    }


def stylesheet(palette: dict[str, str]) -> str:
    """按当前 palette 生成整份 QSS（状态层用预计算复合色）。"""
    values = _derived(palette)
    values.update(_qss_numbers())
    return QSS_TEMPLATE.substitute(values)


# ---------------------------------------------------------------- 卡片


class M3Card(QFrame):
    """M3 内容卡片：12dp 圆角、容器色调、无阴影；单档内边（设计 D3）。"""

    def __init__(self, parent: QWidget | None = None, *, raised: bool = False):
        super().__init__(parent)
        self.setObjectName("m3CardRaised" if raised else "m3Card")
        self.body = QVBoxLayout(self)
        self.set_density()

    def set_density(self) -> None:
        """宽窄窗共用一组内边距：16dp 内边、12dp 间距。"""
        pad = qtheme.DENSITY["pad"]
        self.body.setContentsMargins(pad, pad, pad, pad)
        self.body.setSpacing(qtheme.DENSITY["gap"])


class M3Panel(QFrame):
    """设置面板：surface_container_low 底色 + 12dp 圆角，承载路径与全部选项。

    面板与旁面的层级只靠色调：chrome（surface_container）→ 面板
    （surface_container_low）→ 纸面（surface_container_lowest），不用描边。
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("m3Panel")
        pad = qtheme.DENSITY["pad"]
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(pad, pad, pad, pad)
        self.body.setSpacing(0)


class M3Paper(QFrame):
    """结果纸面：surface_container_lowest 底色 + 1dp outline_variant 描边。

    它不是“浮起的卡片”，而是垫在下面的纸：唯一允许用描边的容器。

    顶部预留 `EDGE` 的透明带，让「结果 · N 首」胶囊骑在上沿上；Qt 把
    paintEvent 裁在控件矩形内，所以胶囊不能画到控件外面去，只能让纸面
    自己往下错开半个胶囊。内容从 ``EDGE * 2`` 开始，胶囊落在空出来的
    那 20dp 里，不会压到表头第一行。
    """

    EDGE = 10  # 20dp 胶囊的一半
    BAND = 80  # 主操作让位带：56dp FAB + 16dp 边距 + 8dp 余量
    LABEL_PAD = 16  # 胶囊距纸面左边
    resized = Signal()

    def __init__(self, parent: QWidget | None = None, label: str = ""):
        super().__init__(parent)
        self._palette = _adopt(self)
        self._label = label
        self._stroke_role = "outline_variant"
        self._fill_role = "surface_container_lowest"
        self._label_fill_role = "surface_container"
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(1, self.EDGE * 2, 1, 0)
        self.body.setSpacing(0)

    # ---------- 接口 ----------

    def set_label(self, text: str) -> None:
        if text == self._label:
            return
        self._label = text
        self.update()

    def label(self) -> str:
        return self._label

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def panel_rect(self) -> QRectF:
        """纸面本身的矩形（不含上方那半条胶囊带）。"""
        return QRectF(self.rect()).adjusted(0, self.EDGE, 0, 0)

    def label_chip_rect(self) -> QRectF:
        """骑在上沿的胶囊矩形：高度 20dp，竖直居中于纸面上沿。"""
        panel = self.panel_rect()
        metrics = QFontMetricsF(ui_font("label_medium"))
        text_width = metrics.horizontalAdvance(self._label) if self._label else 0.0
        height = float(self.EDGE * 2)
        width = min(max(24.0, text_width + 24.0), max(24.0, panel.width() - 2 * self.LABEL_PAD))
        return QRectF(panel.left() + self.LABEL_PAD, panel.top() - height / 2, width, height)

    def decor_rects(self) -> dict[str, QRectF]:
        if not self._label:
            return {}
        return {"paper_label": self.label_chip_rect()}

    # ---------- 绘制 ----------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        panel = self.panel_rect().adjusted(0.5, 0.5, -0.5, -0.5)
        radius = qtheme.radius(qtheme.COMPONENT_SHAPE["card"], int(panel.height()))
        path = QPainterPath()
        path.addRoundedRect(panel, radius, radius)
        painter.fillPath(path, QColor(self._palette[self._fill_role]))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(self._palette[self._stroke_role]), 1.0))
        painter.drawPath(path)

        if self._label:
            chip = self.label_chip_rect()
            # 胶囊底色与 chrome 同色：看上去是标题压在纸的描边上，而不是多一块
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(self._palette[self._label_fill_role]))
            painter.drawRoundedRect(chip, chip.height() / 2, chip.height() / 2)
            painter.setFont(ui_font("label_medium"))
            painter.setPen(QColor(self._palette["on_surface_variant"]))
            painter.drawText(chip, Qt.AlignCenter, self._label)
        painter.end()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.resized.emit()


# ---------------------------------------------------------------- 涟漪


class RippleController(QObject):
    """全窗口唯一的涟漪调度器（设计 D3）。

    一个 ``QVariantAnimation`` 从 0 走到 1，每帧只 ``update()`` 目标控件，
    半径插值到"落点至最远角"，alpha 从 ``STATE["ripple"]`` 线性降到 0。
    新涟漪直接替换旧的，不排队。
    """

    def __init__(self) -> None:
        super().__init__()
        self._widget = None
        self._animation: QVariantAnimation | None = None

    # ---------- 接口 ----------

    def start(self, widget, origin: QPointF) -> None:
        self.cancel()
        self._widget = widget
        widget._ripple_origin = QPointF(origin)
        if not motion_enabled():
            widget._ripple_progress = 1.0
            widget.update()
            self._widget = None
            widget._ripple_origin = None
            widget._ripple_progress = 0.0
            widget.update()
            return
        widget._ripple_progress = 0.0
        widget.update()

        animation = QVariantAnimation(self)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setDuration(qtheme.DURATION["extra_long"])
        animation.setEasingCurve(QEasingCurve.OutCubic)
        animation.valueChanged.connect(self._on_step)
        animation.finished.connect(self._on_finished)
        self._animation = animation
        animation.start()

    def cancel(self) -> None:
        if self._animation is not None:
            self._animation.stop()
            self._animation = None
        if self._widget is not None:
            self._widget._ripple_origin = None
            self._widget._ripple_progress = 0.0
            self._widget.update()
            self._widget = None

    def set_progress(self, value: float) -> None:
        """离屏测试用：直接置进度，不依赖定时器。"""
        if self._widget is None:
            return
        self._widget._ripple_progress = max(0.0, min(1.0, float(value)))
        self._widget.update()

    def widget(self):
        return self._widget

    def is_running(self) -> bool:
        return self._widget is not None and 0.0 < self._widget._ripple_progress < 1.0

    # ---------- 内部 ----------

    def _on_step(self, value) -> None:
        if self._widget is not None:
            self._widget._ripple_progress = float(value)
            self._widget.update()

    def _on_finished(self) -> None:
        widget, self._widget = self._widget, None
        self._animation = None
        if widget is not None:
            widget._ripple_origin = None
            widget._ripple_progress = 0.0
            widget.update()


_RIPPLE: RippleController | None = None


def ripple_controller() -> RippleController:
    """全局唯一实例；第一次用时创建（需要已有 QApplication）。"""
    global _RIPPLE
    if _RIPPLE is None:
        _RIPPLE = RippleController()
    return _RIPPLE


def set_ripple(widget, origin: QPointF) -> None:
    ripple_controller().start(widget, origin)


def ripple() -> RippleController:
    """短名字，给测试与调用点用。"""
    return ripple_controller()


# ---------------------------------------------------------------- 按钮

# 各变体的静态外观：容器底色 / 内容色 / 状态层颜色 / 描边 / 左右内边距。
# 键就是 variant 名，QSS 不再参与按钮外观（设计 D1）。
_BUTTON_SPECS = {
    "filled": {
        "container": "primary",
        "content": "on_primary",
        "overlay": "on_primary",
        "border": None,
        "padding": 20,
    },
    "tonal": {
        "container": "secondary_container",
        "content": "on_secondary_container",
        "overlay": "on_secondary_container",
        "border": None,
        "padding": 20,
    },
    "outlined": {
        "container": None,
        "content": "primary",
        "overlay": "primary",
        "border": "outline",
        "padding": 20,
    },
    "text": {
        "container": None,
        "content": "primary",
        "overlay": "primary",
        "border": None,
        "padding": 12,
    },
    "icon": {
        "container": None,
        "content": "on_surface_variant",
        "overlay": "on_surface",
        "border": None,
        "padding": 0,
    },
    "segment": {
        "container": None,
        "content": "on_surface",
        "overlay": "on_surface",
        "border": "outline",
        "padding": 18,
    },
    "fab": {
        "container": "primary",
        "content": "on_primary",
        "overlay": "on_primary",
        "border": None,
        "padding": 20,
    },
}

#: FAB 是界面里唯一带 elevation 的按钮（设计 D7 / 阴影政策）
FAB_ELEVATION = 3
#: 应用内弹出菜单的 elevation
MENU_ELEVATION = 2

BUTTON_ICON_SIZE = 18
FAB_ICON_SIZE = 20
ICON_GAP = 8
#: 焦点环占控件外侧 5dp（3dp 环 + 2dp 偏移）。Qt 把 paintEvent 裁在控件矩形内，
#: 所以要真把环画在外面，就必须在几何里先把这条带留出来（设计 D5）。
FOCUS_INSET = qtheme.METRICS["focus_ring"] + qtheme.METRICS["focus_offset"]

#: 这些焦点来源不显示焦点环：鼠标点按、窗口重新激活、弹层打开。
_NON_KEYBOARD_FOCUS = (Qt.MouseFocusReason, Qt.ActiveWindowFocusReason, Qt.PopupFocusReason)


def focus_is_visible(reason) -> bool:
    """焦点环只在键盘来源出现（设计 D2）。"""
    return reason not in _NON_KEYBOARD_FOCUS


def motion_enabled() -> bool:
    """系统是否允许界面动画；关闭时所有过渡直接到终态。"""
    app = QApplication.instance()
    if not app:
        return False
    if app.platformName() == "offscreen":
        return True
    return app.isEffectEnabled(Qt.UI_AnimateCombo)


# ---------------------------------------------------------------- 阴影

#: 阴影位图缓存：键 = (宽, 高, 圆角, 层级, 主题名, devicePixelRatio)。
#: FAB 会因为涟漪与主题淡入反复重绘，每帧跑一次高斯模糊会明显掉帧（设计 D7）。
_SHADOWS: dict[tuple, QPixmap] = {}
SHADOW_BLUR = {2: 12, 3: 18}
SHADOW_OFFSET = {2: 3, 3: 5}
#: 阴影浓度：浅色主题靠黑色半透明，深色主题要更重才看得出层次。
# 深色底上阴影靠"比底更黑"表达，浓度要压住：实测 0.38 会在 FAB 下方留一块 20px 黑带
SHADOW_ALPHA = {"light": {2: 0.13, 3: 0.17}, "dark": {2: 0.16, 3: 0.20}}


def clear_shadow_cache() -> None:
    _SHADOWS.clear()


def shadow_margin(level: int) -> int:
    """阴影位图向外多画多少像素（模糊半径 + 垂直偏移）。"""
    return SHADOW_BLUR.get(level, 16) + SHADOW_OFFSET.get(level, 3) + 2


def shadow_alpha(level: int, theme_name: str) -> float:
    return SHADOW_ALPHA.get(theme_name, SHADOW_ALPHA["light"]).get(level, 0.2)


def shadow_pixmap(
    width: int,
    height: int,
    radius: int,
    level: int,
    palette: dict[str, str],
    theme_name: str,
    dpr: float = 1.0,
) -> QPixmap:
    """预渲染一块圆角阴影，之后每帧只做一次 blit。

    只保留形状**外面**的那部分阴影：形状底下反正会被控件自己盖住，
    这样位图里就不会带着一块实心色，换主题也不会残留旧色。
    """
    key = (int(width), int(height), int(radius), int(level), theme_name, round(float(dpr), 3))
    cached = _SHADOWS.get(key)
    if cached is not None:
        return cached

    margin = shadow_margin(level)
    ratio = float(dpr) or 1.0
    body_w = max(1, int(round(width * ratio)))
    body_h = max(1, int(round(height * ratio)))
    pad = int(round(margin * ratio))
    blur = SHADOW_BLUR.get(level, 16) * ratio
    corner = radius * ratio
    total_w = body_w + 2 * pad
    total_h = body_h + 2 * pad

    # 降采样画一遍再平滑放大，等价于一次高斯模糊，但比 QGraphicsDropShadowEffect
    # 快两个数量级（冷启动 2.7 ms → 0.2 ms），首帧预算很紧。
    shrink = max(2, int(round(blur / 2)))
    small_w = max(4, total_w // shrink)
    small_h = max(4, total_h // shrink)
    small = QImage(small_w, small_h, QImage.Format_ARGB32_Premultiplied)
    small.fill(Qt.transparent)
    pen = QPainter(small)
    pen.setRenderHint(QPainter.Antialiasing, True)
    pen.setPen(Qt.NoPen)
    pen.setBrush(QColor(palette["shadow"]))
    pen.drawRoundedRect(
        QRectF(
            pad / shrink,
            pad / shrink,
            body_w / shrink,
            body_h / shrink,
        ),
        corner / shrink,
        corner / shrink,
    )
    pen.end()

    image = small.scaled(
        total_w, total_h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation
    ).convertToFormat(QImage.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    # 挖掉形状本身：只留外圈投影，换主题不会残留旧底色
    painter.setCompositionMode(QPainter.CompositionMode_Clear)
    painter.setPen(Qt.NoPen)
    painter.setBrush(Qt.black)
    painter.drawRoundedRect(QRectF(pad, pad, body_w, body_h), corner, corner)
    # 统一乘浓度（DestinationIn：目标 alpha ×= 源 alpha）
    painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    tint = QColor(palette["shadow"])
    tint.setAlphaF(shadow_alpha(level, theme_name))
    painter.fillRect(QRectF(0, 0, total_w, total_h), tint)
    painter.end()

    canvas = QPixmap.fromImage(image)
    canvas.setDevicePixelRatio(ratio)
    _SHADOWS[key] = canvas
    return canvas


class M3Menu(QMenu):
    """应用内弹出菜单：12dp 圆角、elevation 2 的预渲染阴影（设计 D7）。

    菜单是顶层窗口，``QGraphicsDropShadowEffect`` 挂在透明窗口上会留硬边，
    所以自己画面板：先 blit 预渲染阴影，再铺底色与 1dp 描边，最后交给
    ``QMenu`` 画菜单项。
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._palette = _adopt(self)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._sync_padding()

    # ---------- 接口 ----------

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def theme_name(self) -> str:
        for name, candidate in qtheme.PALETTES.items():
            if candidate is self._palette:
                return name
        return qtheme.THEME_LIGHT

    def panel_rect(self) -> QRectF:
        margin = float(shadow_margin(MENU_ELEVATION))
        return QRectF(self.rect()).adjusted(margin, margin, -margin, -margin)

    def panel_radius(self) -> float:
        return float(qtheme.radius(qtheme.COMPONENT_SHAPE["menu"], int(self.panel_rect().height())))

    def add_note(self, text: str, width: int = 300) -> QWidgetAction:
        """在菜单里放一段说明文字：不可点、不换高亮，宽度定住便于折行。"""
        label = QLabel(text)
        label.setObjectName("m3HelpText")
        label.setWordWrap(True)
        label.setMinimumWidth(width)
        label.setContentsMargins(qtheme.GRID[2], 4, qtheme.GRID[2], qtheme.GRID[1])
        action = QWidgetAction(self)
        action.setDefaultWidget(label)
        self.addAction(action)
        return action

    # ---------- 内部 ----------

    def _sync_padding(self) -> None:
        # 内边距里含阴影留白，否则菜单项会画到阴影带上
        margin = shadow_margin(MENU_ELEVATION)
        self.setStyleSheet(
            "QMenu { background: transparent; border: none; padding: %dpx; }"
            % (8 + margin)
        )

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        panel = self.panel_rect()
        radius = self.panel_radius()
        paint_shadow(
            painter,
            panel,
            int(radius),
            MENU_ELEVATION,
            self._palette,
            self.theme_name(),
            self.devicePixelRatioF(),
        )
        path = QPainterPath()
        path.addRoundedRect(panel, radius, radius)
        painter.fillPath(path, QColor(self._palette["surface_container"]))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(self._palette["outline_variant"]), 1))
        painter.drawPath(path)
        painter.end()
        super().paintEvent(event)


def paint_shadow(
    painter: QPainter,
    rect: QRectF,
    radius: int,
    level: int,
    palette: dict[str, str],
    theme_name: str,
    dpr: float = 1.0,
) -> None:
    """在 rect 外圈铺一层预渲染阴影（不改变 rect 的内容）。"""
    if level <= 0:
        return
    margin = shadow_margin(level)
    pixmap = shadow_pixmap(
        int(round(rect.width())),
        int(round(rect.height())),
        radius,
        level,
        palette,
        theme_name,
        dpr,
    )
    painter.drawPixmap(QPointF(rect.left() - margin, rect.top() - margin), pixmap)


class _M3Interactive:
    """自绘控件共用的绘制流程（设计 D1 的七步顺序）。

    形状 → 裁切 → 底色 → 逐层状态层 → 涟漪 → 解除裁切后描边 → 内容 → 焦点环。
    状态层用 alpha 叠色（设计 D2），所以与底色无关、可多层同时成立。
    """

    def _init_interaction(self) -> None:
        self._palette = _adopt(self)
        self._hover = False
        self._pressed = False
        self._focused = False
        self._focus_visible = True
        self._ripple_origin: QPointF | None = None
        self._ripple_progress = 0.0

    # ---------- 外观参数（子类按需覆写） ----------

    def spec(self) -> dict:
        return _BUTTON_SPECS["text"]

    def focus_inset(self) -> float:
        """形状到控件边缘的距离，即焦点环可用的那条带。"""
        return float(FOCUS_INSET)

    def shadow_level(self) -> int:
        """需要预渲染阴影时返回 elevation 层级，0 表示不画（设计 D7）。"""
        return 0

    def shadow_inset(self) -> float:
        level = self.shadow_level()
        return float(shadow_margin(level)) if level else 0.0

    def chrome_inset(self) -> float:
        """形状之外预留的总宽度：焦点环 + 阴影。"""
        return self.focus_inset() + self.shadow_inset()

    def shape_rect(self) -> QRectF:
        inset = self.chrome_inset()
        return QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)

    def body_rect(self) -> QRectF:
        """可见按钮矩形（= 形状矩形）。控件本身比它每边大 `focus_inset()`。"""
        return self.shape_rect()

    def shape_radius(self, rect: QRectF) -> float:
        return qtheme.radius(qtheme.COMPONENT_SHAPE["button"], int(rect.height()))

    def shape_path(self, rect: QRectF | None = None) -> QPainterPath:
        box = self.shape_rect() if rect is None else rect
        radius = self.shape_radius(box)
        path = QPainterPath()
        path.addRoundedRect(box, radius, radius)
        return path

    def ripple_role(self) -> str:
        """涟漪颜色与状态层同源：填充按钮上是内容色，文字按钮上是主色。"""
        return self.spec()["overlay"]

    def state_layers(self) -> list[tuple[str, float]]:
        """按激活顺序返回 (颜色角色, 比例)；多个状态可同时成立。"""
        overlay = self.spec()["overlay"]
        layers: list[tuple[str, float]] = []
        if self._hover:
            layers.append((overlay, qtheme.STATE["hover"]))
        if self._focused and self._focus_visible:
            layers.append((overlay, qtheme.STATE["focus"]))
        if self._pressed:
            layers.append((overlay, qtheme.STATE["pressed"]))
        return layers

    # ---------- 颜色 ----------

    def content_color(self) -> str:
        role = self.spec()["content"]
        if self.isEnabled():
            return self._palette[role]
        return _state(self._palette[role], self._palette["surface"], qtheme.STATE["disabled_content"])

    def container_color(self) -> str | None:
        role = self.spec()["container"]
        if role is None:
            return None
        if self.isEnabled():
            return self._palette[role]
        return _state(self._palette["surface"], self._palette["on_surface"], qtheme.STATE["disabled_container"])

    def border_color(self) -> str | None:
        role = self.spec()["border"]
        if role is None:
            return None
        if self.isEnabled():
            return self._palette[role]
        return self._palette["outline_variant"]

    def focus_ring_color(self) -> str:
        """主色填充上画主色环看不见，改用其内容色（与 M3 的对比做法一致）。"""
        container = self.spec()["container"]
        return self._palette["on_primary"] if container == "primary" else self._palette["primary"]

    # ---------- 绘制 ----------

    def paint_surface(self, painter: QPainter) -> QRectF:
        """画容器、状态层、涟漪与描边；返回形状矩形供内容排版。"""
        rect = self.shape_rect()
        path = self.shape_path(rect)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        # 2 裁切到形状，3 填容器底色
        painter.setClipPath(path)
        container = self.container_color()
        if container is not None:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(container))
            painter.drawPath(path)

        # 4 状态层逐层叠加（SourceOver）
        for role, alpha in self.state_layers():
            overlay = QColor(self._palette[role])
            overlay.setAlphaF(alpha)
            painter.setPen(Qt.NoPen)
            painter.setBrush(overlay)
            painter.drawPath(path)

        # 5 涟漪仍在裁切内
        self.paint_ripple(painter, path, rect)
        painter.setClipping(False)

        # 6 解除裁切后描边，内缩 0.5dp 让 1dp 线落在形状内
        border = self.border_color()
        if border is not None:
            inner = rect.adjusted(0.5, 0.5, -0.5, -0.5)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(border), 1.0))
            painter.drawPath(self.shape_path(inner))
        painter.restore()
        return rect

    def paint_ripple(self, painter: QPainter, path: QPainterPath, rect: QRectF) -> None:
        """涟漪：从落点扩散到最远角，alpha 由 0.12 线性降到 0。"""
        if self._ripple_origin is None or self._ripple_progress <= 0.0:
            return
        origin = self._ripple_origin
        farthest = max(
            math.hypot(x - origin.x(), y - origin.y())
            for x in (rect.left(), rect.right())
            for y in (rect.top(), rect.bottom())
        )
        alpha = qtheme.STATE["ripple"] * (1.0 - self._ripple_progress)
        if alpha <= 0.0:
            return
        painter.save()
        painter.setClipPath(path, Qt.IntersectClip)
        painter.setPen(Qt.NoPen)
        overlay = QColor(self._palette[self.ripple_role()])
        overlay.setAlphaF(alpha)
        painter.setBrush(overlay)
        painter.drawEllipse(origin, farthest * self._ripple_progress, farthest * self._ripple_progress)
        painter.restore()

    def paint_focus_ring(self, painter: QPainter, rect: QRectF) -> None:
        """3dp 环画在形状外侧的预留带里，与形状边缘隔 2dp（设计 D5）。"""
        width = float(qtheme.METRICS["focus_ring"])
        offset = float(qtheme.METRICS["focus_offset"])
        grow = offset + width / 2
        box = rect.adjusted(-grow, -grow, grow, grow)
        radius = self.shape_radius(rect) + grow
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(self.focus_ring_color()), width))
        painter.drawRoundedRect(box, radius, radius)
        painter.restore()

    def focus_ring_rect(self) -> QRectF:
        """焦点环占的矩形：已裁到控件矩形内（paintEvent 本来就裁在这里）。"""
        width = float(qtheme.METRICS["focus_ring"])
        offset = float(qtheme.METRICS["focus_offset"])
        grow = offset + width / 2
        box = self.shape_rect().adjusted(-grow, -grow, grow, grow)
        return box.intersected(QRectF(self.rect())).normalized()

    def decor_rects(self) -> dict[str, QRectF]:
        """自申报的装饰矩形（设计 D7）：焦点环的预留带。"""
        return {"focus": self.focus_ring_rect()}

    def focus_ring_visible(self) -> bool:
        return self._focused and self._focus_visible

    # ---------- 交互 ----------

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._focused = True
        self._focus_visible = focus_is_visible(event.reason())
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._focused = False
        self.update()
        super().focusOutEvent(event)

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def theme_name(self) -> str:
        for name, candidate in qtheme.PALETTES.items():
            if candidate is self._palette:
                return name
        for name, candidate in qtheme.PALETTES.items():
            if candidate.get("surface") == self._palette.get("surface"):
                return name
        return qtheme.THEME_LIGHT


class M3Button(_M3Interactive, QPushButton):
    """五型按钮：filled / tonal / outlined / text / icon。全部 40dp 高、全圆、自绘。"""

    def __init__(
        self,
        text: str = "",
        variant: str = "filled",
        icon: str | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(text, parent)
        self._init_interaction()
        self.variant = variant
        self.icon_name = icon
        self.setProperty("variant", variant)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(qtheme.METRICS["button"] + 2 * FOCUS_INSET)
        if variant == "icon":
            side = qtheme.METRICS["icon_button"] + 2 * FOCUS_INSET
            self.setFixedSize(side, side)
        self._icon_color_role = "on_primary" if variant == "filled" else (
            "on_secondary_container" if variant == "tonal" else "primary"
        )
        self.refresh_icon()

    # ---------- 外观 ----------

    def spec(self) -> dict:
        spec = _BUTTON_SPECS.get(self.variant, _BUTTON_SPECS["filled"])
        if self.variant == "filled" and self.property("danger") == "true":
            spec = dict(spec, container="error", content="on_error", overlay="on_error")
        if self.variant == "icon":
            spec = dict(spec, content=self._icon_color_role)
        return spec

    def icon_size(self) -> int:
        return BUTTON_ICON_SIZE

    def content_size(self) -> QSize:
        spec = self.spec()
        metrics = QFontMetricsF(ui_font("label_large"))
        width = metrics.horizontalAdvance(self.text())
        if self.icon_name:
            width += self.icon_size() + ICON_GAP
        return QSize(
            int(math.ceil(width)) + spec["padding"] * 2 + 2 * FOCUS_INSET,
            qtheme.METRICS["button"] + 2 * FOCUS_INSET,
        )

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.content_size()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.content_size()

    def set_palette(self, palette: dict[str, str]) -> None:
        _M3Interactive.set_palette(self, palette)
        self.refresh_icon()

    def set_icon(self, name: str | None) -> None:
        self.icon_name = name
        self.refresh_icon()
        self.updateGeometry()
        self.update()

    def refresh_icon(self) -> None:
        if not self.icon_name:
            self.setIcon(QIcon())
            return
        self.setIcon(qicons.icon(self.icon_name, self.icon_size(), self.content_color()))

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.EnabledChange, QEvent.StyleChange):
            self.refresh_icon()

    # ---------- 绘制 ----------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        rect = self.paint_surface(painter)
        self.paint_content(painter, rect)
        if self._focused and self._focus_visible:
            self.paint_focus_ring(painter, rect)
        painter.end()

    def paint_content(self, painter: QPainter, rect: QRectF) -> None:
        font = ui_font("label_large")
        painter.setFont(font)
        painter.setPen(QColor(self.content_color()))
        metrics = QFontMetricsF(font)
        text = self.text()
        text_width = metrics.horizontalAdvance(text)
        icon = self.icon_name
        total = text_width + ((self.icon_size() + ICON_GAP) if icon else 0)
        left = rect.center().x() - total / 2
        if icon:
            side = float(self.icon_size())
            box = QRectF(left, rect.center().y() - side / 2, side, side)
            qicons.paint(painter, icon, box, self.content_color())
            left += side + ICON_GAP
        if text:
            painter.drawText(
                QRectF(left, rect.top(), text_width + 1, rect.height()),
                Qt.AlignLeft | Qt.AlignVCenter,
                text,
            )

    # ---------- 交互 ----------

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.isEnabled():
            self._pressed = True
            self.start_ripple(event.position())
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._pressed = False
            self.update()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and self.isEnabled():
            self.start_ripple(None)
        super().keyPressEvent(event)

    def start_ripple(self, origin: QPointF | None) -> None:
        """键盘激活与鼠标落点都从这里进来；禁用态直接忽略。"""
        if not self.isEnabled():
            return
        rect = self.shape_rect()
        point = QPointF(rect.center()) if origin is None else QPointF(origin)
        set_ripple(self, point)


class M3IconButton(M3Button):
    """图标按钮：40dp 触摸目标 48dp（外层布局负责留白），带可读名称与悬停提示。"""

    def __init__(self, icon: str, tooltip: str = "", parent: QWidget | None = None, icon_size: int | None = None):
        # 图标尺寸要在 super().__init__ 之前定下：构造里就会画第一帧图标
        self._icon_size = icon_size or BUTTON_ICON_SIZE
        super().__init__("", variant="icon", icon=icon, parent=parent)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self._icon_color_role = "on_surface_variant"

    def icon_size(self) -> int:
        return self._icon_size

    def set_icon_color_role(self, role: str) -> None:
        self._icon_color_role = role
        self.refresh_icon()
        self.update()

    def set_tooltip(self, text: str) -> None:
        self.setToolTip(text)
        self.setAccessibleName(text)

    def paint_content(self, painter: QPainter, rect: QRectF) -> None:
        if not self.icon_name:
            return
        side = float(self.icon_size())
        box = QRectF(rect.center().x() - side / 2, rect.center().y() - side / 2, side, side)
        qicons.paint(painter, self.icon_name, box, self.content_color())


class M3Fab(_M3Interactive, QPushButton):
    """扩展 FAB：56dp 高、16dp 圆角、图标 + 文字，是窗口里唯一的最高强调。"""

    def __init__(self, text: str, icon: str = "arrow_downward", parent: QWidget | None = None):
        super().__init__(text, parent)
        self._init_interaction()
        self.setObjectName("m3Fab")
        self.setCursor(Qt.PointingHandCursor)
        chrome = FOCUS_INSET + shadow_margin(FAB_ELEVATION)
        self.setFixedHeight(qtheme.METRICS["fab"] + 2 * chrome)
        self.setMinimumWidth(140 + 2 * chrome)
        self.icon_name = icon
        self.refresh_icon()

    def spec(self) -> dict:
        return _BUTTON_SPECS["fab"]

    def shadow_level(self) -> int:
        return FAB_ELEVATION

    def shape_radius(self, rect: QRectF) -> float:
        return float(qtheme.radius(qtheme.COMPONENT_SHAPE["fab"], int(rect.height())))

    def icon_size(self) -> int:
        return FAB_ICON_SIZE

    def content_size(self) -> QSize:
        metrics = QFontMetricsF(ui_font("label_large"))
        width = metrics.horizontalAdvance(self.text())
        if self.icon_name:
            width += FAB_ICON_SIZE + ICON_GAP
        chrome = FOCUS_INSET + shadow_margin(FAB_ELEVATION)
        return QSize(int(math.ceil(width)) + 40 + 2 * chrome, qtheme.METRICS["fab"] + 2 * chrome)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.content_size()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        chrome = FOCUS_INSET + shadow_margin(FAB_ELEVATION)
        return QSize(140 + 2 * chrome, qtheme.METRICS["fab"] + 2 * chrome)

    def set_busy(self, busy: bool) -> None:
        self.setEnabled(not busy)

    def set_palette(self, palette: dict[str, str]) -> None:
        _M3Interactive.set_palette(self, palette)
        self.refresh_icon()

    def refresh_icon(self) -> None:
        self.setIcon(qicons.icon(self.icon_name, FAB_ICON_SIZE, self.content_color()))

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().changeEvent(event)
        if event.type() in (QEvent.EnabledChange, QEvent.StyleChange):
            self.refresh_icon()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        rect = self.shape_rect()
        paint_shadow(
            painter,
            rect,
            int(self.shape_radius(rect)),
            self.shadow_level(),
            self._palette,
            self.theme_name(),
            self.devicePixelRatioF(),
        )
        self.paint_surface(painter)
        font = ui_font("label_large")
        painter.setFont(font)
        painter.setPen(QColor(self.content_color()))
        metrics = QFontMetricsF(font)
        text = self.text()
        text_width = metrics.horizontalAdvance(text)
        total = text_width + FAB_ICON_SIZE + ICON_GAP
        left = rect.center().x() - total / 2
        side = float(FAB_ICON_SIZE)
        qicons.paint(
            painter,
            self.icon_name,
            QRectF(left, rect.center().y() - side / 2, side, side),
            self.content_color(),
        )
        left += side + ICON_GAP
        painter.drawText(
            QRectF(left, rect.top(), text_width + 1, rect.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            text,
        )
        if self._focused and self._focus_visible:
            self.paint_focus_ring(painter, rect)
        painter.end()

    # 涟漪与按钮一致
    mousePressEvent = M3Button.mousePressEvent
    mouseReleaseEvent = M3Button.mouseReleaseEvent
    keyPressEvent = M3Button.keyPressEvent
    start_ripple = M3Button.start_ripple



class M3Labeled(QWidget):
    """给非字段控件套上与轮廓框同一套标签系统。

    分段按钮、开关这类控件自己没有标签，原来在控件上方堆一行说明文字，
    于是 56dp 的轮廓框与 40dp / 32dp 的控件顶边差出一级台阶。
    这里把标签画在与浮动标签同一条基线上（框顶 8.5dp），控件在剩下的
    48dp 内容带里垂直居中，与文本框、下拉框的输入区对齐。

    标签占掉顶上 16dp（8.5dp 框顶加半个行高），所以放进来的控件不能高于
    32dp：40dp 的控件居中后顶边落在 12dp，会把标签的下沿切掉一截。
    需要更高的控件就别套这一层，改用 56dp 轮廓框。
    """

    def __init__(self, label: str, child: QWidget, parent: QWidget | None = None):
        super().__init__(parent)
        self._label = label
        self.child = child
        self._palette = _adopt(self)
        self._notch_role = "surface_container_low"
        self.setFixedHeight(qtheme.METRICS["text_field"])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, FIELD_TOP, 0, qtheme.METRICS["text_field"] - FIELD_TOP - 48)
        layout.setSpacing(0)
        layout.addWidget(child, 0, Qt.AlignLeft | Qt.AlignVCenter)

    def label(self) -> str:
        return self._label

    def shell_rect(self) -> QRectF:
        return QRectF(self.rect()).adjusted(0.5, FIELD_TOP + 0.5, -0.5, -0.5)

    def label_chip_rect(self) -> QRectF:
        return floating_label_rect(self.shell_rect(), self._label)

    def decor_rects(self) -> dict[str, QRectF]:
        """自申报：浮动标签。子控件必须落在它的下沿之下（设计 D7）。"""
        if not self._label:
            return {}
        return {"label": self.label_chip_rect()}

    def set_palette(self, palette: dict[str, str], role: str | None = None) -> None:
        self._palette = palette
        if role:
            self._notch_role = role
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.shell_rect()
        _draw_floating_label(
            painter,
            rect,
            self._palette,
            self._label,
            focused=False,
            notch_role=self._notch_role,
        )
        painter.end()


class M3Chip(QLabel):
    """标签芯片：32dp 高、8dp 圆角（M3 small 档）、容器色调。

    QLabel 的 QSS 背景不会被 ``border-radius`` 裁切（只有描边会），
    所以底色与圆角由 ``paintEvent`` 自绘，QSS 只留字体与内边距。
    """

    PADDING = 12

    def __init__(self, text: str = "", accent: bool = False, parent: QWidget | None = None):
        super().__init__(text, parent)
        self._accent = bool(accent)
        self._palette = _adopt(self)
        self.setObjectName("m3ChipAccent" if accent else "m3Chip")
        self.setFixedHeight(qtheme.METRICS["chip"])
        self.setAlignment(Qt.AlignCenter)

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def radius(self) -> int:
        return qtheme.radius(qtheme.COMPONENT_SHAPE["chip"], self.height())

    def sizeHint(self):  # noqa: N802
        hint = super().sizeHint()
        return QSize(hint.width() + self.PADDING * 2, qtheme.METRICS["chip"])

    def minimumSizeHint(self):  # noqa: N802
        return self.sizeHint()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        radius = self.radius()
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self._accent:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(self._palette["secondary_container"]))
        else:
            painter.setPen(QPen(QColor(self._palette["outline"]), 1.0))
            painter.setBrush(QColor(self._palette["surface_container_high"]))
        painter.drawRoundedRect(box, radius, radius)
        painter.end()
        super().paintEvent(event)


# ---------------------------------------------------------------- 轮廓文本框


def _paint_outline_field(
    painter: QPainter,
    rect: QRectF,
    palette: dict[str, str],
    *,
    focused: bool,
    hovered: bool,
    radius: int = qtheme.SHAPES["extra_small"],
    background_role: str = "surface",
    notch_role: str = "surface_container_low",
) -> tuple[float, str]:
    """画轮廓文本框 / 下拉框的外框，返回 (描边宽度, 描边颜色)。"""
    width = 2.0 if focused else 1.0
    if focused:
        color = palette["primary"]
    elif hovered:
        color = palette["on_surface"]
    else:
        color = palette["outline"]
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(rect.adjusted(width / 2, width / 2, -width / 2, -width / 2), radius, radius)
    painter.fillPath(path, QColor(palette[background_role]))
    painter.setPen(QPen(QColor(color), width))
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(path)
    painter.restore()
    return width, color


#: 轮廓控件顶部给浮动标签留的高度：56dp 控件里 8dp 放标签、48dp 是输入区。
#: 标签必须落在控件自己的矩形内，否则会被 Qt 裁掉半个字。
FIELD_TOP = 8


def floating_label_rect(rect: QRectF, label: str) -> QRectF:
    """浮动标签占比的矩形：与 ``_draw_floating_label`` 完全同一算路。

    单独抽出来给 ``decor_rects()`` 用：绘制与申报必须是同一套几何，
    否则不重叠断言只能证明两套算法各自自洽。
    """
    metrics = QFontMetricsF(ui_font("body_small"))
    width = metrics.horizontalAdvance(label) + 12
    top = rect.top() - metrics.height() / 2
    return QRectF(rect.left() + 12, top, width, metrics.height())


def _draw_floating_label(
    painter: QPainter,
    rect: QRectF,
    palette: dict[str, str],
    label: str,
    *,
    focused: bool,
    notch_role: str,
) -> QRectF:
    """在描边上开口写标签，返回标签占位矩形。"""
    font = ui_font("body_small")
    chip = floating_label_rect(rect, label)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.fillRect(chip, QColor(palette[notch_role]))
    painter.setFont(font)
    painter.setPen(QColor(palette["primary"] if focused else palette["on_surface_variant"]))
    painter.drawText(chip, Qt.AlignLeft | Qt.AlignVCenter, label)
    painter.restore()
    return chip


class M3TextField(QWidget):
    """轮廓文本框：56dp、4dp 圆角、浮动标签、聚焦 2dp 主色描边。"""

    MIN_WIDTH = 160

    def __init__(self, label: str = "", text: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._label = label
        self._palette = _adopt(self)
        self._hover = False
        self._focused = False
        self._notch_role = "surface_container_low"
        self._placeholder = ""
        self.setFixedHeight(qtheme.METRICS["text_field"])
        self.setMinimumWidth(self.MIN_WIDTH)
        self.setFocusPolicy(Qt.StrongFocus)
        self.edit = QLineEdit(self)
        self.edit.setFont(ui_font("body_large"))
        self.edit.setText(text)
        self.edit.setFrame(False)
        self.edit.setAttribute(Qt.WA_MacShowFocusRect, False)
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(self._sync_float)
        self.edit.textChanged.connect(self.update)
        self._sync_float()

    # ---------- 代理 QLineEdit ----------

    def text(self) -> str:
        return self.edit.text()

    def setText(self, text: str) -> None:
        self.edit.setText(text)

    def setPlaceholderText(self, text: str) -> None:
        """标签本身已经当提示用；占位文本只在标签浮起后才有位置显示。"""
        self._placeholder = text
        self._sync_float()

    def setClearButtonEnabled(self, enabled: bool) -> None:
        self.edit.setClearButtonEnabled(enabled)

    def set_palette(self, palette: dict[str, str], notch_role: str | None = None) -> None:
        self._palette = palette
        if notch_role is not None:  # 不传就保留原来的角色，避免统一重刷时被重置
            self._notch_role = notch_role
        self.update()

    def set_label(self, text: str) -> None:
        self._label = text
        self.update()

    def floated(self) -> bool:
        return bool(self.edit.text()) or self._focused

    def has_focus_state(self) -> bool:
        return self._focused

    def border_state(self) -> tuple[float, str]:
        """当前描边 (宽度, 颜色)：聚焦 2dp 主色，悬停 1dp on_surface。"""
        if self._focused:
            return 2.0, self._palette["primary"]
        if self._hover:
            return 1.0, self._palette["on_surface"]
        return 1.0, self._palette["outline"]

    def _sync_float(self) -> None:
        self.edit.setPlaceholderText(self._placeholder if self.floated() else "")
        height = max(0, self.height() - FIELD_TOP)
        if self.floated():
            self.edit.setGeometry(16, FIELD_TOP + 10, max(0, self.width() - 48), max(0, height - 16))
        else:
            self.edit.setGeometry(16, FIELD_TOP, max(0, self.width() - 48), height)
        self.update()

    # ---------- 几何 ----------

    def field_rect(self) -> QRectF:
        return QRectF(self.rect()).adjusted(0.5, FIELD_TOP + 0.5, -0.5, -0.5)

    def label_chip_rect(self) -> QRectF:
        return floating_label_rect(self.field_rect(), self._label)

    def decor_rects(self) -> dict[str, QRectF]:
        # 浮起后的标签才算装饰；没浮起时它是输入区里的占位文字
        if not self._label or not self.floated():
            return {}
        return {"label": self.label_chip_rect()}

    # ---------- 事件 ----------

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_float()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.edit:
            if event.type() in (QEvent.FocusIn, QEvent.FocusOut):
                self._focused = event.type() == QEvent.FocusIn
                self._sync_float()
            elif event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.returnPressed.emit()
                return True
        return super().eventFilter(obj, event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.edit.setFocus(Qt.MouseFocusReason)
        super().mousePressEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        self.edit.setFocus(Qt.TabFocusReason)
        super().focusInEvent(event)

    # ---------- 绘制 ----------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.field_rect()
        _paint_outline_field(
            painter,
            rect,
            self._palette,
            focused=self._focused,
            hovered=self._hover,
            background_role=self._notch_role,
            notch_role=self._notch_role,
        )
        if self._label:
            if self.floated():
                _draw_floating_label(
                    painter,
                    rect,
                    self._palette,
                    self._label,
                    focused=self._focused,
                    notch_role=self._notch_role,
                )
            else:
                painter.save()
                painter.setFont(ui_font("body_large"))
                painter.setPen(QColor(self._palette["on_surface_variant"]))
                painter.drawText(
                    QRectF(16, FIELD_TOP, rect.width() - 32, rect.height()),
                    Qt.AlignLeft | Qt.AlignVCenter,
                    self._label,
                )
                painter.restore()
        painter.end()

    # 供组装层连接的信号（转发 QLineEdit 的）
    @property
    def textChanged(self):  # noqa: N802 - 与 Qt 习惯一致
        return self.edit.textChanged

    @property
    def returnPressed(self):  # noqa: N802
        return self.edit.returnPressed


class M3Select(QWidget):
    """轮廓下拉：56dp、浮动标签常驻、弹出应用内 QMenu（12dp 圆角）。"""

    currentIndexChanged = Signal(int)

    def __init__(self, label: str = "", items: list[str] | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._label = label
        self._items: list[str] = list(items or [])
        self._index = 0 if self._items else -1
        self._palette = _adopt(self)
        self._notch_role = "surface_container_low"
        self._hover = False
        self._focused = False
        self.setFixedHeight(qtheme.METRICS["text_field"])
        self.setMinimumWidth(180)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)

    # ---------- 数据 ----------

    def addItems(self, items) -> None:  # noqa: N802
        self._items.extend(str(item) for item in items)
        if self._index < 0 and self._items:
            self._index = 0
        self.update()

    def items(self) -> list[str]:
        return list(self._items)

    def currentIndex(self) -> int:  # noqa: N802
        return self._index

    def currentText(self) -> str:  # noqa: N802
        if 0 <= self._index < len(self._items):
            return self._items[self._index]
        return ""

    def setCurrentIndex(self, index: int, emit: bool = False) -> None:  # noqa: N802
        if not (0 <= index < len(self._items)) or index == self._index:
            return
        self._index = index
        self.update()
        if emit:
            self.currentIndexChanged.emit(index)

    def setCurrentText(self, text: str, emit: bool = False) -> None:  # noqa: N802
        if text in self._items:
            self.setCurrentIndex(self._items.index(text), emit=emit)

    def set_palette(self, palette: dict[str, str], notch_role: str | None = None) -> None:
        self._palette = palette
        if notch_role is not None:  # 不传就保留原来的角色，避免统一重刷时被重置
            self._notch_role = notch_role
        self.update()

    def border_state(self) -> tuple[float, str]:
        if self._focused:
            return 2.0, self._palette["primary"]
        if self._hover:
            return 1.0, self._palette["on_surface"]
        return 1.0, self._palette["outline"]

    def field_rect(self) -> QRectF:
        return QRectF(self.rect()).adjusted(0.5, FIELD_TOP + 0.5, -0.5, -0.5)

    def label_chip_rect(self) -> QRectF:
        return floating_label_rect(self.field_rect(), self._label)

    def decor_rects(self) -> dict[str, QRectF]:
        if not self._label:
            return {}
        return {"label": self.label_chip_rect()}

    # ---------- 交互 ----------

    def _open_menu(self) -> None:
        menu = M3Menu(self)
        menu.set_palette(self._palette)
        menu.setMinimumWidth(max(self.width(), qtheme.METRICS["menu_min_width"]))
        for index, text in enumerate(self._items):
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(index == self._index)
            action.triggered.connect(lambda _checked=False, i=index: self.setCurrentIndex(i, emit=True))
        menu.exec(self.mapToGlobal(QPoint(0, self.height() + 4)))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._focused = True
            self.setFocus(Qt.MouseFocusReason)
            self._open_menu()
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_Down):
            self._open_menu()
            return
        super().keyPressEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._focused = True
        self._focus_visible = focus_is_visible(event.reason())
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._focused = False
        self.update()
        super().focusOutEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.field_rect()
        _paint_outline_field(
            painter,
            rect,
            self._palette,
            focused=self._focused,
            hovered=self._hover,
            background_role=self._notch_role,
            notch_role=self._notch_role,
        )
        painter.setFont(ui_font("body_large"))
        painter.setPen(QColor(self._palette["on_surface"]))
        painter.drawText(
            QRectF(16, FIELD_TOP + 10, rect.width() - 56, rect.height() - 16),
            Qt.AlignLeft | Qt.AlignVCenter,
            self.currentText(),
        )
        qicons.paint(
            painter,
            "expand_more",
            QRectF(rect.right() - 40, rect.center().y() - 12, 24, 24),
            self._palette["on_surface_variant"],
        )
        if self._label:
            _draw_floating_label(
                painter,
                rect,
                self._palette,
                self._label,
                focused=self._focused,
                notch_role=self._notch_role,
            )
        painter.end()


# ---------------------------------------------------------------- 分段按钮


class _M3Segment(_M3Interactive, QPushButton):
    """分段按钮的一段：自绘底色与状态层，外圈与分隔线拼出整组的轮廓。

    焦点指示按设计 D5 由**整组**画一个环：每段把整组轮廓路径裁到自己的矩形
    再描边，拼起来就是一条连续的 3dp 环，相邻段不会各出一个环。
    """

    def __init__(self, text: str, group: QWidget):
        super().__init__(text, group)
        self._init_interaction()
        self._group = group
        self._position = "middle"
        self._group_focused = False
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedHeight(qtheme.METRICS["segmented"])
        self.setFont(ui_font("label_large"))

    # ---------- 形状 ----------

    def set_position(self, position: str) -> None:
        self._position = position
        self.setProperty("segment", position)
        self.update()

    def segment_shape(self, rect: QRectF) -> QPainterPath:
        radius = qtheme.radius(qtheme.COMPONENT_SHAPE["segmented"], int(rect.height()))
        path = QPainterPath()
        left = radius if self._position in ("first", "only") else 0.0
        right = radius if self._position in ("last", "only") else 0.0
        path.moveTo(rect.left() + left, rect.top())
        if right:
            path.lineTo(rect.right() - right, rect.top())
            path.arcTo(QRectF(rect.right() - 2 * right, rect.top(), 2 * right, 2 * right), 90, -90)
            path.lineTo(rect.right(), rect.bottom() - right)
            path.arcTo(
                QRectF(rect.right() - 2 * right, rect.bottom() - 2 * right, 2 * right, 2 * right), 0, -90
            )
        else:
            path.lineTo(rect.right(), rect.top())
            path.lineTo(rect.right(), rect.bottom())
        if left:
            path.lineTo(rect.left() + left, rect.bottom())
            path.arcTo(
                QRectF(rect.left(), rect.bottom() - 2 * left, 2 * left, 2 * left), 270, -90
            )
            path.lineTo(rect.left(), rect.top() + left)
            path.arcTo(QRectF(rect.left(), rect.top(), 2 * left, 2 * left), 180, -90)
        else:
            path.lineTo(rect.left(), rect.bottom())
            path.lineTo(rect.left(), rect.top())
        path.closeSubpath()
        return path

    def group_rect(self) -> QRectF:
        """整组在本地坐标里的矩形，用来拼外圈与分隔线。"""
        return QRectF(self._group.rect()).translated(-self.x(), -self.y())

    def group_outline(self, inset: float) -> QPainterPath:
        group = self.group_rect().adjusted(inset, inset, -inset, -inset)
        radius = qtheme.radius(qtheme.COMPONENT_SHAPE["segmented"], int(group.height()))
        path = QPainterPath()
        path.addRoundedRect(group, radius, radius)
        return path

    def shape_rect(self) -> QRectF:
        return QRectF(self.rect())

    def shape_radius(self, rect: QRectF) -> float:
        return qtheme.radius(qtheme.COMPONENT_SHAPE["segmented"], int(rect.height()))

    def shape_path(self, rect: QRectF | None = None) -> QPainterPath:
        return self.segment_shape(QRectF(self.rect()) if rect is None else rect)

    # ---------- 外观 ----------

    def container_color(self) -> str | None:
        if self.isChecked() and self.isEnabled():
            return self._palette["secondary_container"]
        return None

    def content_color(self) -> str:
        if not self.isEnabled():
            return _state(
                self._palette["on_surface"], self._palette["surface"], qtheme.STATE["disabled_content"]
            )
        if self.isChecked():
            return self._palette["on_secondary_container"]
        return self._palette["on_surface"]

    def border_color(self) -> str | None:
        return self._palette["outline"] if self.isEnabled() else self._palette["outline_variant"]

    def ripple_role(self) -> str:
        return "on_secondary_container" if self.isChecked() else "on_surface"

    def state_layers(self) -> list[tuple[str, float]]:
        overlay = "on_secondary_container" if self.isChecked() else "on_surface"
        layers: list[tuple[str, float]] = []
        if self._hover and self.isEnabled():
            layers.append((overlay, qtheme.STATE["hover"]))
        if self._group_focused:
            layers.append((overlay, qtheme.STATE["focus"]))
        if self._pressed and self.isEnabled():
            layers.append((overlay, qtheme.STATE["pressed"]))
        return layers

    def content_size(self) -> QSize:
        metrics = QFontMetricsF(ui_font("label_large"))
        width = int(math.ceil(metrics.horizontalAdvance(self.text()))) + 18 * 2
        return QSize(width, qtheme.METRICS["segmented"])

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.content_size()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.content_size()

    # ---------- 绘制 ----------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect())
        path = self.segment_shape(rect)

        painter.save()
        painter.setClipPath(path)
        container = self.container_color()
        if container is not None:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(container))
            painter.drawPath(path)
        for role, alpha in self.state_layers():
            overlay = QColor(self._palette[role])
            overlay.setAlphaF(alpha)
            painter.setPen(Qt.NoPen)
            painter.setBrush(overlay)
            painter.drawPath(path)
        self.paint_ripple(painter, path, rect)
        painter.restore()

        # 描边只有整组的一条外轮廓（M3 分段按钮段间不画分隔线），
        # 把整组轮廓裁到本段再描一次，拼起来就是连续的一圈。
        border = self.border_color()
        if border is not None:
            painter.save()
            painter.setClipRect(rect)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(border), 1.0))
            painter.drawPath(self.group_outline(0.5))
            painter.restore()

        font = ui_font("label_large")
        painter.setFont(font)
        painter.setPen(QColor(self.content_color()))
        painter.drawText(rect, Qt.AlignCenter, self.text())

        if self._group_focused:
            self._paint_group_ring(painter)
        painter.end()

    def _paint_group_ring(self, painter: QPainter) -> None:
        width = float(qtheme.METRICS["focus_ring"])
        painter.save()
        painter.setClipRect(QRectF(self.rect()))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(self._palette["primary"]), width))
        painter.drawPath(self.group_outline(width / 2))
        painter.restore()

    # ---------- 交互 ----------

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.isEnabled():
            self._pressed = True
            set_ripple(self, event.position())
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._pressed = False
            self.update()
        super().mouseReleaseEvent(event)


class M3SegmentedButton(QWidget):
    """分段按钮：32dp 高、外全圆内直角，单选用 QButtonGroup。"""

    currentIndexChanged = Signal(int)

    def __init__(self, items: list[str] | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._buttons: list[_M3Segment] = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(0)
        self._palette = _adopt(self)
        self.setFixedHeight(qtheme.METRICS["segmented"])
        # 整组算一个 Tab 停留点，左右方向键在段之间切换
        self.setFocusPolicy(Qt.StrongFocus)
        self._focused = False
        if items:
            self.addItems(items)

    def addItems(self, items) -> None:  # noqa: N802
        for text in items:
            button = _M3Segment(text, self)
            button.set_palette(self._palette)
            self._group.addButton(button)
            self._buttons.append(button)
            self.row.addWidget(button)
            button.clicked.connect(self._on_clicked)
        self._restyle()
        if self._buttons and self.currentIndex() < 0:
            self._buttons[0].setChecked(True)

    def _restyle(self) -> None:
        total = len(self._buttons)
        for index, button in enumerate(self._buttons):
            if total == 1:
                segment = "only"
            elif index == 0:
                segment = "first"
            elif index == total - 1:
                segment = "last"
            else:
                segment = "middle"
            button.set_position(segment)
            button._group_focused = self._focused

    def _on_clicked(self) -> None:
        self.currentIndexChanged.emit(self.currentIndex())

    def currentIndex(self) -> int:  # noqa: N802
        for index, button in enumerate(self._buttons):
            if button.isChecked():
                return index
        return -1

    def currentText(self) -> str:  # noqa: N802
        index = self.currentIndex()
        return self._buttons[index].text() if 0 <= index < len(self._buttons) else ""

    def setCurrentIndex(self, index: int, emit: bool = False) -> None:  # noqa: N802
        if 0 <= index < len(self._buttons):
            self._buttons[index].setChecked(True)
            for button in self._buttons:
                button.update()
            if emit:
                self.currentIndexChanged.emit(index)

    def setCurrentText(self, text: str, emit: bool = False) -> None:  # noqa: N802
        for index, button in enumerate(self._buttons):
            if button.text() == text:
                self.setCurrentIndex(index, emit=emit)
                return

    def buttons(self) -> list[QPushButton]:
        return list(self._buttons)

    # ---------- 键盘 ----------

    def keyPressEvent(self, event) -> None:  # noqa: N802
        count = len(self._buttons)
        if not count or not self.isEnabled():
            super().keyPressEvent(event)
            return
        index, key = self.currentIndex(), event.key()
        if key in (Qt.Key_Left, Qt.Key_Up):
            self.setCurrentIndex((index - 1) % count, emit=True)
            return
        if key in (Qt.Key_Right, Qt.Key_Down):
            self.setCurrentIndex((index + 1) % count, emit=True)
            return
        if key == Qt.Key_Home:
            self.setCurrentIndex(0, emit=True)
            return
        if key == Qt.Key_End:
            self.setCurrentIndex(count - 1, emit=True)
            return
        if key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.currentIndexChanged.emit(self.currentIndex())
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._focused = True
        self._focus_visible = focus_is_visible(event.reason())
        self._sync_focus_ring()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._focused = False
        self._sync_focus_ring()
        super().focusOutEvent(event)

    def _sync_focus_ring(self) -> None:
        visible = self._focused and getattr(self, "_focus_visible", True)
        for button in self._buttons:
            button._group_focused = visible
            button.update()

    def focus_ring_visible(self) -> bool:
        return self._focused and getattr(self, "_focus_visible", True)

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        for button in self._buttons:
            button.set_palette(palette)
        self.update()

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        super().setEnabled(enabled)
        for button in self._buttons:
            button.setEnabled(enabled)
        self.update()


# ---------------------------------------------------------------- 开关


class M3Switch(QWidget):
    """开关：52×32 轨道 + 24dp 滑块，切换时 200ms 平滑移动。"""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._checked = bool(checked)
        self._position = 1.0 if checked else 0.0
        self._palette = _adopt(self)
        self._hover = False
        self._pressed = False
        self._focused = False
        inset = qtheme.METRICS["focus_ring"] + qtheme.METRICS["focus_offset"]
        self.setFixedSize(
            qtheme.METRICS["switch_width"] + 2 * inset,
            qtheme.METRICS["switch_height"] + 2 * inset,
        )
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("开关")
        self._animation: QVariantAnimation | None = None

    def track_rect(self) -> QRectF:
        """轨道是 52×32；控件矩形四周多留出焦点环的位置（5dp）。"""
        inset = float(qtheme.METRICS["focus_ring"] + qtheme.METRICS["focus_offset"])
        return QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def setChecked(self, checked: bool, animate: bool = True) -> None:  # noqa: N802
        checked = bool(checked)
        if checked == self._checked:
            self._settle(checked)
            return
        self._checked = checked
        if animate:
            self._animate_to(1.0 if checked else 0.0)
        else:
            self._position = 1.0 if checked else 0.0
            self.update()
        self.toggled.emit(checked)

    def toggle(self) -> None:
        self.setChecked(not self._checked)

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def _settle(self, checked: bool) -> None:
        target = 1.0 if checked else 0.0
        if abs(self._position - target) > 1e-3:
            self._animate_to(target)

    def _animate_to(self, target: float) -> None:
        if self._animation is not None:
            self._animation.stop()
            self._animation = None
        if not motion_enabled():
            self._position = float(target)
            self.update()
            return
        animation = QVariantAnimation(self)
        animation.setStartValue(self._position)
        animation.setEndValue(target)
        animation.setDuration(qtheme.DURATION["long"])
        animation.setEasingCurve(QEasingCurve.OutCubic)
        animation.valueChanged.connect(self._on_step)
        animation.finished.connect(self.update)
        self._animation = animation
        animation.start()

    def _on_step(self, value) -> None:
        self._position = float(value)
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._pressed = False
            self.update()
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.toggle()
            self.setFocus(Qt.MouseFocusReason)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.toggle()
            return
        super().keyPressEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._focused = True
        self._focus_visible = focus_is_visible(event.reason())
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._focused = False
        self.update()
        super().focusOutEvent(event)

    def thumb_size(self) -> float:
        """未选中 16dp、选中 24dp，随动画位置插值。"""
        small = float(qtheme.METRICS["switch_thumb_off"])
        large = float(qtheme.METRICS["switch_thumb"])
        return small + (large - small) * self._position

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        track = self.track_rect()
        height = track.height()
        width = track.width()
        radius = height / 2
        border = float(qtheme.METRICS["switch_track_border"])

        painter.setPen(Qt.NoPen)
        if self._checked:
            painter.setBrush(QColor(self._palette["primary"]))
            painter.drawRoundedRect(track, radius, radius)
        else:
            painter.setBrush(QColor(self._palette["surface_variant"]))
            painter.drawRoundedRect(track, radius, radius)
            # 未选中靠 2dp 描边立住形状，不靠满填的灰底
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(self._palette["outline"]), border))
            painter.drawRoundedRect(track.adjusted(border / 2, border / 2, -border / 2, -border / 2), radius, radius)

        # 状态层：先悬停再按下，两层独立叠加，只染轨道不染滑块
        painter.setPen(Qt.NoPen)
        for active, ratio in ((self._hover, qtheme.STATE["hover"]), (self._pressed, qtheme.STATE["pressed"])):
            if not active:
                continue
            overlay = QColor(self._palette["on_surface"] if self._checked else self._palette["on_surface"])
            overlay.setAlphaF(ratio)
            painter.setBrush(overlay)
            painter.drawRoundedRect(track, radius, radius)

        thumb_size = self.thumb_size()
        margin = track.top() + (height - thumb_size) / 2
        # 滑块中心在两个端点的边距之间插值，两端都贴边
        left = track.left() + (height - thumb_size) / 2
        right = track.right() - (height - thumb_size) / 2 - thumb_size
        x = left + (right - left) * self._position
        thumb = QRectF(x, margin, thumb_size, thumb_size)
        thumb_color = self._palette["on_primary"] if self._checked else self._palette["outline"]
        painter.setBrush(QColor(thumb_color))
        painter.drawEllipse(thumb)

        if self._focused and getattr(self, "_focus_visible", True):
            self._paint_focus_ring(painter, track, radius)
        painter.end()

    def _paint_focus_ring(self, painter: QPainter, track: QRectF, radius: float) -> None:
        """3dp 外环、与轨道边缘相距 2dp；控件矩形已为它留出 5dp。"""
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(self._palette["primary"]), qtheme.METRICS["focus_ring"]))
        offset = qtheme.METRICS["focus_offset"] + qtheme.METRICS["focus_ring"] / 2
        ring = track.adjusted(-offset, -offset, offset, offset)
        painter.drawRoundedRect(ring, radius + offset, radius + offset)

    def focus_ring_rect(self) -> QRectF:
        offset = float(qtheme.METRICS["focus_offset"] + qtheme.METRICS["focus_ring"] / 2)
        return self.track_rect().adjusted(-offset, -offset, offset, offset)

    def decor_rects(self) -> dict[str, QRectF]:
        return {"focus": self.focus_ring_rect()}


# ---------------------------------------------------------------- 勾选框


def paint_check(
    painter: QPainter,
    box: QRectF,
    checked: bool,
    palette: dict[str, str],
    *,
    hovered: bool = False,
    enabled: bool = True,
) -> None:
    """M3 勾选框：2dp 描边、选中填主色并画勾。委托与独立控件共用。"""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    radius = 2.0
    if checked:
        fill = palette["primary"] if enabled else _state(
            palette["primary"], palette["surface"], qtheme.STATE["disabled_container"]
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(box, radius, radius)
        qicons.paint(
            painter,
            "check",
            box.adjusted(box.width() * 0.12, box.height() * 0.12, -box.width() * 0.12, -box.height() * 0.12),
            palette["on_primary"],
        )
    else:
        border = palette["on_surface"] if hovered else palette["outline"]
        if not enabled:
            border = palette["outline_variant"]
        painter.setBrush(QColor(palette["surface"]))
        painter.setPen(QPen(QColor(border), 2))
        painter.drawRoundedRect(box.adjusted(1, 1, -1, -1), radius, radius)
    painter.restore()


class M3CheckBox(QWidget):
    """勾选框：18dp 方框 + 文字，触摸目标 48dp。"""

    toggled = Signal(bool)

    def __init__(self, text: str = "", checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self._checked = bool(checked)
        self._palette = _adopt(self)
        self._hover = False
        self._focused = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedHeight(qtheme.METRICS["touch_target"])
        self.setAccessibleName(text)
        metrics = QFontMetricsF(ui_font("body_medium"))
        self.setMinimumWidth(int(metrics.horizontalAdvance(text) + 48))

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def setChecked(self, checked: bool, emit: bool = False) -> None:  # noqa: N802
        checked = bool(checked)
        if checked == self._checked:
            return
        self._checked = checked
        self.update()
        if emit:
            self.toggled.emit(checked)

    def setText(self, text: str) -> None:  # noqa: N802
        self._text = text
        self.update()

    def text(self) -> str:
        return self._text

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
            self.setChecked(not self._checked, emit=True)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key_Space:
            self.setChecked(not self._checked, emit=True)
            return
        super().keyPressEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._focused = True
        self._focus_visible = focus_is_visible(event.reason())
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._focused = False
        self.update()
        super().focusOutEvent(event)

    def focus_ring_visible(self) -> bool:
        return self._focused and getattr(self, "_focus_visible", True)

    def box_rect(self) -> QRectF:
        """没有文字时（表头全选）方框居中，与行首勾选框同轴。"""
        size = float(qtheme.METRICS["checkbox"])
        if not self._text:
            return QRectF((self.width() - size) / 2, (self.height() - size) / 2, size, size)
        return QRectF(6, (self.height() - size) / 2, size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        box = self.box_rect()
        paint_check(painter, box, self._checked, self._palette, hovered=self._hover, enabled=self.isEnabled())
        if self._text:
            painter.setFont(ui_font("body_medium"))
            painter.setPen(
                QColor(
                    self._palette["on_surface"]
                    if self.isEnabled()
                    else self._palette["on_surface_variant"]
                )
            )
            painter.drawText(
                QRectF(box.right() + 8, 0, self.width() - box.right() - 12, self.height()),
                Qt.AlignLeft | Qt.AlignVCenter,
                self._text,
            )
        # 表头那只全选框没有文字，焦点环不能跟着文字一起被跳过
        if self._focused and getattr(self, "_focus_visible", True):
            # 3dp 外环 + 2dp 偏移，画在方框外侧（勾选框自己有 48dp 触摸目标）
            width = float(qtheme.METRICS["focus_ring"])
            offset = float(qtheme.METRICS["focus_offset"])
            grow = offset + width / 2
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(self._palette["primary"]), width))
            ring = box.adjusted(-grow, -grow, grow, grow)
            painter.drawRoundedRect(ring, 2 + grow, 2 + grow)
        painter.end()

    def focus_ring_rect(self) -> QRectF:
        grow = float(qtheme.METRICS["focus_offset"] + qtheme.METRICS["focus_ring"] / 2)
        return self.box_rect().adjusted(-grow, -grow, grow, grow)

    def decor_rects(self) -> dict[str, QRectF]:
        return {"focus": self.focus_ring_rect()}


# ---------------------------------------------------------------- 进度条


class M3LinearProgress(QWidget):
    """4dp 线性进度：确定态按比例填充，不确定态单段循环；隐藏即停表。"""

    HEIGHT = 4

    def __init__(self, parent: QWidget | None = None, *, indeterminate: bool = True):
        super().__init__(parent)
        self._palette = _adopt(self)
        self._value = 0.0
        self._indeterminate = indeterminate
        self._phase = 0.0
        self.setFixedHeight(self.HEIGHT)
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._tick)
        self.set_accessible_name("进度")

    def set_accessible_name(self, name: str) -> None:
        self.setAccessibleName(name)

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def is_indeterminate(self) -> bool:
        return self._indeterminate

    def set_indeterminate(self, indeterminate: bool) -> None:
        self._indeterminate = bool(indeterminate)
        if self._indeterminate and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def setValue(self, value: float) -> None:  # noqa: N802
        """0.0–1.0 的确定进度。"""
        self._indeterminate = False
        self._value = max(0.0, min(1.0, float(value)))
        self._timer.stop()
        self.update()

    def value(self) -> float:
        return 0.0 if self._indeterminate else self._value

    def _tick(self) -> None:
        self._phase = (self._phase + 0.02) % 1.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._indeterminate:
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        rect = QRectF(self.rect())
        radius = rect.height() / 2
        painter.setBrush(QColor(self._palette["secondary_container"]))
        painter.drawRoundedRect(rect, radius, radius)
        painter.setBrush(QColor(self._palette["primary"]))
        if self._indeterminate:
            width = rect.width()
            segment = max(48.0, width * 0.25)
            travel = width + segment
            x = -segment + travel * self._phase
            bar = QRectF(x, 0, segment, rect.height()).intersected(rect)
            if bar.width() > 0:
                painter.drawRoundedRect(bar, radius, radius)
        elif self._value > 0:
            bar = QRectF(0, 0, max(radius * 2, rect.width() * self._value), rect.height())
            painter.drawRoundedRect(bar, radius, radius)
        painter.end()


# ---------------------------------------------------------------- 提示条


class M3Snackbar(QFrame):
    """底部提示条：48dp、反色容器、单条替换、6 秒自收。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("m3Snackbar")
        self.setFixedHeight(qtheme.METRICS["snackbar"])
        self.setMinimumWidth(280)
        self._palette = _adopt(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 8, 0)
        row.setSpacing(8)
        self.label = QLabel("")
        self.label.setObjectName("bodyMedium")
        self.label.setWordWrap(False)
        self.label.setTextInteractionFlags(Qt.NoTextInteraction)
        row.addWidget(self.label, 1)
        self.close_button = M3IconButton("close", "关闭提示")
        self.close_button.setProperty("inverse", True)
        self.close_button.clicked.connect(self.dismiss)
        row.addWidget(self.close_button, 0, Qt.AlignVCenter)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        self._anim: QPropertyAnimation | None = None
        self.hide()

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.close_button.set_palette(palette)
        self.close_button.set_icon_color_role("inverse_on_surface")
        self.update()

    def message(self) -> str:
        return self.label.text()

    def _opacity_effect(self) -> QGraphicsOpacityEffect | None:
        effect = self.graphicsEffect()
        if effect is not None and not isinstance(effect, QGraphicsOpacityEffect):
            return None
        if effect is None:
            effect = QGraphicsOpacityEffect(self)
            effect.setOpacity(1.0)
            self.setGraphicsEffect(effect)
        return effect

    def _fade(self, end: float, hide_after: bool = False) -> None:
        effect = self._opacity_effect()
        if effect is None:
            if hide_after:
                self.hide()
            return
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(qtheme.DURATION["long"])
        animation.setStartValue(effect.opacity())
        animation.setEndValue(end)
        animation.setEasingCurve(QEasingCurve.OutCubic)
        if hide_after:
            animation.finished.connect(self._finish_hide)
        self._anim = animation
        animation.start()

    def _finish_hide(self) -> None:
        self._anim = None
        self.hide()

    def show_message(self, text: str, seconds: int = 6) -> None:
        """显示一条提示；新提示替换旧提示，计时重来。"""
        self._timer.stop()
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        self.label.setText(text)
        self._elide_to(self.width())
        was_visible = self.isVisible()
        effect = self._opacity_effect()
        if not was_visible and motion_enabled() and effect is not None:
            effect.setOpacity(0.0)
        self.show()
        self.raise_()
        if not was_visible and motion_enabled():
            self._fade(1.0)
        elif effect is not None:
            effect.setOpacity(1.0)
        self._timer.start(max(1, seconds) * 1000)

    def dismiss(self) -> None:
        self._timer.stop()
        if not self.isVisible():
            return
        if motion_enabled():
            self._fade(0.0, hide_after=True)
        else:
            self.hide()

    def fit(self, available: int) -> None:
        """按可用宽度定宽，长文本省略而不撑破布局。"""
        width = max(280, min(qtheme.METRICS["snackbar_max"], available))
        self.setFixedWidth(width)
        self._elide_to(width - 72)

    def _elide_to(self, width: int) -> None:
        text = self.label.text()
        metrics = QFontMetricsF(ui_font("body_medium"))
        if width > 0:
            self.label.setText(metrics.elidedText(text, Qt.ElideRight, max(80.0, float(width))))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)


# ---------------------------------------------------------------- 遮罩对话框


class M3DialogHost(QWidget):
    """窗口内模态对话框：32% 暗色遮罩、28dp 圆角卡片、四层高度阴影。

    全部用应用内控件实现，不拉 ``QMessageBox``；同一时刻只有一个对话框，
    ``ask`` 以嵌套事件循环返回用户选择，键盘 Esc 取消、Enter 确认、Tab 轮换焦点。
    """

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("m3DialogHost")
        self._palette = _adopt(self)
        self._result = False
        self._loop: QEventLoop | None = None
        self._closing = False
        self._opacity_anim: QPropertyAnimation | None = None
        self._buttons: list[M3Button] = []
        self._cancel_index = -1
        self._focus_index = 0
        self._card = QFrame(self)
        self._card.setObjectName("m3DialogCard")
        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow_color = QColor(self._palette["shadow"])
        shadow_color.setAlphaF(0.38)
        shadow.setColor(shadow_color)
        self._card.setGraphicsEffect(shadow)
        self._body = QVBoxLayout(self._card)
        self._body.setContentsMargins(
            qtheme.METRICS["dialog_padding"],
            qtheme.METRICS["dialog_padding"],
            qtheme.METRICS["dialog_padding"],
            qtheme.METRICS["dialog_padding"] - 8,
        )
        self._body.setSpacing(16)
        self.title_label = QLabel("")
        self.title_label.setObjectName("headlineSmall")
        self.title_label.setWordWrap(True)
        self.text_label = QLabel("")
        self.text_label.setObjectName("bodyMedium")
        self.text_label.setWordWrap(True)
        self.text_label.setStyleSheet("")
        self._button_row = QHBoxLayout()
        self._button_row.setSpacing(8)
        self._button_row.addStretch(1)
        self._body.addWidget(self.title_label)
        self._body.addWidget(self.text_label)
        self._body.addLayout(self._button_row)
        self._card.hide()
        self.hide()
        self.setFocusPolicy(Qt.StrongFocus)
        parent.installEventFilter(self)

    # ---------- 外观 ----------

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        for button in self._buttons:
            button.set_palette(palette)
        self.update()

    @property
    def card(self) -> QFrame:
        return self._card

    def buttons(self) -> list[M3Button]:
        return list(self._buttons)

    def confirm_button(self) -> M3Button | None:
        for index, button in enumerate(self._buttons):
            if index != self._cancel_index:
                return button
        return self._buttons[0] if self._buttons else None

    def cancel_button(self) -> M3Button | None:
        if 0 <= self._cancel_index < len(self._buttons):
            return self._buttons[self._cancel_index]
        return None

    def is_open(self) -> bool:
        return self._loop is not None

    # ---------- 公开入口 ----------

    def ask(
        self,
        title: str,
        body: str,
        confirm: str = "确定",
        cancel: str | None = "取消",
        *,
        danger: bool = False,
    ) -> bool:
        """显示对话框并阻塞到用户选择，返回是否确认。"""
        self._build(title, body, confirm, cancel, danger)
        return self._run()

    def message(self, title: str, body: str, confirm: str = "知道了") -> None:
        self._build(title, body, confirm, None, False)
        self._run()

    def answer(self, value: bool = True) -> None:
        """给自检用：直接给出答案，等同点击确定 / 取消。"""
        if self._loop is not None:
            self._finish(bool(value))

    # ---------- 构建 ----------

    def _clear(self) -> None:
        for button in self._buttons:
            self._button_row.removeWidget(button)
            button.deleteLater()
        self._buttons = []
        self._cancel_index = -1
        self._focus_index = 0

    def _build(self, title: str, body: str, confirm: str, cancel: str | None, danger: bool) -> None:
        self._clear()
        self.title_label.setText(title)
        self.text_label.setText(body)
        self.text_label.setVisible(bool(body))
        confirm_button = M3Button(confirm, "filled")
        confirm_button.setProperty("danger", "true" if danger else "false")
        confirm_button.set_palette(self._palette)
        confirm_button.clicked.connect(lambda: self._finish(True))
        self._button_row.addWidget(confirm_button)
        self._buttons.append(confirm_button)
        if cancel is not None:
            cancel_button = M3Button(cancel, "text")
            cancel_button.set_palette(self._palette)
            cancel_button.clicked.connect(lambda: self._finish(False))
            self._button_row.addWidget(cancel_button)
            self._buttons.append(cancel_button)
            self._cancel_index = len(self._buttons) - 1
        self._layout_card()

    def _layout_card(self) -> None:
        parent = self.parentWidget()
        width = parent.width() if parent else qtheme.METRICS["dialog_max_width"]
        card_width = max(qtheme.METRICS["dialog_min_width"], min(qtheme.METRICS["dialog_max_width"], width - 96))
        self._card.setFixedWidth(card_width)
        self.text_label.setMinimumWidth(0)
        self._card.adjustSize()
        self._reposition()

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.setGeometry(parent.rect())
        hint = self._card.sizeHint()
        x = (self.width() - hint.width()) // 2
        y = (self.height() - hint.height()) // 2
        self._card.setGeometry(x, y, hint.width(), hint.height())
        self._card.raise_()

    # ---------- 运行 ----------

    def _run(self) -> bool:
        self._result = False
        trigger = QApplication.focusWidget()
        keyboard = bool(getattr(trigger, "_focus_visible", False))
        self._reposition()
        effect = self._opacity_effect()
        if effect is not None and motion_enabled():
            effect.setOpacity(0.0)
            self.show()
            self._card.show()
            self.raise_()
            self._animate_opacity(0.0, 1.0, qtheme.DURATION["dialog"])
        else:
            if effect is not None:
                effect.setOpacity(1.0)
            self.show()
            self._card.show()
            self.raise_()
        self.grabKeyboard()
        self.setFocus(Qt.PopupFocusReason)
        self._focus_index = 0
        confirm = self.confirm_button()
        if confirm is not None:
            confirm.setFocus(Qt.TabFocusReason)
        self._loop = QEventLoop(self)
        try:
            self._loop.exec()
        finally:
            self._closing = True
            if motion_enabled() and self.isVisible():
                self._animate_opacity(1.0, 0.0, qtheme.DURATION["long"], wait=True)
            self.releaseKeyboard()
            self._loop = None
            self._card.hide()
            self.hide()
            self._closing = False
            self._restore_focus(trigger, keyboard)
        return self._result

    def _opacity_effect(self) -> QGraphicsOpacityEffect | None:
        effect = self.graphicsEffect()
        if effect is not None and not isinstance(effect, QGraphicsOpacityEffect):
            return None
        if effect is None:
            effect = QGraphicsOpacityEffect(self)
            effect.setOpacity(1.0)
            self.setGraphicsEffect(effect)
        return effect

    def _animate_opacity(self, start: float, end: float, duration: int, wait: bool = False) -> None:
        effect = self._opacity_effect()
        if effect is None:
            return
        if self._opacity_anim is not None:
            self._opacity_anim.stop()
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setStartValue(start)
        animation.setEndValue(end)
        animation.setDuration(duration)
        animation.setEasingCurve(QEasingCurve.OutCubic)
        self._opacity_anim = animation
        if not wait:
            animation.start()
            return
        loop = QEventLoop(self)
        animation.finished.connect(loop.quit)
        animation.start()
        QTimer.singleShot(duration + 80, loop.quit)
        loop.exec()
        self._opacity_anim = None

    def _restore_focus(self, trigger, keyboard: bool) -> None:
        if trigger is not None:
            try:
                if trigger.isVisible():
                    trigger.setFocus(Qt.TabFocusReason if keyboard else Qt.MouseFocusReason)
                    return
            except RuntimeError:
                pass
        parent = self.parentWidget()
        if parent is not None:
            parent.setFocus()

    def _finish(self, value: bool) -> None:
        if self._closing:
            return
        self._result = bool(value)
        if self._loop is not None:
            self._loop.quit()

    # ---------- 事件 ----------

    def eventFilter(self, obj, event) -> bool:
        if obj is self.parentWidget() and event.type() == QEvent.Resize and self.is_open():
            self._reposition()
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key_Escape:
            self._finish(False if self._cancel_index >= 0 else True)
            return
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._finish(True)
            return
        if key == Qt.Key_Tab:
            self._cycle_focus(+1 if not (event.modifiers() & Qt.ShiftModifier) else -1)
            return
        super().keyPressEvent(event)

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: N802
        """对话框内的 Tab 只在按钮之间轮换，不跑到窗口其他控件上。"""
        if self._loop is None:
            return False
        self._cycle_focus(1 if next else -1)
        return True

    def _cycle_focus(self, step: int) -> None:
        order = [button for button in self._buttons if button.isEnabled()]
        if not order:
            return
        self._focus_index = (self._focus_index + step) % len(order)
        order[self._focus_index].setFocus(Qt.TabFocusReason)

    def focus_index(self) -> int:
        return self._focus_index

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        scrim = QColor(self._palette["scrim"])
        scrim.setAlphaF(0.32)
        painter.fillRect(self.rect(), scrim)
        painter.end()


# ---------------------------------------------------------------- 表格行委托


class TrackDelegate(QStyledItemDelegate):
    """48dp 单行委托：所有单元格自绘，不产生任何子控件。"""

    PADDING = 16

    def __init__(self, palette: dict[str, str], parent=None, surface_role: str = "surface"):
        super().__init__(parent)
        self.map = palette
        self.surface_role = surface_role
        self.base_color = palette[surface_role]
        self.hover_row = -1

    def set_palette(self, palette: dict[str, str], surface_role: str | None = None) -> None:
        self.map = palette
        if surface_role is not None:
            self.surface_role = surface_role
        self.base_color = palette[self.surface_role]

    # ---------- 尺寸 ----------

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(option.rect.width() if option.rect.width() > 0 else 120, ROW_HEIGHT)

    def checkbox_rect(self, rect: QRectF) -> QRectF:
        size = 18.0
        return QRectF(rect.center().x() - size / 2, rect.center().y() - size / 2, size, size)

    # ---------- 绘制 ----------

    def paint(self, painter: QPainter, option, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(option.rect)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        row = index.row()
        column = index.column()

        base = self.base_color
        if selected:
            background = _state(base, self.map["primary"], 0.12)
        elif row == self.hover_row:
            background = _state(base, self.map["on_surface"], qtheme.STATE["hover"])
        else:
            background = base
        painter.fillRect(option.rect, QColor(background))

        if column == COL_SELECT:
            checked = index.data(Qt.CheckStateRole) == Qt.Checked
            paint_check(
                painter,
                self.checkbox_rect(rect),
                checked,
                self.map,
                hovered=row == self.hover_row,
                enabled=enabled,
            )
            painter.restore()
            return

        text = str(index.data(Qt.DisplayRole) or "")
        primary = self.map["primary"]
        variant = self.map["on_surface_variant"]
        color = self.map["on_surface"]
        step = "body_medium"
        pad = self.PADDING

        if column == COL_NAME:
            color = self.map["on_surface"]
        elif column == COL_ARTIST:
            color = variant
        elif column == COL_ALBUM:
            # 专辑名可编辑，但不是链接：正文色 + 行尾编辑提示
            color = self.map["on_surface"] if text else variant
        elif column == COL_TARGET:
            color = variant
        elif column == COL_NOTE:
            color = self.map["error"] if text else variant
            step = "body_small"

        if not enabled:
            color = _state(color, background, qtheme.STATE["disabled_content"])

        painter.setFont(ui_font(step))
        metrics = QFontMetricsF(ui_font(step))
        text_rect = rect.adjusted(pad, 0, -pad, 0)
        if column == COL_TARGET and text:
            icon_rect = QRectF(text_rect.left(), rect.center().y() - 8, 16, 16)
            qicons.paint(painter, "folder_open", icon_rect, color)
            text_rect.setLeft(icon_rect.right() + 6)
        hint_width = 0.0
        if column == COL_ALBUM:
            # 行尾常驻编辑提示：14dp 图标，悬停时加深
            hint_width = 14.0 + 8.0
            text_rect.setRight(text_rect.right() - hint_width)
        elided = metrics.elidedText(text, Qt.ElideRight, max(8.0, text_rect.width()))
        painter.setPen(QColor(color))
        painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter, elided)

        if column == COL_ALBUM:
            hint_color = self.map["on_surface_variant"]
            if row == self.hover_row and enabled:
                hint_color = self.map["on_surface"]
            hint = QRectF(
                rect.right() - pad - 14.0,
                rect.center().y() - 7.0,
                14.0,
                14.0,
            )
            qicons.paint(painter, "edit", hint, hint_color)
        painter.restore()

    # ---------- 交互 ----------

    def editorEvent(self, event, model, option, index) -> bool:  # noqa: N802
        if index.column() == COL_SELECT and event.type() == QEvent.MouseButtonRelease:
            if self.checkbox_rect(QRectF(option.rect)).adjusted(-8, -8, 8, 8).contains(event.position()):
                checked = index.data(Qt.CheckStateRole) == Qt.Checked
                model.setData(index, Qt.Unchecked if checked else Qt.Checked, Qt.CheckStateRole)
                return True
        return super().editorEvent(event, model, option, index)

    def createEditor(self, parent, option, index):  # noqa: N802
        if index.column() != COL_ALBUM:
            return None
        editor = QLineEdit(parent)
        editor.setObjectName("delegateEditor")
        editor.setFrame(False)
        editor.setFont(ui_font("body_medium"))
        editor.setPlaceholderText("留空＝不归入专辑")
        return editor

    def updateEditorGeometry(self, parent, option, index) -> None:  # noqa: N802
        parent.setGeometry(option.rect.adjusted(2, 9, -2, -9))

    def setEditorData(self, editor, index) -> None:  # noqa: N802
        editor.setText(str(index.data(Qt.EditRole) or ""))
        editor.selectAll()

    def setModelData(self, editor, model, index) -> None:  # noqa: N802
        model.setData(index, editor.text().strip(), Qt.EditRole)
        model.setData(index, editor.text().strip(), Qt.DisplayRole)


class FocusRingOverlay(QWidget):
    """覆盖在控件之上的焦点环。

    表格这类控件的子控件（视口）会把父级 `paintEvent` 画的环盖住，所以环单独
    做成一个透明、不吃鼠标的覆盖层，尺寸跟随宿主，画在最后一个（设计 D5）。
    """

    def __init__(self, host: QWidget, palette: dict[str, str], shape: str = "medium"):
        super().__init__(host)
        self._palette = palette
        self._shape = shape
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.hide()

    def set_palette(self, palette: dict[str, str]) -> None:
        self._palette = palette
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = float(qtheme.METRICS["focus_ring"])
        radius = qtheme.radius(qtheme.SHAPES[self._shape], self.height())
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(self._palette["primary"]), width))
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(width / 2, width / 2, -width / 2, -width / 2), radius, radius
        )
        painter.end()


class TrackTable(QTableView):
    """结果表：48dp 行、无网格竖线、列宽按视口比例算一次并保持稳定。"""

    select_all_toggled = Signal(bool)
    context_action = Signal(str, int)  # (动作 id, 行号)

    SELECT_WIDTH = 64
    RATIOS = {COL_NAME: 0.26, COL_ARTIST: 0.13, COL_ALBUM: 0.21, COL_TARGET: 0.21, COL_NOTE: 0.19}

    def __init__(
        self,
        palette: dict[str, str],
        parent: QWidget | None = None,
        surface_role: str = "surface_container_lowest",
    ):
        super().__init__(parent)
        self.surface_role = surface_role
        self.delegate_ = TrackDelegate(palette, self, surface_role=surface_role)
        self.setItemDelegate(self.delegate_)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setFrameShape(QFrame.NoFrame)
        self.setAlternatingRowColors(False)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(
            QAbstractItemView.DoubleClicked
            | QAbstractItemView.EditKeyPressed
            | QAbstractItemView.AnyKeyPressed
        )
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setFixedHeight(HEADER_HEIGHT)
        header.setStretchLastSection(False)
        header.setSectionsClickable(False)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for column in range(len(COLUMNS)):
            header.setSectionResizeMode(column, QHeaderView.Fixed)
            self.setColumnWidth(column, self._column_width(column, 1000))
        # 全选框在表头首列，与行首勾选框同轴。
        # 首列不画列名（模型会让出 DisplayRole），否则 18dp 的勾选框会压在字上。
        self._header_widgets: dict[int, QWidget] = {}
        self._header_tools: dict[int, str] = {}
        self.select_all = M3CheckBox("")
        self.select_all.setFixedSize(self.SELECT_WIDTH, HEADER_HEIGHT)
        self.select_all.setAccessibleName("全选")
        self.select_all.setToolTip("全选 / 全不选")
        self.select_all.toggled.connect(self._on_select_all_toggled)
        self.set_header_widget(COL_SELECT, self.select_all, tooltip=COLUMNS[COL_SELECT])
        self.entered.connect(self._on_entered)
        self.viewport().installEventFilter(self)
        # 焦点环画在覆盖层里：视口是子控件，父级 paintEvent 画的环会被它盖住
        self._focused = False
        self._focus_visible = True
        self.ring = FocusRingOverlay(self, palette, shape="medium")
        _LIVE_WIDGETS.add(self)  # 主题切换时由登记表统一重刷（设计 D2）

    def set_palette(self, palette: dict[str, str], surface_role: str | None = None) -> None:
        self.delegate_.set_palette(palette, surface_role if surface_role is not None else self.surface_role)
        self.ring.set_palette(palette)
        self.viewport().update()

    def _column_width(self, column: int, available: int) -> int:
        if column == COL_SELECT:
            return self.SELECT_WIDTH
        return max(72, int(available * self.RATIOS.get(column, 0.15)))

    def setModel(self, model) -> None:  # noqa: N802
        super().setModel(model)
        self.resize_columns()
        self._apply_header_slots()

    # ---------- 表头挂件 ----------

    def set_header_widget(
        self, column: int, widget: QWidget, tooltip: str | None = None
    ) -> QWidget:
        """把一个控件挂到表头某一列，并由模型让出这一列的列名（设计 D7）。

        不用 ``setIndexWidget``：模型为空时它拿到的是无效索引，挂不上去。
        直接以表头为父控件摆位，列宽固定、没有横向滚动，位置就稳定。

        列名不丢，而是搬到 ``Qt.ToolTipRole`` 上：全选框占满 64dp 首列，
        画不出文字，但悬停仍能看到“移动”。
        """
        column = int(column)
        widget.setParent(self.horizontalHeader())
        self._header_widgets[column] = widget
        if tooltip is not None:
            self._header_tools[column] = str(tooltip)
        self._place_header_widgets()
        widget.show()
        self._apply_header_slots()
        return widget

    def header_widget(self, column: int) -> QWidget | None:
        return self._header_widgets.get(int(column))

    def _apply_header_slots(self) -> None:
        model = self.model()
        if model is None or not hasattr(model, "set_header_slot"):
            return
        for column, tooltip in self._header_tools.items():
            model.set_header_slot(column, tooltip)

    def _place_header_widgets(self) -> None:
        header = self.horizontalHeader()
        for column, widget in self._header_widgets.items():
            left = header.sectionViewportPosition(column)
            widget.setGeometry(left, 0, header.sectionSize(column), HEADER_HEIGHT)

    def select_all_widget(self) -> M3CheckBox:
        return self.select_all

    def set_select_all(self, checked: bool, enabled: bool = True) -> None:
        """回填表头全选框状态；不触发 ``select_all_toggled``。"""
        self.select_all.setEnabled(bool(enabled))
        self.select_all.setChecked(bool(checked))

    def _on_select_all_toggled(self, checked: bool) -> None:
        self.select_all_toggled.emit(bool(checked))

    # ---------- 焦点指示 ----------

    def focusInEvent(self, event) -> None:  # noqa: N802
        self._focused = True
        self._focus_visible = focus_is_visible(event.reason())
        self._sync_focus_ring()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # noqa: N802
        self._focused = False
        self._sync_focus_ring()
        super().focusOutEvent(event)

    def _sync_focus_ring(self) -> None:
        visible = self._focused and getattr(self, "_focus_visible", True)
        self.ring.setGeometry(self.rect())
        self.ring.setVisible(visible)
        if visible:
            self.ring.raise_()
            self.ring.update()

    def focus_ring_visible(self) -> bool:
        return self._focused and getattr(self, "_focus_visible", True)

    def decor_rects(self) -> dict[str, QRectF]:
        """自申报：覆盖层画的那圈焦点环（设计 D7）。"""
        return {"focus": QRectF(self.rect())}

    def resize_columns(self) -> None:
        # 固定按控件宽度算（预留竖向滚动条），列宽不随数据多少变化
        available = max(400, self.width() - self.SELECT_WIDTH - 12)
        self.setColumnWidth(COL_SELECT, self.SELECT_WIDTH)
        for column in self.RATIOS:
            self.setColumnWidth(column, self._column_width(column, available))
        self._place_header_widgets()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.resize_columns()
        self._sync_focus_ring()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.resize_columns()
        self._sync_focus_ring()

    # ---------- 右键菜单 ----------

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        index = self.indexAt(event.pos())
        if not index.isValid():
            index = self.currentIndex()
        if index.isValid():
            self._open_row_menu(index)
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key_Menu or (
            event.key() == Qt.Key_F10 and event.modifiers() & Qt.ShiftModifier
        ):
            index = self.currentIndex()
            if index.isValid():
                self._open_row_menu(index)
                return
        super().keyPressEvent(event)

    def row_menu_actions(self, index) -> list[tuple[str, str, bool]]:
        """该行可用的右键动作 (id, 文案, 是否可用)，供菜单与自检共用。"""
        if not index.isValid():
            return []
        item = self.model().data(index, Qt.UserRole)
        if item is None:
            return []
        return [
            ("toggle", "取消勾选这一行" if item.enabled else "勾选这一行", True),
            ("copy_name", "复制文件名", True),
            ("copy_path", "复制文件完整路径", True),
            ("copy_target", "复制目标路径", item.target_dir is not None),
            ("open_folder", "打开所在文件夹", True),
        ]

    def _open_row_menu(self, index) -> None:
        actions = self.row_menu_actions(index)
        if not actions:
            return
        self.setCurrentIndex(index)
        menu = M3Menu(self)
        menu.set_palette(self.delegate_.map)
        chosen: dict = {}
        for action_id, label, enabled in actions:
            action = menu.addAction(label)
            action.setEnabled(enabled)
            chosen[action] = action_id
        anchor = self.viewport().mapToGlobal(self.visualRect(index).center())
        picked = menu.exec(anchor)
        if picked is not None and picked in chosen:
            self.context_action.emit(chosen[picked], index.row())

    def _on_entered(self, index) -> None:
        if index.row() != self.delegate_.hover_row:
            self.delegate_.hover_row = index.row()
            self.viewport().update()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.viewport() and event.type() == QEvent.Leave:
            if self.delegate_.hover_row != -1:
                self.delegate_.hover_row = -1
                self.viewport().update()
        return super().eventFilter(obj, event)
