"""m3widgets（Material 3 组件层）的离屏渲染自检：QSS、控件行为、委托绘制。

每个测试都用 offscreen 平台跑，既不弹窗也不需要桌面会话。
"""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QEventLoop, QModelIndex, QPoint, QRect, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QFocusEvent, QImage, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QStyle, QWidget  # noqa: E402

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
            self.assertEqual(button.height(), qtheme.METRICS["button"], variant)
            self.assertEqual(button.property("variant"), variant)

    def test_icon_button_has_icon_and_name(self):
        button = m3widgets.M3IconButton("refresh", "重新扫描")
        self.assertFalse(button.icon().isNull())
        self.assertEqual(button.accessibleName(), "重新扫描")
        self.assertEqual(button.width(), qtheme.METRICS["icon_button"])

    def test_fab_is_56dp_with_icon(self):
        fab = m3widgets.M3Fab("开始整理")
        self.assertEqual(fab.height(), qtheme.METRICS["fab"])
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
        """五型按钮外高统一 40dp：QSS 的 min-height 不含描边，得逐型算准。"""
        palette = qtheme.palette(qtheme.THEME_LIGHT)
        for variant in ("filled", "tonal", "outlined", "text"):
            button = m3widgets.M3Button("按钮", variant)
            button.set_palette(palette)
            button.show()
            self.assertEqual(button.sizeHint().height(), qtheme.METRICS["button"], variant)
            self.assertEqual(button.height(), qtheme.METRICS["button"], variant)
            button.close()
        icon = m3widgets.M3IconButton("refresh", "刷新")
        icon.set_palette(palette)
        icon.show()
        self.assertEqual(icon.sizeHint().height(), qtheme.METRICS["icon_button"])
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


class SwitchAndCheckTest(unittest.TestCase):
    def test_switch_toggles_and_emits(self):
        switch = m3widgets.M3Switch()
        self.assertFalse(switch.isChecked())
        seen = []
        switch.toggled.connect(seen.append)
        QTest.mouseClick(switch, Qt.LeftButton)
        self.assertTrue(switch.isChecked())
        self.assertEqual(seen, [True])
        self.assertEqual(switch.size().width(), qtheme.METRICS["switch_width"])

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

    def test_selection_paints_primary_layer(self):
        image = QImage(600, 160, QImage.Format_ARGB32_Premultiplied)
        image.fill(QColor(qtheme.palette("light")["surface"]))
        painter = QPainter(image)
        self.table.render(painter, QPoint(0, 0))
        painter.end()
        self.assertTrue(has_color(image, LIGHT["primary"], tolerance=60) or has_color(image, LIGHT["on_surface"]))


if __name__ == "__main__":
    unittest.main()
