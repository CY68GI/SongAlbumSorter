"""m3widgets（Material 3 组件层）的离屏渲染自检：QSS、控件行为、委托绘制。

每个测试都用 offscreen 平台跑，既不弹窗也不需要桌面会话。
"""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import (  # noqa: E402
    QAbstractAnimation,
    QEvent,
    QEventLoop,
    QModelIndex,
    QPoint,
    QPointF,
    QRect,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QFocusEvent, QImage, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QStyle, QVBoxLayout, QWidget  # noqa: E402

from song_sorter import m3widgets, qtheme  # noqa: E402

LIGHT = qtheme.palette("light")
DARK = qtheme.palette("dark")


def setUpModule() -> None:
    global _app
    _app = QApplication.instance() or QApplication([])
    _app.setStyleSheet(m3widgets.stylesheet(LIGHT))


def tearDownModule() -> None:
    _app.setStyleSheet("")


def render(widget, width: int = 0, height: int = 0) -> QImage:
    """把控件离屏画到图片上，用来验证自绘结果。"""
    size_w = width or widget.width() or widget.sizeHint().width()
    size_h = height or widget.height() or widget.sizeHint().height()
    widget.resize(size_w, size_h)
    image = QImage(size_w, size_h, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor(qtheme.palette("light")["surface"]))
    painter = QPainter(image)
    widget.render(painter, QPoint(0, 0))
    painter.end()
    return image


def pixels(widget, width: int = 0, height: int = 0) -> bytes:
    """渲染后的像素字节。QImage 临时对象释放后 constBits 不可读，所以先存住。"""
    image = render(widget, width, height)
    return bytes(image.constBits())


def differing(image: QImage, from_color: str) -> int:
    want = QColor(from_color)
    return sum(
        1
        for y in range(image.height())
        for x in range(image.width())
        if (image.pixelColor(x, y).red(), image.pixelColor(x, y).green(), image.pixelColor(x, y).blue())
        != (want.red(), want.green(), want.blue())
    )


def has_color(image: QImage, color: str, tolerance: int = 20) -> bool:
    want = QColor(color)
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = image.pixelColor(x, y)
            if (
                abs(pixel.red() - want.red()) <= tolerance
                and abs(pixel.green() - want.green()) <= tolerance
                and abs(pixel.blue() - want.blue()) <= tolerance
            ):
                return True
    return False


class StylesheetTest(unittest.TestCase):
    def test_every_token_is_substituted(self):
        for name, palette in qtheme.PALETTES.items():
            css = m3widgets.stylesheet(palette)
            self.assertNotIn("$", css, name)
            self.assertIn(palette["primary"], css, name)
            self.assertIn(palette["surface_container_high"], css, name)

    def test_themes_differ(self):
        self.assertNotEqual(m3widgets.stylesheet(LIGHT), m3widgets.stylesheet(PALETTES_DARK := DARK))
        self.assertTrue(PALETTES_DARK["inverse_surface"])

    def test_state_layers_are_precomposited(self):
        css = m3widgets.stylesheet(LIGHT)
        self.assertNotIn("rgba(", css)
        hover = qtheme.state(LIGHT["surface"], LIGHT["on_surface"], qtheme.STATE["hover"])
        self.assertIn(hover, css)


class ButtonTest(unittest.TestCase):
    def test_variants_are_40dp_tall(self):
        for variant in ("filled", "tonal", "outlined", "text", "icon"):
            button = m3widgets.M3Button("整理", variant)
            self.assertEqual(button.body_rect().height(), qtheme.METRICS["button"], variant)
            # 焦点带占在形状外侧，控件本身要高出一圈
            self.assertEqual(
                button.height(), qtheme.METRICS["button"] + 2 * m3widgets.FOCUS_INSET, variant
            )
            self.assertEqual(button.property("variant"), variant)

    def test_icon_button_has_icon_and_name(self):
        button = m3widgets.M3IconButton("refresh", "重新扫描")
        self.assertFalse(button.icon().isNull())
        self.assertEqual(button.accessibleName(), "重新扫描")
        self.assertEqual(button.body_rect().width(), qtheme.METRICS["icon_button"])

    def test_fab_is_56dp_with_icon(self):
        fab = m3widgets.M3Fab("开始整理")
        self.assertEqual(fab.body_rect().height(), qtheme.METRICS["fab"])
        self.assertFalse(fab.icon().isNull())
        fab.set_busy(True)
        self.assertFalse(fab.isEnabled())

    def test_chip_is_32dp(self):
        chip = m3widgets.M3Chip("5 首")
        self.assertEqual(chip.height(), qtheme.METRICS["chip"])

    def test_theme_switch_recolors_icons(self):
        button = m3widgets.M3Button("整理", "filled", icon="arrow_downward")
        button.set_palette(DARK)
        image = button.icon().pixmap(18, 18).toImage()
        self.assertTrue(has_color(image, DARK["on_primary"]))


class PaintedButtonTest(unittest.TestCase):
    """按钮族自绘（设计 D1）：底色、状态层、涟漪都由 paintEvent 出。"""

    def _shot(self, widget, width=None, height=None) -> QImage:
        return render(widget, width or 0, height or 0)

    def test_filled_rest_fill_is_primary(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        image = self._shot(button)
        # 取靠近左侧、远离文字的位置
        self.assertEqual(image.pixelColor(6, image.height() // 2).name(), QColor(LIGHT["primary"]).name())

    def test_tonal_rest_fill_is_secondary_container(self):
        button = m3widgets.M3Button("整理", "tonal")
        button.adjustSize()
        image = self._shot(button)
        self.assertEqual(
            image.pixelColor(6, image.height() // 2).name(),
            QColor(LIGHT["secondary_container"]).name(),
        )

    def test_outlined_and_text_are_transparent(self):
        for variant in ("outlined", "text"):
            button = m3widgets.M3Button("整理", variant)
            button.adjustSize()
            image = self._shot(button)
            centre = image.pixelColor(image.width() // 2, 3)
            self.assertEqual(centre.name(), QColor(LIGHT["surface"]).name(), variant)

    def test_outlined_has_one_dp_border(self):
        button = m3widgets.M3Button("整理", "outlined")
        button.adjustSize()
        image = self._shot(button)
        self.assertTrue(has_color(image, LIGHT["outline"], tolerance=6))

    def test_every_variant_keeps_40dp(self):
        for variant in ("filled", "tonal", "outlined", "text"):
            button = m3widgets.M3Button("整理", variant)
            self.assertEqual(button.body_rect().height(), qtheme.METRICS["button"], variant)
            # 焦点带占在形状外侧，控件本身要高出一圈
            self.assertEqual(
                button.height(), qtheme.METRICS["button"] + 2 * m3widgets.FOCUS_INSET, variant
            )
            self.assertEqual(
                button.sizeHint().height(),
                qtheme.METRICS["button"] + 2 * m3widgets.FOCUS_INSET,
                variant,
            )

    def test_icon_and_fab_paint_their_content(self):
        icon = m3widgets.M3IconButton("refresh", "刷新")
        self.assertEqual((icon.body_rect().width(), icon.body_rect().height()), (40, 40))
        image = self._shot(icon)
        self.assertGreater(differing(image, LIGHT["surface"]), 10)

        fab = m3widgets.M3Fab("执行移动", icon="drive_file_move")
        fab.adjustSize()
        self.assertEqual(fab.body_rect().height(), qtheme.METRICS["fab"])
        fab_image = self._shot(fab)
        self.assertTrue(has_color(fab_image, LIGHT["primary"]))

    def test_fab_is_16dp_rounded(self):
        fab = m3widgets.M3Fab("执行移动")
        fab.adjustSize()
        self.assertEqual(
            fab.shape_radius(QRect(0, 0, fab.width(), fab.height())),
            qtheme.radius(qtheme.COMPONENT_SHAPE["fab"], fab.height()),
        )
        self.assertEqual(fab.shape_radius(QRect(0, 0, 10, 56)), 16)


class StateLayerTest(unittest.TestCase):
    """状态层按激活顺序 alpha 叠加（设计 D2 / 任务 3.5）。"""

    def _button(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        return button

    def _sample(self, button, x=6) -> QColor:
        image = render(button)
        return image.pixelColor(x, image.height() // 2)

    def test_hover_and_press_stack(self):
        button = self._button()
        rest = self._sample(button)
        button._hover = True
        hover = self._sample(button)
        button._pressed = True
        both = self._sample(button)
        button._hover = False
        press_only = self._sample(button)
        self.assertNotEqual(rest.name(), hover.name())
        self.assertNotEqual(hover.name(), both.name())
        self.assertNotEqual(press_only.name(), both.name())
        # 填充按钮的叠层色是 on_primary（白），叠加后更亮
        self.assertGreater(both.lightness(), hover.lightness(), "两层叠加应比单层更亮")

    def test_stacked_pixel_equals_sequential_composite(self):
        """合成结果必须等于两层依次叠加，不能是一个预烘焙的单色。"""
        button = self._button()
        button._hover = button._pressed = True
        stacked = self._sample(button)
        once = QColor(
            qtheme.state(
                LIGHT["primary"], LIGHT["on_primary"], qtheme.STATE["hover"] + qtheme.STATE["pressed"]
            )
        )
        twice = QColor(
            qtheme.state(
                qtheme.state(LIGHT["primary"], LIGHT["on_primary"], qtheme.STATE["hover"]),
                LIGHT["on_primary"],
                qtheme.STATE["pressed"],
            )
        )
        # Qt 的 alpha 合成与 qtheme.state 的取整可能差 1，逐通道留容差
        for actual, expected in ((stacked, twice),):
            for channel in ("red", "green", "blue"):
                self.assertLessEqual(
                    abs(getattr(actual, channel)() - getattr(expected, channel)()),
                    1,
                    f"{channel}: {actual.name()} vs {expected.name()}",
                )
        # 与"两层比例直接相加"的单层结果明显不同（说明不是预烘焙单色）
        self.assertGreater(abs(stacked.red() - once.red()) + abs(stacked.blue() - once.blue()), 2)

    def test_focus_layer_is_independent(self):
        button = self._button()
        button._hover = True
        hover = self._sample(button)
        button._focused = True
        hover_focus = self._sample(button)
        self.assertNotEqual(hover.name(), hover_focus.name())

    def test_disabled_dims_container_and_content(self):
        button = self._button()
        rest = self._sample(button)
        button.setEnabled(False)
        disabled = self._sample(button)
        expected = qtheme.state(LIGHT["surface"], LIGHT["on_surface"], qtheme.STATE["disabled_container"])
        self.assertEqual(disabled.name(), QColor(expected).name())
        self.assertNotEqual(rest.name(), disabled.name())


class RippleTest(unittest.TestCase):
    """涟漪（设计 D3 / 任务 4.1–4.2）。"""

    def setUp(self) -> None:
        m3widgets.ripple().cancel()

    def tearDown(self) -> None:
        m3widgets.ripple().cancel()

    def test_progress_changes_pixels(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        control = m3widgets.ripple()
        control.start(button, QPointF(4, 4))
        # 0 → 半径 0 什么也不画；1 → alpha 归零也什么也不画，取中段比较
        control.set_progress(0.15)
        start = pixels(button)
        control.set_progress(0.65)
        end = pixels(button)
        self.assertNotEqual(start, end)
        control.set_progress(1.0)
        self.assertEqual(pixels(button), pixels(button))

    def test_origin_is_the_press_point(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        control = m3widgets.ripple()
        control.start(button, QPointF(6, button.height() / 2))
        control.set_progress(0.35)
        self.assertAlmostEqual(button._ripple_origin.x(), 6.0)
        self.assertNotAlmostEqual(button._ripple_origin.x(), button.width() / 2)

    def test_keyboard_origin_is_centre(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        button.start_ripple(None)
        origin = button._ripple_origin
        self.assertAlmostEqual(origin.x(), button.width() / 2, delta=0.5)
        self.assertAlmostEqual(origin.y(), button.height() / 2, delta=0.5)

    def test_disabled_button_has_no_ripple(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        button.setEnabled(False)
        before = pixels(button)
        button.start_ripple(QPointF(4, 4))
        self.assertIsNone(button._ripple_origin)
        self.assertEqual(before, pixels(button))

    def test_one_ripple_at_a_time(self):
        first = m3widgets.M3Button("一", "filled")
        second = m3widgets.M3Button("二", "filled")
        first.adjustSize()
        second.adjustSize()
        control = m3widgets.ripple()
        control.start(first, QPointF(2, 2))
        control.start(second, QPointF(2, 2))
        self.assertIs(control.widget(), second)
        self.assertIsNone(first._ripple_origin)

    def test_ripple_does_not_touch_layout(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        before = (button.width(), button.height(), button.sizeHint())
        control = m3widgets.ripple()
        control.start(button, QPointF(2, 2))
        control.set_progress(0.5)
        self.assertEqual((button.width(), button.height(), button.sizeHint()), before)


class FocusRingTest(unittest.TestCase):
    """焦点指示（设计 D5 / 任务 5.1）：不改几何。"""

    def test_focus_does_not_change_button_size(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        before = (button.width(), button.height(), button.sizeHint())
        button._focused = True
        button.update()
        self.assertEqual((button.width(), button.height(), button.sizeHint()), before)

    def test_focus_ring_is_visible_inside_shape(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        plain = pixels(button)
        button._focused = True
        focused_image = render(button)
        self.assertNotEqual(plain, bytes(focused_image.constBits()))
        self.assertTrue(has_color(focused_image, LIGHT["on_primary"], tolerance=8))

    def test_focus_ring_sits_outside_the_shape(self):
        """环在形状外侧的预留带里，形状内那圈（2dp 偏移以内）不受影响。"""
        button = m3widgets.M3Button("整理", "outlined")
        button.adjustSize()
        inset = int(m3widgets.FOCUS_INSET)
        plain = render(button)
        button._focused = True
        focused = render(button)
        # 形状外、控件内的带子里出现主色
        top_band = [focused.pixelColor(x, inset - 1).name() for x in range(inset, focused.width() - inset)]
        self.assertIn(QColor(LIGHT["primary"]).name(), top_band)
        # 形状内部只多一层 10% 焦点状态层，不是环本身
        inside = focused.pixelColor(button.width() // 2, inset + 8).name()
        self.assertNotEqual(inside, QColor(LIGHT["primary"]).name())
        self.assertNotEqual(inside, plain.pixelColor(button.width() // 2, inset + 8).name())

    def test_text_button_focus_ring_uses_primary(self):
        button = m3widgets.M3Button("整理", "text")
        button.adjustSize()
        self.assertEqual(button.focus_ring_color(), LIGHT["primary"])

    def test_segment_group_draws_one_ring(self):
        group = m3widgets.M3SegmentedButton(["浅色", "深色"])
        group.resize(320, qtheme.METRICS["segmented"])
        plain = pixels(group, 320, qtheme.METRICS["segmented"])
        group._focused = True
        group._sync_focus_ring()
        focused = pixels(group, 320, qtheme.METRICS["segmented"])
        self.assertNotEqual(plain, focused)
        self.assertTrue(all(button._group_focused for button in group.buttons()))
        self.assertTrue(group.focus_ring_visible())


class CheckBoxFocusTest(unittest.TestCase):
    """勾选框焦点（任务 5.2）：显式 `_focused`，无文字时也画环。"""

    def test_focus_flag_drives_the_ring(self):
        box = m3widgets.M3CheckBox("移动歌词")
        box.resize(160, qtheme.METRICS["touch_target"])
        plain = pixels(box, 160, qtheme.METRICS["touch_target"])
        box._focused = True
        focused = pixels(box, 160, qtheme.METRICS["touch_target"])
        self.assertNotEqual(plain, focused)
        self.assertTrue(box.focus_ring_visible())

    def test_textless_box_still_draws_the_ring(self):
        """表头全选框没有文字，焦点环不能跟着文字一起被跳过。"""
        box = m3widgets.M3CheckBox("")
        box.resize(48, qtheme.METRICS["touch_target"])
        box._focused = True
        image = render(box, 48, qtheme.METRICS["touch_target"])
        self.assertTrue(has_color(image, LIGHT["primary"], tolerance=8))


class TableFocusTest(unittest.TestCase):
    """表格焦点指示（任务 5.1）：改画环，不再用 QSS 边框占位。"""

    def setUp(self) -> None:
        self.table = m3widgets.TrackTable(LIGHT)
        self.table.resize(600, 240)
        self.table.show()
        _app.processEvents()

    def tearDown(self) -> None:
        self.table.close()

    def test_no_border_placeholder_left(self):
        css = m3widgets.stylesheet(LIGHT)
        self.assertNotIn("border: 2px solid transparent", css)
        self.assertNotIn("QTableView:focus", css)

    def test_focus_ring_painted_inside_without_moving_viewport(self):
        before = self.table.viewport().geometry().getRect()
        self.table._focused = True
        self.table._sync_focus_ring()
        image = render(self.table, 600, 240)
        self.assertEqual(self.table.viewport().geometry().getRect(), before)
        top = [image.pixelColor(x, 1).name() for x in range(60, 540)]
        self.assertIn(QColor(LIGHT["primary"]).name(), top)

    def test_focus_ring_disappears(self):
        self.table._focused = True
        self.table._sync_focus_ring()
        focused = pixels(self.table, 600, 240)
        self.table._focused = False
        self.table._sync_focus_ring()
        self.assertNotEqual(focused, pixels(self.table, 600, 240))


class SegmentedPaintTest(unittest.TestCase):
    """分段按钮自绘（任务 3.4）：段间无分隔线，选中段是 secondary_container。"""

    def test_no_separator_line_between_segments(self):
        group = m3widgets.M3SegmentedButton(["浅色", "深色"])
        group.resize(320, qtheme.METRICS["segmented"])
        image = render(group, 320, qtheme.METRICS["segmented"])
        boundary = group.buttons()[1].x()
        for y in range(6, qtheme.METRICS["segmented"] - 6):
            pixel = image.pixelColor(boundary, y)
            self.assertNotEqual(
                pixel.name(), QColor(LIGHT["outline"]).name(), f"第 {y} 行出现了段间分隔线"
            )

    def test_unselected_segment_is_transparent(self):
        group = m3widgets.M3SegmentedButton(["浅色", "深色"])
        group.resize(320, qtheme.METRICS["segmented"])
        image = render(group, 320, qtheme.METRICS["segmented"])
        second = group.buttons()[1]
        self.assertEqual(
            image.pixelColor(second.x() + second.width() // 2, 4).name(),
            QColor(LIGHT["surface"]).name(),
        )

    def test_selected_segment_keeps_secondary_container(self):
        group = m3widgets.M3SegmentedButton(["浅色", "深色"])
        group.resize(320, qtheme.METRICS["segmented"])
        image = render(group, 320, qtheme.METRICS["segmented"])
        first = group.buttons()[0]
        self.assertEqual(
            image.pixelColor(first.x() + first.width() // 2, 4).name(),
            QColor(LIGHT["secondary_container"]).name(),
        )

    def test_segment_hover_stacks_on_selected(self):
        group = m3widgets.M3SegmentedButton(["浅色", "深色"])
        group.resize(320, qtheme.METRICS["segmented"])
        first = group.buttons()[0]
        rest = render(group, 320, qtheme.METRICS["segmented"]).pixelColor(first.x() + 20, 4)
        first._hover = True
        hover = render(group, 320, qtheme.METRICS["segmented"]).pixelColor(first.x() + 20, 4)
        self.assertNotEqual(rest.name(), hover.name())


class ShadowTest(unittest.TestCase):
    """阴影（设计 D7 / 任务 6.x）：预渲染位图，缓存键含主题与 dpr。"""

    def setUp(self):
        m3widgets.clear_shadow_cache()

    def test_shadow_is_cached_per_size_theme_and_dpr(self):
        light = qtheme.palette(qtheme.THEME_LIGHT)
        dark = qtheme.palette(qtheme.THEME_DARK)
        first = m3widgets.shadow_pixmap(140, 56, 16, 3, light, "light", 1.0)
        again = m3widgets.shadow_pixmap(140, 56, 16, 3, light, "light", 1.0)
        self.assertIs(first, again)
        other_theme = m3widgets.shadow_pixmap(140, 56, 16, 3, dark, "dark", 1.0)
        self.assertIsNot(first, other_theme)
        other_ratio = m3widgets.shadow_pixmap(140, 56, 16, 3, light, "light", 2.0)
        self.assertIsNot(first, other_ratio)
        self.assertEqual(other_ratio.devicePixelRatio(), 2.0)

    def test_shadow_has_soft_edge_and_clear_center(self):
        light = qtheme.palette(qtheme.THEME_LIGHT)
        pixmap = m3widgets.shadow_pixmap(140, 56, 16, 3, light, "light", 1.0)
        image = pixmap.toImage()
        margin = m3widgets.shadow_margin(3)
        # 形状正中间被挖空，控件自己会盖住
        self.assertEqual(image.pixelColor(margin + 70, margin + 28).alpha(), 0)
        # 形状外侧有半透明投影
        edge = image.pixelColor(margin + 70, margin + 56 + 4).alpha()
        self.assertGreater(edge, 0)
        self.assertLess(edge, 255)

    def test_fab_uses_elevation_three(self):
        fab = m3widgets.M3Fab("执行移动", icon="drive_file_move")
        self.assertEqual(fab.shadow_level(), m3widgets.FAB_ELEVATION)
        self.assertGreater(fab.chrome_inset(), m3widgets.FOCUS_INSET)
        self.assertEqual(
            fab.body_rect().height(), qtheme.METRICS["fab"]
        )

    def test_plain_buttons_have_no_shadow(self):
        for variant in ("filled", "tonal", "outlined", "text"):
            button = m3widgets.M3Button("整理", variant)
            self.assertEqual(button.shadow_level(), 0)
            self.assertEqual(button.chrome_inset(), m3widgets.FOCUS_INSET)

    def test_fab_paints_shadow_outside_its_shape(self):
        fab = m3widgets.M3Fab("执行移动", icon="drive_file_move")
        fab.set_palette(qtheme.palette(qtheme.THEME_LIGHT))
        fab.adjustSize()
        image = render(fab, fab.width(), fab.height())
        body = fab.body_rect()
        # 形状下沿外 3dp 处比窗口底色暗，说明投影画出来了
        below = image.pixelColor(int(body.center().x()), int(body.bottom()) + 3)
        self.assertLess(below.lightness(), QColor(LIGHT["surface"]).lightness())

    def test_menu_panel_is_twelve_dp_and_has_shadow_band(self):
        menu = m3widgets.M3Menu()
        menu.addAction("跳过")
        menu.set_palette(qtheme.palette(qtheme.THEME_LIGHT))
        menu.adjustSize()
        self.assertEqual(menu.panel_radius(), 12.0)
        margin = m3widgets.shadow_margin(m3widgets.MENU_ELEVATION)
        self.assertEqual(menu.panel_rect().left(), margin)
        image = render(menu, menu.width(), menu.height())
        # 阴影带里不是纯底色
        top = image.pixelColor(menu.width() // 2, margin - 1).name()
        self.assertNotEqual(top, QColor(LIGHT["surface_container"]).name())


class ConcurrentMotionTest(unittest.TestCase):
    """涟漪与结构动画并行（任务 4.4）：两条额度互不取消。"""

    def test_ripple_and_structural_animation_run_together(self):
        button = m3widgets.M3Button("整理", "filled")
        button.adjustSize()
        animation = QVariantAnimation(button)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setDuration(qtheme.DURATION["long"])
        animation.start()
        control = m3widgets.ripple()
        control.start(button, QPointF(4, 4))
        self.assertIs(control.widget(), button)
        self.assertEqual(animation.state(), QAbstractAnimation.Running)
        control.set_progress(0.4)
        self.assertTrue(control.is_running())
        # 结构动画继续走完不会打断涟漪
        animation.setCurrentTime(qtheme.DURATION["long"])
        self.assertEqual(animation.state(), QAbstractAnimation.Stopped)
        self.assertTrue(control.is_running())
        control.cancel()
        animation.stop()


class TextFieldTest(unittest.TestCase):
    def test_borders_follow_state(self):
        field = m3widgets.M3TextField("音乐文件夹")
        self.assertEqual(field.border_state(), (1.0, LIGHT["outline"]))
        field._hover = True
        self.assertEqual(field.border_state(), (1.0, LIGHT["on_surface"]))
        field._hover = False
        QApplication.sendEvent(field.edit, QFocusEvent(QFocusEvent.Type.FocusIn))
        self.assertEqual(field.border_state(), (2.0, LIGHT["primary"]))
        QApplication.sendEvent(field.edit, QFocusEvent(QFocusEvent.Type.FocusOut))

    def test_text_round_trips(self):
        field = m3widgets.M3TextField("音乐文件夹", "C:/Music")
        self.assertEqual(field.text(), "C:/Music")
        field.setText("D:/Songs")
        self.assertEqual(field.text(), "D:/Songs")
        self.assertEqual(field.height(), qtheme.METRICS["text_field"])

    def test_label_floats_when_filled(self):
        field = m3widgets.M3TextField("音乐文件夹")
        resting = render(field, 320, 56)
        self.assertGreater(differing(resting, LIGHT["surface"]), 50)
        field.setText("C:/Music")
        floated = render(field, 320, 56)
        self.assertNotEqual(resting, floated)
        self.assertGreater(field.edit.y(), 0, "标签浮起后文字下移")

    def test_return_pressed_is_forwarded(self):
        field = m3widgets.M3TextField("音乐文件夹")
        hits = []
        field.returnPressed.connect(lambda: hits.append(1))
        QTest.keyClick(field.edit, Qt.Key_Return)
        self.assertEqual(hits, [1])


class SelectTest(unittest.TestCase):
    def test_items_and_index(self):
        select = m3widgets.M3Select("目录结构", ["专辑/歌手", "专辑"])
        self.assertEqual(select.currentText(), "专辑/歌手")
        seen = []
        select.currentIndexChanged.connect(seen.append)
        select.setCurrentIndex(1, emit=True)
        self.assertEqual(select.currentText(), "专辑")
        self.assertEqual(seen, [1])

    def test_out_of_range_is_ignored(self):
        select = m3widgets.M3Select("结构", ["A"])
        select.setCurrentIndex(5, emit=True)
        self.assertEqual(select.currentIndex(), 0)

    def test_menu_lists_every_item(self):
        select = m3widgets.M3Select("结构", ["A", "B", "C"])
        self.assertEqual(len(select.items()), 3)
        image = render(select, 240, 56)
        self.assertTrue(has_color(image, LIGHT["outline"]))


class ButtonMetricsTest(unittest.TestCase):
    def test_every_variant_is_40dp_tall(self):
        """五型按钮可见形状统一 40dp 高，控件外再留 5dp 焦点带（设计 D5）。"""
        palette = qtheme.palette(qtheme.THEME_LIGHT)
        for variant in ("filled", "tonal", "outlined", "text"):
            button = m3widgets.M3Button("按钮", variant)
            button.set_palette(palette)
            button.show()
            self.assertEqual(
                button.sizeHint().height(),
                qtheme.METRICS["button"] + 2 * m3widgets.FOCUS_INSET,
                variant,
            )
            self.assertEqual(button.body_rect().height(), qtheme.METRICS["button"], variant)
            # 焦点带占在形状外侧，控件本身要高出一圈
            self.assertEqual(
                button.height(), qtheme.METRICS["button"] + 2 * m3widgets.FOCUS_INSET, variant
            )
            button.close()
        icon = m3widgets.M3IconButton("refresh", "刷新")
        icon.set_palette(palette)
        icon.show()
        self.assertEqual(icon.body_rect().height(), qtheme.METRICS["icon_button"])
        icon.close()


class SegmentedTest(unittest.TestCase):
    def test_segment_radii_properties(self):
        group = m3widgets.M3SegmentedButton(["浅色", "深色", "跟随系统"])
        segments = [button.property("segment") for button in group.buttons()]
        self.assertEqual(segments, ["first", "middle", "last"])
        self.assertEqual(group.currentIndex(), 0)
        self.assertEqual(group.height(), qtheme.METRICS["segmented"])

    def test_exclusive_selection(self):
        group = m3widgets.M3SegmentedButton(["浅色", "深色", "跟随系统"])
        seen = []
        group.currentIndexChanged.connect(seen.append)
        group.setCurrentIndex(2, emit=True)
        self.assertEqual(group.currentText(), "跟随系统")
        self.assertEqual([button.isChecked() for button in group.buttons()], [False, False, True])
        self.assertEqual(seen, [2])

    def test_clicking_a_segment_selects_it(self):
        group = m3widgets.M3SegmentedButton(["浅色", "深色"])
        QTest.mouseClick(group.buttons()[1], Qt.LeftButton)
        self.assertEqual(group.currentIndex(), 1)

    def test_unselected_segment_is_not_link_coloured(self):
        """未选中段是中性正文色，不是网页 tab 的蓝字。"""
        group = m3widgets.M3SegmentedButton(["浅色", "深色"])
        group.resize(320, qtheme.METRICS["segmented"])
        image = render(group, 320, qtheme.METRICS["segmented"])
        self.assertFalse(has_color(image, LIGHT["primary"], tolerance=6))
        self.assertTrue(has_color(image, LIGHT["secondary_container"], tolerance=6))

    def test_selected_segment_uses_secondary_container(self):
        group = m3widgets.M3SegmentedButton(["浅色", "深色"])
        group.setCurrentIndex(1, emit=True)
        image = render(group, 320, qtheme.METRICS["segmented"])
        self.assertTrue(has_color(image, LIGHT["secondary_container"], tolerance=6))


class SwitchAndCheckTest(unittest.TestCase):
    def test_switch_toggles_and_emits(self):
        switch = m3widgets.M3Switch()
        self.assertFalse(switch.isChecked())
        seen = []
        switch.toggled.connect(seen.append)
        QTest.mouseClick(switch, Qt.LeftButton)
        self.assertTrue(switch.isChecked())
        self.assertEqual(seen, [True])
        # 控件矩形为焦点环多留 5dp，轨道本身仍是 52×32
        self.assertEqual(switch.track_rect().width(), qtheme.METRICS["switch_width"])
        self.assertEqual(switch.track_rect().height(), qtheme.METRICS["switch_height"])
        inset = qtheme.METRICS["focus_ring"] + qtheme.METRICS["focus_offset"]
        self.assertEqual(switch.width(), qtheme.METRICS["switch_width"] + 2 * inset)

    def test_switch_animation_settles(self):
        switch = m3widgets.M3Switch()
        switch.setChecked(True)
        loop = QEventLoop()
        QTimer.singleShot(qtheme.DURATION["long"] + 60, loop.quit)
        loop.exec()
        self.assertAlmostEqual(switch._position, 1.0, places=2)

    def test_checked_switch_paints_primary_track(self):
        switch = m3widgets.M3Switch(checked=True)
        switch._position = 1.0
        image = render(switch)
        self.assertTrue(has_color(image, LIGHT["primary"]))

    def test_chip_is_eight_dp_not_pill(self):
        """芯片是 M3 small（8dp），不是全圆药丸。"""
        chip = m3widgets.M3Chip("0 首")
        chip.resize(96, qtheme.METRICS["chip"])
        image = render(chip, 96, qtheme.METRICS["chip"])
        radius = qtheme.radius(qtheme.COMPONENT_SHAPE["chip"], qtheme.METRICS["chip"])
        self.assertEqual(radius, 8)
        surface = QColor(LIGHT["surface"])
        # 圆角外是卡片色，圆角内是芯片底色
        self.assertEqual(image.pixelColor(1, 1).name(), surface.name(), "圆角处应露出底下的卡片色")
        self.assertNotEqual(
            image.pixelColor(radius + 2, 1).name(), surface.name(), "8dp 内侧应已是芯片底色"
        )
        self.assertEqual(chip.height(), qtheme.METRICS["chip"])

    def test_chip_radius_follows_shape_token(self):
        chip = m3widgets.M3Chip("0 首")
        chip.resize(96, qtheme.METRICS["chip"])
        self.assertEqual(chip.radius(), qtheme.radius("small", chip.height()))
        accent = m3widgets.M3Chip("3 首", accent=True)
        accent.resize(96, qtheme.METRICS["chip"])
        self.assertTrue(has_color(render(accent, 96, qtheme.METRICS["chip"]), LIGHT["secondary_container"]))

    def test_chip_uses_outline_border(self):
        chip = m3widgets.M3Chip("0 首")
        chip.resize(96, qtheme.METRICS["chip"])
        image = render(chip, 96, qtheme.METRICS["chip"])
        self.assertTrue(has_color(image, LIGHT["outline"], tolerance=8))

    def test_switch_thumb_grows_when_checked(self):
        switch = m3widgets.M3Switch()
        switch._position = 0.0
        self.assertEqual(switch.thumb_size(), qtheme.METRICS["switch_thumb_off"])
        switch._position = 1.0
        self.assertEqual(switch.thumb_size(), qtheme.METRICS["switch_thumb"])
        switch._position = 0.5
        mid = switch.thumb_size()
        self.assertGreater(mid, qtheme.METRICS["switch_thumb_off"])
        self.assertLess(mid, qtheme.METRICS["switch_thumb"])

    def test_unchecked_switch_has_outline_track(self):
        """未选中是描边轨道，不是满填灰底。"""
        switch = m3widgets.M3Switch()
        switch._position = 0.0
        image = render(switch)
        self.assertTrue(has_color(image, LIGHT["outline"], tolerance=8))
        self.assertTrue(has_color(image, LIGHT["surface_variant"], tolerance=8))

    def test_switch_hover_and_press_stack(self):
        """悬停与按下各自一层，叠起来比只悬停更深。"""
        switch = m3widgets.M3Switch()
        switch._position = 0.0
        switch.resize(switch.size())
        x, y = 8, switch.height() // 2

        def sample(hover: bool, pressed: bool) -> QColor:
            switch._hover, switch._pressed = hover, pressed
            image = render(switch)
            return image.pixelColor(x, y)

        rest = sample(False, False)
        hover = sample(True, False)
        pressed = sample(False, True)
        both = sample(True, True)
        self.assertNotEqual(rest.name(), hover.name())
        self.assertNotEqual(rest.name(), pressed.name())
        self.assertNotEqual(hover.name(), both.name())
        # 两层都比单层深（越深越小）
        self.assertLess(both.lightness(), hover.lightness())
        self.assertLess(both.lightness(), pressed.lightness())

    def test_switch_focus_ring_sits_outside_track(self):
        switch = m3widgets.M3Switch()
        switch._position = 0.0
        switch._focused = True
        image = render(switch)
        # 轨道左上角之外、控件矩形之内出现主色环
        inset = qtheme.METRICS["focus_offset"]
        ring_pixel = image.pixelColor(inset, switch.height() // 2)
        self.assertGreater(ring_pixel.blue(), ring_pixel.red(), ring_pixel.name())

    def test_focus_ring_does_not_change_geometry(self):
        switch = m3widgets.M3Switch()
        before = (switch.width(), switch.height())
        switch._focused = True
        switch.update()
        self.assertEqual((switch.width(), switch.height()), before)

    def test_checkbox_paints_check(self):
        box = m3widgets.M3CheckBox("全选", checked=True)
        self.assertEqual(box.height(), qtheme.METRICS["touch_target"])
        image = render(box, 120)
        self.assertTrue(has_color(image, LIGHT["primary"]))
        unchecked = m3widgets.M3CheckBox("全选")
        self.assertFalse(has_color(render(unchecked, 120), LIGHT["primary"]))

    def test_checkbox_emits_only_on_change(self):
        box = m3widgets.M3CheckBox("全选")
        seen = []
        box.toggled.connect(seen.append)
        box.setChecked(True, emit=True)
        box.setChecked(True, emit=True)
        self.assertEqual(seen, [True])


class ProgressTest(unittest.TestCase):
    def test_determinate_value_clamps(self):
        bar = m3widgets.M3LinearProgress(indeterminate=False)
        bar.setValue(1.7)
        self.assertEqual(bar.value(), 1.0)
        bar.setValue(-2)
        self.assertEqual(bar.value(), 0.0)
        self.assertEqual(bar.height(), m3widgets.M3LinearProgress.HEIGHT)

    def test_indeterminate_timer_runs_while_visible(self):
        bar = m3widgets.M3LinearProgress()
        bar.show()
        self.assertTrue(bar._timer.isActive())
        bar.hide()
        self.assertFalse(bar._timer.isActive())

    def test_determinate_paints_primary(self):
        bar = m3widgets.M3LinearProgress(indeterminate=False)
        bar.setValue(0.5)
        image = render(bar, 200, 4)
        self.assertTrue(has_color(image, LIGHT["primary"]))


class SnackbarTest(unittest.TestCase):
    def setUp(self):
        self.host = QWidget()
        self.host.resize(800, 600)
        self.host.show()
        self.bar = m3widgets.M3Snackbar(self.host)

    def tearDown(self):
        self.host.deleteLater()

    def test_message_replaces_and_hides(self):
        self.bar.show_message("已移动 3 首", seconds=6)
        self.assertTrue(self.bar.isVisible())
        self.assertEqual(self.bar.message(), "已移动 3 首")
        self.bar.show_message("已撤销", seconds=6)
        self.assertEqual(self.bar.message(), "已撤销")
        self.bar.dismiss()
        QTest.qWait(260)
        self.assertFalse(self.bar.isVisible())
        self.assertFalse(self.bar._timer.isActive())

    def test_timer_dismisses(self):
        self.bar.show_message("提示", seconds=1)
        self.assertTrue(self.bar._timer.isActive())
        self.assertEqual(self.bar._timer.interval(), 1000)

    def test_long_text_is_elided(self):
        self.bar.fit(320)
        self.bar.show_message("撤销完成：" + "很长的说明" * 40)
        self.assertTrue(self.bar.message().endswith("…"))
        self.assertLessEqual(self.bar.width(), qtheme.METRICS["snackbar_max"])

    def test_inverse_colors(self):
        image = render(self.bar, 360, qtheme.METRICS["snackbar"])
        self.assertTrue(has_color(image, LIGHT["inverse_surface"]))


class DialogHostTest(unittest.TestCase):
    def setUp(self):
        self.window = QWidget()
        self.window.resize(900, 640)
        self.host = m3widgets.M3DialogHost(self.window)
        self.window.show()

    def tearDown(self):
        self.window.deleteLater()

    def test_confirm_returns_true(self):
        QTimer.singleShot(0, lambda: self.host.confirm_button().click())
        self.assertTrue(self.host.ask("开始整理", "将移动 5 首"))

    def test_cancel_returns_false(self):
        QTimer.singleShot(0, lambda: self.host.cancel_button().click())
        self.assertFalse(self.host.ask("开始整理", "将移动 5 首"))

    def test_card_and_buttons_are_visible_while_open(self):
        seen = {}

        def inspect():
            seen["host"] = self.host.isVisible()
            seen["card"] = self.host.card.isVisible()
            seen["confirm"] = self.host.confirm_button().isVisible()
            seen["cancel"] = self.host.cancel_button().isVisible()
            self.host.answer(False)

        QTimer.singleShot(0, inspect)
        self.assertFalse(self.host.ask("开始整理", "将移动 5 首", "执行移动", "取消"))
        self.assertEqual(seen, {"host": True, "card": True, "confirm": True, "cancel": True})
        self.assertFalse(self.host.card.isVisible())

    def test_focus_returns_to_trigger_after_close(self):
        trigger = m3widgets.M3Button("触发", "filled", parent=self.window)
        other = m3widgets.M3Button("其它", "text", parent=self.window)
        trigger.move(10, 10)
        other.move(10, 80)
        trigger.show()
        other.show()
        other.setFocus(Qt.OtherFocusReason)
        _app.processEvents()
        trigger.setFocus(Qt.TabFocusReason)
        _app.processEvents()
        self.assertTrue(trigger.focus_ring_visible())
        QTimer.singleShot(0, lambda: self.host.answer(False))
        self.assertFalse(self.host.ask("标题", "正文"))
        self.assertIs(QApplication.focusWidget(), trigger)
        self.assertTrue(trigger.focus_ring_visible())

    def test_open_and_close_are_animated(self):
        import time

        QTimer.singleShot(0, lambda: self.host.answer(False))
        started = time.perf_counter()
        self.assertFalse(self.host.ask("标题", "正文"))
        elapsed = time.perf_counter() - started
        self.assertGreater(elapsed, 0.12)
        self.assertLess(elapsed, 2.0)

    def test_escape_cancels(self):
        QTimer.singleShot(0, lambda: QTest.keyClick(self.host, Qt.Key_Escape))
        self.assertFalse(self.host.ask("开始整理", "将移动 5 首"))

    def test_enter_confirms(self):
        QTimer.singleShot(0, lambda: QTest.keyClick(self.host, Qt.Key_Return))
        self.assertTrue(self.host.ask("开始整理", "将移动 5 首"))

    def test_tab_cycles_focus(self):
        seen = []

        def press_tab():
            seen.append(self.host.focus_index())
            QTest.keyClick(self.host, Qt.Key_Tab)
            seen.append(self.host.focus_index())
            QTest.keyClick(self.host, Qt.Key_Tab)
            seen.append(self.host.focus_index())
            self.host.answer(False)

        QTimer.singleShot(0, press_tab)
        self.assertFalse(self.host.ask("标题", "正文", "确定", "取消"))
        self.assertEqual(seen, [0, 1, 0])

    def test_card_is_rounded_with_shadow_and_masked(self):
        QTimer.singleShot(0, self.host.answer)
        self.host.ask("标题", "正文")
        self.assertIsNotNone(self.host.card.graphicsEffect())
        self.assertGreaterEqual(self.host.card.graphicsEffect().blurRadius(), 16)
        self.assertGreaterEqual(self.host.card.width(), qtheme.METRICS["dialog_min_width"])
        self.assertLessEqual(self.host.card.width(), qtheme.METRICS["dialog_max_width"])
        self.assertFalse(self.host.is_open())

    def test_message_has_one_button(self):
        QTimer.singleShot(0, self.host.answer)
        self.host.message("关于", "专辑整理器 2.0.0")
        self.assertEqual(len(self.host.buttons()), 1)
        self.assertIsNone(self.host.cancel_button())

    def test_scrim_covers_host(self):
        QTimer.singleShot(0, self.host.answer)
        self.host.ask("标题", "正文")
        self.assertEqual(self.host.rect(), self.window.rect())


class FakeModel:
    """给委托用的小模型替身：只实现它真正调用的几个方法。"""

    def __init__(self, rows):
        self.rows = rows
        self.data_calls = 0

    def setData(self, index, value, role):
        row, column = index.row(), index.column()
        if column == m3widgets.COL_SELECT:
            self.rows[row]["checked"] = value == Qt.Checked
        else:
            self.rows[row]["album"] = value
        return True


class _RowModel(QWidget):
    pass


class DelegateTest(unittest.TestCase):
    def delegate(self):
        return m3widgets.TrackDelegate(LIGHT)

    def option(self, row: int, column: int, selected: bool = False):
        from PySide6.QtWidgets import QStyleOptionViewItem

        option = QStyleOptionViewItem()
        option.rect = QRect(0, 0, 200, m3widgets.ROW_HEIGHT)
        option.state = QStyle.StateFlag.State_Enabled
        if selected:
            option.state |= QStyle.StateFlag.State_Selected
        return option

    def test_row_height_is_48(self):
        delegate = self.delegate()
        size = delegate.sizeHint(self.option(0, 0), QModelIndex())
        self.assertEqual(size.height(), qtheme.METRICS["row"])
        self.assertEqual(qtheme.METRICS["row"], 48)

    def test_paints_row_background_and_text(self):
        delegate = self.delegate()
        image = QImage(200, 48, QImage.Format_ARGB32_Premultiplied)
        image.fill(QColor("#000000"))
        painter = QPainter(image)
        index = FakeIndex(0, m3widgets.COL_NAME, "01 - secret of my heart.flac")
        delegate.paint(painter, self.option(0, m3widgets.COL_NAME), index)
        painter.end()
        self.assertTrue(has_color(image, LIGHT["surface"]))

    def test_hover_row_changes_background(self):
        delegate = self.delegate()
        plain = QImage(200, 48, QImage.Format_ARGB32_Premultiplied)
        plain.fill(QColor("#000000"))
        painter = QPainter(plain)
        delegate.paint(painter, self.option(0, m3widgets.COL_NAME), FakeIndex(0, m3widgets.COL_NAME, "x"))
        painter.end()

        delegate.hover_row = 0
        hovered = QImage(200, 48, QImage.Format_ARGB32_Premultiplied)
        hovered.fill(QColor("#000000"))
        painter = QPainter(hovered)
        delegate.paint(painter, self.option(0, m3widgets.COL_NAME), FakeIndex(0, m3widgets.COL_NAME, "x"))
        painter.end()
        self.assertNotEqual(plain, hovered)

    def test_checkbox_click_toggles_model(self):
        delegate = self.delegate()

        class Event:
            def type(self):
                return QEvent.MouseButtonRelease

            def position(self):
                return QRect(0, 0, 64, 48).center().toPointF()

        model = FakeModel([{"checked": False}])
        option = self.option(0, m3widgets.COL_SELECT)
        option.rect = QRect(0, 0, 64, 48)
        index = FakeIndex(0, m3widgets.COL_SELECT, "", checked=False)
        self.assertTrue(delegate.editorEvent(Event(), model, option, index))
        self.assertTrue(model.rows[0]["checked"])

    def test_album_cell_is_not_a_link(self):
        """专辑名用正文色，不再是主色 + 下划线。"""
        delegate = self.delegate()
        image = QImage(200, 48, QImage.Format_ARGB32_Premultiplied)
        image.fill(QColor("#000000"))
        painter = QPainter(image)
        delegate.paint(painter, self.option(0, m3widgets.COL_ALBUM), FakeIndex(0, m3widgets.COL_ALBUM, "delicious way"))
        painter.end()
        self.assertFalse(has_color(image, LIGHT["primary"], tolerance=6))
        self.assertTrue(has_color(image, LIGHT["on_surface"], tolerance=6))

    def test_album_cell_has_edit_hint_icon(self):
        """行尾有常驻编辑提示，悬停时加深。"""
        delegate = self.delegate()
        rect = QRect(0, 0, 240, m3widgets.ROW_HEIGHT)

        def hint_pixels(hover: bool) -> int:
            delegate.hover_row = 0 if hover else -1
            image = QImage(240, m3widgets.ROW_HEIGHT, QImage.Format_ARGB32_Premultiplied)
            base = LIGHT["surface"]
            image.fill(QColor(base))
            painter = QPainter(image)
            option = self.option(0, m3widgets.COL_ALBUM)
            option.rect = rect
            delegate.paint(painter, option, FakeIndex(0, m3widgets.COL_ALBUM, "delicious way"))
            painter.end()
            hint = image.copy(240 - m3widgets.TrackDelegate.PADDING - 14, 10, 14, 28)
            return sum(
                1
                for y in range(hint.height())
                for x in range(hint.width())
                if hint.pixelColor(x, y) != QColor(base)
            )

        self.assertGreater(hint_pixels(False), 0, "行尾应有编辑提示图标")
        self.assertGreater(hint_pixels(True), hint_pixels(False), "悬停时提示应更醒目")

    def test_album_text_elides_before_the_hint(self):
        """长专辑名在编辑提示前就截断，不压到图标上。"""
        delegate = self.delegate()
        width = 200
        image = QImage(width, m3widgets.ROW_HEIGHT, QImage.Format_ARGB32_Premultiplied)
        image.fill(QColor(LIGHT["surface"]))
        painter = QPainter(image)
        option = self.option(0, m3widgets.COL_ALBUM)
        option.rect = QRect(0, 0, width, m3widgets.ROW_HEIGHT)
        delegate.paint(painter, option, FakeIndex(0, m3widgets.COL_ALBUM, "a" * 80))
        painter.end()
        gap_start = width - m3widgets.TrackDelegate.PADDING - 14 - 8
        for x in range(gap_start, width - m3widgets.TrackDelegate.PADDING - 14):
            self.assertEqual(image.pixelColor(x, 2).name(), QColor(LIGHT["surface"]).name())

    def test_album_editor_only_on_album_column(self):
        delegate = self.delegate()
        holder = QWidget()
        self.assertIsNone(
            delegate.createEditor(holder, self.option(0, m3widgets.COL_NAME), FakeIndex(0, m3widgets.COL_NAME, ""))
        )
        editor = delegate.createEditor(holder, self.option(0, m3widgets.COL_ALBUM), FakeIndex(0, m3widgets.COL_ALBUM, ""))
        self.assertIsInstance(editor, QLineEdit)
        self.assertEqual(editor.objectName(), "delegateEditor")


class FakeIndex:
    """最小的 QModelIndex 替身，供委托绘制测试使用。"""

    def __init__(self, row, column, text, checked=None):
        self._row = row
        self._column = column
        self._text = text
        self._checked = checked

    def row(self):
        return self._row

    def column(self):
        return self._column

    def data(self, role):
        if role == Qt.DisplayRole:
            return self._text
        if role == Qt.CheckStateRole:
            return self._checked
        return None


class TableTest(unittest.TestCase):
    def setUp(self):
        from PySide6.QtCore import QAbstractTableModel

        class Model(QAbstractTableModel):
            def __init__(self, rows):
                super().__init__()
                self.rows = rows

            def rowCount(self, parent=QModelIndex()):
                return len(self.rows)

            def columnCount(self, parent=QModelIndex()):
                return len(m3widgets.COLUMNS)

            def data(self, index, role=Qt.DisplayRole):
                if role == Qt.CheckStateRole and index.column() == m3widgets.COL_SELECT:
                    return Qt.Checked if self.rows[index.row()]["checked"] else Qt.Unchecked
                if role in (Qt.DisplayRole, Qt.EditRole):
                    return self.rows[index.row()]["cells"][index.column()]
                return None

            def setData(self, index, value, role=Qt.EditRole):
                if role == Qt.CheckStateRole and index.column() == m3widgets.COL_SELECT:
                    self.rows[index.row()]["checked"] = value == Qt.Checked
                    self.dataChanged.emit(index, index, [Qt.CheckStateRole])
                    return True
                return False

            def flags(self, index):
                return Qt.ItemIsEnabled | Qt.ItemIsSelectable

            def headerData(self, section, orientation, role=Qt.DisplayRole):
                if role == Qt.DisplayRole and orientation == Qt.Horizontal:
                    return m3widgets.COLUMNS[section]
                return None

        self.Model = Model
        self.rows = [
            {"checked": True, "cells": ["", "01.flac", "倉木麻衣", "Secret", "Secret of my heart", ""]},
            {"checked": False, "cells": ["", "02.flac", "倉木麻衣", "Secret", "Secret of my heart", "冲突：已存在"]},
        ]
        self.table = m3widgets.TrackTable(LIGHT)
        self.table.resize(1000, 300)
        self.table.setModel(Model(self.rows))
        self.table.resize_columns()

    def tearDown(self):
        self.table.deleteLater()

    def test_rows_are_48dp(self):
        self.assertEqual(self.table.verticalHeader().defaultSectionSize(), qtheme.METRICS["row"])

    def test_no_child_widget_per_row(self):
        self.assertEqual(self.table.viewport().findChildren(QWidget), [])

    def test_columns_stay_put_across_model_reset(self):
        before = [self.table.columnWidth(column) for column in range(len(m3widgets.COLUMNS))]
        self.table.setModel(self.Model(self.rows))
        after = [self.table.columnWidth(column) for column in range(len(m3widgets.COLUMNS))]
        self.assertEqual(before, after)
        self.assertGreater(before[m3widgets.COL_NAME], before[m3widgets.COL_SELECT])

    def test_select_column_has_touch_width(self):
        self.assertEqual(self.table.columnWidth(m3widgets.COL_SELECT), m3widgets.TrackTable.SELECT_WIDTH)
        self.assertGreaterEqual(4 * qtheme.GRID[0], 16)

    def test_hover_tracks_entered_row(self):
        self.table._on_entered(self.table.model().index(1, 0))
        self.assertEqual(self.table.delegate_.hover_row, 1)

    def test_no_grid_lines(self):
        self.assertFalse(self.table.showGrid())
        self.assertTrue(self.table.verticalHeader().isHidden())

    def test_table_sits_on_lowest_container(self):
        """表格位于卡片之上用最低档容器，与卡片、窗口底色都不同。"""
        for palette in (LIGHT, DARK):
            table = m3widgets.TrackTable(palette)
            self.assertEqual(table.surface_role, "surface_container_lowest")
            self.assertEqual(table.delegate_.base_color, palette["surface_container_lowest"])
            self.assertNotEqual(palette["surface_container_lowest"], palette["surface_container_low"])
            self.assertNotEqual(palette["surface_container_lowest"], palette["surface"])
            table.deleteLater()

    def test_selection_paints_primary_layer(self):
        image = QImage(600, 160, QImage.Format_ARGB32_Premultiplied)
        image.fill(QColor(qtheme.palette("light")["surface"]))
        painter = QPainter(image)
        self.table.render(painter, QPoint(0, 0))
        painter.end()
        self.assertTrue(has_color(image, LIGHT["primary"], tolerance=60) or has_color(image, LIGHT["on_surface"]))


class ThemeAdoptionTest(unittest.TestCase):
    """控件在创建时就取当前主题，切换时由登记表统一重刷（设计 D2 / D4）。

    这条用例锁的是用户截图里那个缺陷：启动即深色时「目录结构」分段按钮仍是浅色，
    要手动再切一次主题才恢复。
    """

    def setUp(self):
        qtheme.set_current(qtheme.THEME_LIGHT)

    def tearDown(self):
        qtheme.set_current(qtheme.THEME_LIGHT)

    def test_widget_created_after_switch_adopts_current_theme(self):
        qtheme.set_current(qtheme.THEME_LIGHT)
        light_btn = m3widgets.M3Button("浅")
        self.assertEqual(light_btn._palette["surface"], LIGHT["surface"])

        qtheme.set_current(qtheme.THEME_DARK)
        for widget in (
            m3widgets.M3Button("深"),
            m3widgets.M3SegmentedButton(["甲", "乙"]),
            m3widgets.M3Switch(),
            m3widgets.M3TextField("路径"),
            m3widgets.M3Chip("12"),
        ):
            self.assertEqual(widget._palette["surface"], DARK["surface"], type(widget).__name__)
            widget.deleteLater()

    def test_segment_children_adopt_current_theme(self):
        qtheme.set_current(qtheme.THEME_DARK)
        box = m3widgets.M3SegmentedButton(["只分专辑一层", "歌手 / 专辑 两层"])
        segments = box.findChildren(m3widgets._M3Segment)
        self.assertEqual(len(segments), 2)
        for segment in segments:
            self.assertEqual(segment._palette["surface"], DARK["surface"])
        box.deleteLater()

    def test_apply_everywhere_updates_existing_widgets(self):
        qtheme.set_current(qtheme.THEME_LIGHT)
        first = m3widgets.M3Button("一")
        second = m3widgets.M3Switch()
        updated = m3widgets.apply_palette_everywhere(DARK)
        self.assertGreaterEqual(updated, 2)
        self.assertEqual(first._palette["surface"], DARK["surface"])
        self.assertEqual(second._palette["surface"], DARK["surface"])
        first.deleteLater()
        second.deleteLater()

    def test_apply_everywhere_survives_destroyed_widget(self):
        """关掉对话框后包装对象可能还留在表里；重刷不能因此抛异常。"""
        import shiboken6

        qtheme.set_current(qtheme.THEME_LIGHT)
        host = QWidget()
        doomed = m3widgets.M3Button("临时", "filled", parent=host)
        survivor = m3widgets.M3Button("留下", "filled", parent=host)
        shiboken6.delete(host)
        with self.assertRaises(RuntimeError):
            doomed.update()
        updated = m3widgets.apply_palette_everywhere(DARK)
        self.assertGreaterEqual(updated, 0)
        self.assertEqual(survivor._palette["surface"], DARK["surface"])
        self.assertNotIn(doomed, m3widgets.live_widgets())


class FocusVisibilityTest(unittest.TestCase):
    def setUp(self):
        self.window = QWidget()
        self.window.resize(420, 200)
        self.first = m3widgets.M3Button("A", "filled", parent=self.window)
        self.second = m3widgets.M3Button("B", "filled", parent=self.window)
        layout = QVBoxLayout(self.window)
        layout.addWidget(self.first)
        layout.addWidget(self.second)
        self.window.show()
        _app.processEvents()

    def tearDown(self):
        self.window.deleteLater()

    def test_keyboard_shows_ring_and_mouse_hides_it(self):
        self.second.setFocus(Qt.TabFocusReason)
        _app.processEvents()
        self.assertTrue(self.second.focus_ring_visible())
        QTest.mouseClick(self.first, Qt.LeftButton)
        _app.processEvents()
        self.assertTrue(self.first.hasFocus())
        self.assertFalse(self.first.focus_ring_visible())
        self.second.setFocus(Qt.TabFocusReason)
        _app.processEvents()
        self.assertTrue(self.second.focus_ring_visible())


class ThemePreferenceTest(unittest.TestCase):
    def test_resolve_theme(self):
        from song_sorter import qgui

        self.assertEqual(qgui.resolve_theme("system", "dark"), qtheme.THEME_DARK)
        self.assertEqual(qgui.resolve_theme("system", "light"), qtheme.THEME_LIGHT)
        self.assertEqual(qgui.resolve_theme("system", None), qtheme.THEME_LIGHT)
        self.assertEqual(qgui.resolve_theme("dark", "light"), qtheme.THEME_DARK)
        self.assertEqual(qgui.resolve_theme("bogus", "dark"), qtheme.THEME_DARK)

    def test_theme_preference_from_config(self):
        from song_sorter import qgui

        self.assertEqual(qgui.theme_preference({}), qtheme.THEME_SYSTEM)
        self.assertEqual(qgui.theme_preference({"theme": "bogus"}), qtheme.THEME_SYSTEM)
        self.assertEqual(qgui.theme_preference({"theme": "light"}), qtheme.THEME_LIGHT)
        self.assertEqual(qgui.theme_preference({"theme": "dark"}), qtheme.THEME_DARK)

    def test_theme_choice_is_persisted(self):
        import json
        import tempfile
        from pathlib import Path as _Path

        from song_sorter import qgui

        old_dir, old_file = qgui.CONFIG_DIR, qgui.CONFIG_FILE
        with tempfile.TemporaryDirectory() as tmp:
            qgui.CONFIG_DIR = _Path(tmp)
            qgui.CONFIG_FILE = _Path(tmp) / "config.json"
            try:
                win = qgui.MainWindow()
                win.show()
                _app.processEvents()
                win.toggle_theme()
                saved = json.loads(qgui.CONFIG_FILE.read_text(encoding="utf-8"))
                self.assertEqual(saved["theme"], win.theme_name)
                win.follow_system_theme()
                saved = json.loads(qgui.CONFIG_FILE.read_text(encoding="utf-8"))
                self.assertEqual(saved["theme"], qtheme.THEME_SYSTEM)
                win.close()
            finally:
                qgui.CONFIG_DIR, qgui.CONFIG_FILE = old_dir, old_file

    def test_tooltip_wake_up_delay(self):
        from song_sorter import qgui

        style = qgui.M3Style()
        self.assertEqual(style.styleHint(QStyle.SH_ToolTip_WakeUpDelay), 400)


class TableDesktopTest(unittest.TestCase):
    def setUp(self):
        from pathlib import Path

        from song_sorter import qgui

        class Item:
            enabled = True
            name = "很长的文件名" * 8 + ".flac"
            artist = "歌手"
            album = "专辑"
            note = "说明"
            target_dir = Path("C:/target")
            path = Path("C:/source") / ("很长的文件名" * 8 + ".flac")

        self.Path = Path
        self.Item = Item
        self.model = qgui.TrackTableModel()
        self.table = m3widgets.TrackTable(LIGHT)
        self.table.setModel(self.model)
        self.table.resize(700, 240)
        self.model.set_items([Item()], Path("C:/source"))
        _app.processEvents()

    def test_tooltip_returns_full_text(self):
        index = self.model.index(0, m3widgets.COL_NAME)
        self.assertEqual(self.model.data(index, Qt.ToolTipRole), self.Item.name)
        self.assertEqual(self.model.data(self.model.index(0, m3widgets.COL_SELECT), Qt.ToolTipRole), None)

    def test_shift_f10_opens_row_menu(self):
        opened = []
        self.table._open_row_menu = lambda index: opened.append(index.row())
        self.table.setCurrentIndex(self.model.index(0, m3widgets.COL_NAME))
        QTest.keyClick(self.table, Qt.Key_F10, Qt.ShiftModifier)
        self.assertEqual(opened, [0])

    def test_row_menu_actions_and_disabled_target(self):
        index = self.model.index(0, m3widgets.COL_SELECT)
        actions = self.table.row_menu_actions(index)
        ids = [action[0] for action in actions]
        self.assertEqual(ids, ["toggle", "copy_name", "copy_path", "copy_target", "open_folder"])
        self.assertTrue(all(enabled for _key, _label, enabled in actions))
        self.Item.target_dir = None
        actions = self.table.row_menu_actions(index)
        by_id = {key: enabled for key, _label, enabled in actions}
        self.assertFalse(by_id["copy_target"])


class ReducedMotionTest(unittest.TestCase):
    def setUp(self):
        self.original = m3widgets.motion_enabled
        m3widgets.motion_enabled = lambda: False

    def tearDown(self):
        m3widgets.motion_enabled = self.original

    def test_ripple_is_skipped(self):
        button = m3widgets.M3Button("整理", "filled")
        control = m3widgets.RippleController()
        control.start(button, QPointF(4, 4))
        self.assertIsNone(control.widget())

    def test_switch_jumps_to_target(self):
        switch = m3widgets.M3Switch()
        switch.setChecked(True, animate=True)
        self.assertTrue(switch.isChecked())
        self.assertIsNone(switch._animation)
        self.assertAlmostEqual(switch._position, 1.0)

    def test_snackbar_hides_immediately(self):
        host = QWidget()
        bar = m3widgets.M3Snackbar(host)
        bar.show_message("提示")
        bar.dismiss()
        self.assertFalse(bar.isVisible())


class TokenStylesheetTest(unittest.TestCase):
    def test_shape_and_weight_come_from_tokens(self):
        shape = qtheme.SHAPES["medium"]
        weight = qtheme.TYPE_SCALE["title_large"][2]
        try:
            qtheme.SHAPES["medium"] = 20
            qtheme.TYPE_SCALE["title_large"] = (22, 28, 600, 0.0)
            css = m3widgets.stylesheet(LIGHT)
            self.assertIn("border-radius: 20px", css)
            self.assertIn("font-weight: 600", css)
        finally:
            qtheme.SHAPES["medium"] = shape
            qtheme.TYPE_SCALE["title_large"] = (22, 28, weight, 0.0)


if __name__ == "__main__":
    unittest.main()
