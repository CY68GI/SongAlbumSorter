"""外壳布局自检：选项行的控件顶端对齐、三段底色互不相同。

这里只管几何与像素，不管字形——离屏平台没有任何字体，离屏截图里的方块
不代表真机效果，所以断言全部落在坐标与色值上。

    python -m unittest tests.test_layout
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from song_sorter import m3widgets, qgui, qtheme  # noqa: E402


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _window(width: int = 1180, height: int = 820) -> qgui.MainWindow:
    folder = Path(tempfile.mkdtemp(prefix="sas-layout-"))
    qgui.CONFIG_DIR = folder
    qgui.CONFIG_FILE = folder / "config.json"
    app = _app()
    win = qgui.MainWindow()
    win.resize(width, height)
    win.show()
    app.processEvents()
    return win


class OptionRowAlignmentTest(unittest.TestCase):
    """一行里 56dp 的轮廓框与 40/32dp 的控件必须顶边对齐。"""

    def _tops(self, win: qgui.MainWindow) -> dict[str, int]:
        widgets = {
            "结构": win.structure_block,
            "冲突": win.conflict_box,
            "无专辑": win.unknown_box,
            "每批": win.batch_edit,
            "歌词": win.lyrics_block,
        }
        return {name: widget.mapTo(win, widget.rect().topLeft()).y() for name, widget in widgets.items()}
    def test_wide_row_shares_one_top_edge(self) -> None:
        win = _window()
        tops = self._tops(win)
        self.assertEqual(len(set(tops.values())), 1, tops)
        win.close()

    def test_narrow_row_shares_one_top_edge(self) -> None:
        """窄幅分三行；同一行的两个控件顶边必须对齐。"""
        win = _window(860, 820)
        tops = self._tops(win)
        for left, right in (("冲突", "无专辑"), ("每批", "歌词")):
            self.assertEqual(tops[left], tops[right], tops)
        order = [tops["结构"], tops["冲突"], tops["每批"]]
        self.assertEqual(order, sorted(order), tops)
        self.assertGreaterEqual(tops["冲突"] - tops["结构"], qtheme.METRICS["text_field"])
        win.close()

    def test_all_option_boxes_are_text_field_height(self) -> None:
        win = _window()
        for widget in (win.structure_block, win.conflict_box, win.unknown_box, win.batch_edit, win.lyrics_block):
            self.assertEqual(widget.height(), qtheme.METRICS["text_field"], widget)
        win.close()

    def test_controls_centre_in_the_48dp_content_band(self) -> None:
        """标签占顶部 8dp，剩下 48dp 是内容带，控件在其中居中。"""
        win = _window()
        band_top = win.structure_block.mapTo(win, win.structure_block.rect().topLeft()).y() + m3widgets.FIELD_TOP
        band_bottom = band_top + 48
        for widget in (win.structure_box, win.lyrics_switch):
            top = widget.mapTo(win, widget.rect().topLeft()).y()
            self.assertGreaterEqual(top, band_top, widget)
            self.assertLessEqual(top + widget.height(), band_bottom, widget)
            centre = top + widget.height() / 2
            self.assertAlmostEqual(centre, (band_top + band_bottom) / 2, delta=1.0, msg=widget)
        win.close()

    def test_switch_stays_inside_its_label_shell(self) -> None:
        win = _window()
        shell = win.lyrics_block
        switch = win.lyrics_switch
        self.assertIs(shell.child, switch)
        top = switch.mapTo(shell, switch.rect().topLeft()).y()
        self.assertGreaterEqual(top, 0)
        self.assertLessEqual(top + switch.height(), shell.height())
        win.close()


class LabeledShellTest(unittest.TestCase):
    """M3Labeled 里控件不能顶到浮动标签的下沿。"""

    def test_child_clears_the_floating_label(self) -> None:
        win = _window()
        metrics = QFontMetricsF(m3widgets.ui_font("body_small"))
        # 标签块以框顶（FIELD_TOP+0.5）为中心，向下占半个行高
        label_bottom = m3widgets.FIELD_TOP + 0.5 + metrics.height() / 2
        for shell in (win.structure_block, win.lyrics_block):
            child = shell.child
            # 自绘控件把焦点环留在了矩形里，可见形状比矩形小一圈
            if hasattr(child, "track_rect"):
                shape = child.track_rect()
            elif hasattr(child, "shape_rect"):
                shape = child.shape_rect()
            else:
                shape = QRectF(child.rect())
            top = child.mapTo(shell, shape.topLeft()).y()
            self.assertGreaterEqual(top, label_bottom, child)
        win.close()

    def test_segmented_fits_under_the_label(self) -> None:
        """56dp 外壳里标签占 16dp，分段按钮最多 32dp。"""
        self.assertLessEqual(qtheme.METRICS["segmented"], 32)
        win = _window()
        self.assertEqual(win.structure_box.height(), qtheme.METRICS["segmented"])
        win.close()


class SurfaceLadderTest(unittest.TestCase):
    """窗口 < 卡片 < 表格，三级底色必须互不相同。"""

    def test_table_uses_lowest_container(self) -> None:
        for name in qtheme.THEME_CHOICES:
            palette = qtheme.palette(name)
            lowest = QColor(palette["surface_container_lowest"])
            low = QColor(palette["surface_container_low"])
            surface = QColor(palette["surface"])
            self.assertNotEqual(lowest.name(), low.name(), name)
            self.assertNotEqual(lowest.name(), surface.name(), name)
            self.assertNotEqual(low.name(), surface.name(), name)

    def test_main_window_table_is_lowest(self) -> None:
        win = _window()
        self.assertEqual(win.table.surface_role, "surface_container_lowest")
        self.assertEqual(win.table.delegate_.base_color, win.palette["surface_container_lowest"])
        win.close()


class SelectAllHeaderTest(unittest.TestCase):
    """全选框在表头首列，与行首勾选框同一条竖线。"""

    def test_select_all_lives_in_header(self) -> None:
        win = _window()
        self.assertIs(win.select_all, win.table.select_all_widget())
        self.assertIs(win.select_all.parent(), win.table.horizontalHeader())
        self.assertTrue(win.select_all.isVisible())
        win.close()

    def test_select_all_is_axially_aligned_with_rows(self) -> None:
        win = _window()
        header = win.table.horizontalHeader()
        box = win.select_all.geometry()
        header_center = header.mapTo(win.table, box.center()).x()
        row_center = win.table.delegate_.checkbox_rect(
            QRectF(0, 0, m3widgets.TrackTable.SELECT_WIDTH, m3widgets.ROW_HEIGHT)
        ).center().x()
        self.assertAlmostEqual(header_center, row_center, delta=1.0)
        win.close()

    def test_select_all_toggles_every_row(self) -> None:
        win = _window()
        win._on_select_all(True)
        self.assertTrue(all(item.enabled for item in win.items))
        win._on_select_all(False)
        self.assertFalse(any(item.enabled for item in win.items))
        win.close()

    def test_select_all_cell_draws_no_column_name(self) -> None:
        """首列表头格让给勾选框，模型不再给出列名。"""
        win = _window()
        model = win.table.model()
        self.assertEqual(model.headerData(m3widgets.COL_SELECT, Qt.Horizontal, Qt.DisplayRole), "")
        self.assertEqual(model.headerData(m3widgets.COL_NAME, Qt.Horizontal, Qt.DisplayRole), "文件名")
        win.close()

    def test_no_ink_around_the_header_box(self) -> None:
        """勾选框左边不能有任何笔画——列名会压在框上。"""
        win = _window()
        header = win.table.horizontalHeader()
        image = QImage(header.width(), header.height(), QImage.Format_ARGB32_Premultiplied)
        image.fill(QColor("#ff00ff"))
        painter = QPainter(image)
        header.render(painter, QPoint(0, 0))
        painter.end()
        box = win.select_all.geometry()
        ink = [
            (x, y)
            for x in range(box.left())
            for y in range(header.height() - 1)  # 最后一行是下边框，不看
            if image.pixelColor(x, y).lightnessF() < 0.5
        ]
        self.assertEqual(ink, [])
        win.close()

    def test_clicking_header_box_emits_once(self) -> None:
        win = _window()
        seen: list[bool] = []
        win.table.select_all_toggled.connect(seen.append)
        win.select_all.setChecked(True, emit=True)
        self.assertEqual(seen, [True])
        # 回填状态不再触发信号
        win.table.set_select_all(False)
        self.assertEqual(seen, [True])
        win.close()


class AppBarTest(unittest.TestCase):
    """应用栏：标题是 title-large，滚动后底色升一档。"""

    def _bar_color(self, win: qgui.MainWindow) -> str:
        image = QImage(win.app_bar.width(), win.app_bar.height(), QImage.Format_ARGB32_Premultiplied)
        image.fill(QColor("#000000"))
        painter = QPainter(image)
        win.app_bar.render(painter, QPoint(0, 0))
        painter.end()
        return image.pixelColor(win.app_bar.width() // 2, 8).name()

    def test_title_uses_title_large(self) -> None:
        win = _window()
        self.assertEqual(win.app_title.objectName(), "titleLarge")
        expected = qtheme.TYPE_SCALE["title_large"][0]
        self.assertEqual(win.app_title.font().pixelSize(), expected)
        win.close()

    def test_bar_lifts_on_scroll_and_returns(self) -> None:
        win = _window(width=1180, height=400)
        _app().processEvents()
        bar = win.top_scroll.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0, "窗口压矮后顶部应可滚动")
        rest = self._bar_color(win)
        self.assertEqual(rest, QColor(win.palette["surface"]).name())
        bar.setValue(min(30, bar.maximum()))
        _app().processEvents()
        self.assertTrue(win.app_bar_scrolled())
        self.assertEqual(self._bar_color(win), QColor(win.palette["surface_container"]).name())
        bar.setValue(0)
        _app().processEvents()
        self.assertFalse(win.app_bar_scrolled())
        self.assertEqual(self._bar_color(win), QColor(win.palette["surface"]).name())
        win.close()


class ScrollBarTest(unittest.TestCase):
    """滚动条是 4dp 细条、悬停 8dp，没有可见轨道。

    悬停态在离屏平台下无法可靠模拟（发 HoverEnter 会让 QScrollBar 段错误），
    所以悬停只断言样式表声明，常态用像素断言。
    """

    def _handle_columns(self) -> list[int]:
        win = _window()
        bar = win.table.verticalScrollBar()
        bar.setRange(0, 100)
        bar.setValue(40)
        _app().processEvents()
        image = QImage(bar.width(), bar.height(), QImage.Format_ARGB32_Premultiplied)
        base = QColor(win.palette["surface_container_lowest"])
        image.fill(base)
        painter = QPainter(image)
        bar.render(painter, QPoint(0, 0))
        painter.end()
        mid = bar.height() // 2
        columns = [x for x in range(bar.width()) if image.pixelColor(x, mid) != base]
        win.close()
        return columns

    def test_handle_is_four_dp_without_track(self) -> None:
        columns = self._handle_columns()
        self.assertEqual(len(columns), qtheme.METRICS["scrollbar"], columns)
        # 槽宽 12dp，4dp 的条居中
        self.assertEqual(columns[0], (12 - qtheme.METRICS["scrollbar"]) // 2)

    def test_no_visible_track(self) -> None:
        win = _window()
        bar = win.table.verticalScrollBar()
        bar.setRange(0, 100)
        bar.setValue(40)
        _app().processEvents()
        image = QImage(bar.width(), bar.height(), QImage.Format_ARGB32_Premultiplied)
        base = QColor(win.palette["surface_container_lowest"])
        image.fill(base)
        painter = QPainter(image)
        bar.render(painter, QPoint(0, 0))
        painter.end()
        # 滑块上方（y=2）整行都是底色，说明没有画轨道
        self.assertTrue(all(image.pixelColor(x, 2) == base for x in range(bar.width())))
        win.close()

    def test_hover_widens_handle_in_stylesheet(self) -> None:
        css = m3widgets.stylesheet(qtheme.palette("light"))
        rest = css[css.index("QScrollBar::handle:vertical {") : css.index("QScrollBar::handle:vertical:hover")]
        hover = css[
            css.index("QScrollBar::handle:vertical:hover") : css.index("QScrollBar:horizontal {")
        ]
        # 12dp 槽：常态 margin 4 → 4dp；悬停 margin 2 → 8dp
        self.assertIn("margin: 4px;", rest)
        self.assertIn("margin: 2px;", hover)
        self.assertEqual(qtheme.METRICS["scrollbar_hover"], 12 - 2 * 2)
        self.assertIn("background: transparent;", css[css.index("QScrollBar:vertical {") :][:120])


if __name__ == "__main__":
    unittest.main()
