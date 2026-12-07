"""外壳布局自检：两区几何、装饰不重叠、三级底色。

这里只管几何与像素，不管字形——离屏平台没有任何字体，离屏截图里的方块
不代表真机效果，所以断言全部落在坐标与色值上。

    python -m unittest tests.test_layout
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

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
        """窄幅折成两行：整理规则一行，批次与歌词一行，各自顶边对齐。"""
        win = _window(860, 820)
        tops = self._tops(win)
        self.assertEqual(len({tops["结构"], tops["冲突"], tops["无专辑"]}), 1, tops)
        self.assertEqual(tops["每批"], tops["歌词"], tops)
        self.assertGreaterEqual(
            tops["每批"] - tops["结构"], qtheme.METRICS["text_field"], tops
        )
        win.close()

    def test_all_option_boxes_are_text_field_height(self) -> None:
        win = _window()
        for widget in (win.structure_block, win.conflict_box, win.unknown_box, win.batch_edit, win.lyrics_block):
            self.assertEqual(widget.height(), qtheme.METRICS["text_field"], widget)
        win.close()

    def test_controls_centre_in_the_48dp_content_band(self) -> None:
        """标签占顶部 8dp，剩下 48dp 是内容带，控件在其中居中。"""
        win = _window()
        for shell, child in ((win.structure_block, win.structure_box), (win.lyrics_block, win.lyrics_switch)):
            band_top = shell.mapTo(win, shell.rect().topLeft()).y() + m3widgets.FIELD_TOP
            band_bottom = band_top + 48
            top = child.mapTo(win, child.rect().topLeft()).y()
            self.assertGreaterEqual(top, band_top, child)
            self.assertLessEqual(top + child.height(), band_bottom, child)
            centre = top + child.height() / 2
            self.assertAlmostEqual(centre, (band_top + band_bottom) / 2, delta=1.0, msg=child)
        win.close()

    def test_option_groups_are_split_by_spacing(self) -> None:
        """两组之间的间距比组内大：不画分组框，靠 section 间距分开。"""
        win = _window()
        structure = win.structure_block
        batch = win.batch_edit
        left = structure.mapTo(win, structure.rect().topLeft()).x()
        right = batch.mapTo(win, batch.rect().topLeft()).x()
        self.assertGreater(right, left)
        self.assertGreater(qtheme.DENSITY["section"], qtheme.DENSITY["gap"])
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
        win._hide_empty()  # 启动时纸面盖着空状态提示，表头要先露出来
        _app().processEvents()
        self.assertIs(win.select_all, win.table.select_all_widget())
        self.assertIs(win.select_all.parent(), win.table.horizontalHeader())
        self.assertTrue(win.select_all.isVisible())
        win.close()

    def test_empty_state_covers_the_table(self) -> None:
        """还没扫描时纸面里是一句提示，不是一张空表。"""
        win = _window()
        self.assertIs(win.results_stack.currentWidget(), win.empty_label)
        self.assertIn("扫描", win.empty_label.text())
        self.assertEqual(win.paper.label(), "结果")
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
    """应用栏：标题是 title-large，底色永远是 chrome，不随滚动变色。"""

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

    def test_bar_is_chrome_and_never_recolours(self) -> None:
        """层级靠面板与纸面向内递进，应用栏不再随滚动换色（设计 D4）。"""
        win = _window()
        self.assertEqual(win.app_bar.height(), qtheme.METRICS["app_bar"])
        self.assertEqual(self._bar_color(win), QColor(win.palette["surface_container"]).name())
        self.assertEqual(
            win.bottom_bar.palette().color(win.bottom_bar.backgroundRole()).name(),
            self._bar_color(win),
        )
        self.assertFalse(hasattr(win, "top_scroll"), "不再有可以滚动重染的顶区")
        win.close()


class TwoZoneTest(unittest.TestCase):
    """面板与纸面：纸面拿剩余高度，中间不留空带，FAB 落在纸面里。"""

    def test_panel_gets_exactly_its_content_height(self) -> None:
        win = _window()
        self.assertEqual(win.panel.height(), win.panel.sizeHint().height(), win.panel.height())
        self.assertEqual(
            win.panel.height(),
            2 * qtheme.DENSITY["pad"]
            + qtheme.METRICS["text_field"]
            + 2 * qtheme.GRID[1]
            + 1
            + qtheme.METRICS["text_field"],
        )
        win.close()

    def test_no_dead_seam_between_panel_and_paper(self) -> None:
        win = _window()
        panel_bottom = win.panel.mapTo(win, win.panel.rect().bottomLeft()).y()
        paper_top = win.paper.mapTo(win, win.paper.rect().topLeft()).y()
        self.assertEqual(paper_top - panel_bottom - 1, qgui.ZONE_GAP)
        win.close()

    def test_paper_takes_the_rest_and_reaches_the_bottom_bar(self) -> None:
        win = _window()
        paper = win.paper
        paper_bottom = paper.mapTo(win, paper.rect().bottomLeft()).y()
        bar_top = win.bottom_bar.mapTo(win, win.bottom_bar.rect().topLeft()).y()
        self.assertEqual(paper_bottom, bar_top - 1, (paper_bottom, bar_top))
        # 纸面拿到内容区剩余的全部高度
        content_top = win.content.mapTo(win, win.content.rect().topLeft()).y()
        self.assertGreaterEqual(paper.height(), win.content.height() - win.panel.height() - 3 * qgui.ZONE_GAP)
        self.assertGreater(paper.height(), win.panel.height())
        win.close()

    def test_fab_lives_inside_the_paper(self) -> None:
        win = _window()
        fab = win.fab
        self.assertIs(fab.parent(), win.paper)
        shape = fab.body_rect().translated(fab.pos())
        self.assertAlmostEqual(shape.right(), win.paper.width() - qgui.FAB_MARGIN, delta=1.0)
        self.assertAlmostEqual(shape.bottom(), win.paper.height() - qgui.FAB_MARGIN, delta=1.0)
        self.assertGreaterEqual(shape.left(), 0)
        self.assertGreaterEqual(shape.top(), 0)
        win.close()

    def test_table_visible_area_stops_above_the_clearance_band(self) -> None:
        win = _window()
        table = win.table
        bottom = table.mapTo(win.paper, table.rect().bottomLeft()).y()
        self.assertLessEqual(bottom, win.paper.height() - m3widgets.M3Paper.BAND + 1)
        win.close()

    def test_min_window_still_fits_everything(self) -> None:
        min_w, min_h = qtheme.METRICS["min_window"]
        win = _window(min_w, min_h)
        width, height = qtheme.METRICS["min_window"]
        self.assertGreaterEqual(win.panel.height(), win.panel.sizeHint().height(), (width, height))
        self.assertGreater(win.table.height(), 0)
        self.assertTrue(win.fab.isVisible())
        win.close()


class DecorationOverlapTest(unittest.TestCase):
    """自绘装饰要申报矩形，且不得压到任何子控件（设计 D7）。"""

    def _decor(self, owner, name: str) -> QRectF:
        return QRectF(owner.decor_rects()[name])

    def _child_shape(self, child, owner) -> QRectF:
        """子控件的可见形状（自绘控件把焦点环留在了矩形里），换算到 owner 坐标。"""
        shape = None
        for method in ("track_rect", "shape_rect"):
            getter = getattr(child, method, None)
            if callable(getter):
                shape = QRectF(getter())
                break
        if shape is None:
            shape = QRectF(child.rect())
        return shape.translated(child.pos())

    def test_floating_label_clears_every_child(self) -> None:
        win = _window()
        shells = (win.structure_block, win.lyrics_block, win.conflict_box, win.unknown_box, win.batch_edit)
        for shell in shells:
            decor = shell.decor_rects()
            self.assertIn("label", decor, shell)
            label = self._decor(shell, "label")
            child = getattr(shell, "child", None) or getattr(shell, "edit", None)
            if child is None:
                continue  # 选择框自己画内容，没有子控件可压
            shape = self._child_shape(child, shell)
            self.assertFalse(label.intersects(shape), (shell, label, shape))
        win.close()

    def test_text_field_label_only_declared_when_floated(self) -> None:
        """没浮起的标签是占位文字，不算装饰，也不能报。"""
        from PySide6.QtWidgets import QWidget

        field = m3widgets.M3TextField("目录")
        field.resize(240, qtheme.METRICS["text_field"])
        self.assertIsInstance(field, QWidget)
        self.assertEqual(field.decor_rects(), {})
        field.setText("C:/Music")
        self.assertIn("label", field.decor_rects())
        field.deleteLater()

    def test_paper_label_and_fab_do_not_overlap(self) -> None:
        win = _window()
        decor = self._decor(win.paper, "paper_label")
        fab = win.fab.body_rect().translated(win.fab.pos())
        self.assertFalse(decor.intersects(fab), (decor, fab))
        win.close()

    def test_fab_declares_no_decor_over_the_table(self) -> None:
        """FAB 的焦点环也在它自己的矩形里，不会跳到表格上。"""
        win = _window()
        ring = win.fab.decor_rects()["focus"]
        self.assertGreaterEqual(ring.top(), 0)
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


class ColdStartDarkTest(unittest.TestCase):
    """启动即深色时每个控件都按深色板画（设计 D2 的验收点）。

    这是用户截图里那个缺陷的回归用例：目录结构分段按钮与移动歌词开关在启动时
    仍用浅色默认值，要手动再切一次主题才恢复。
    """

    def setUp(self):
        qtheme.set_current(qtheme.THEME_LIGHT)

    def tearDown(self):
        qtheme.set_current(qtheme.THEME_LIGHT)

    def _dark_window(self) -> qgui.MainWindow:
        folder = Path(tempfile.mkdtemp(prefix="sas-dark-"))
        qgui.CONFIG_DIR = folder
        qgui.CONFIG_FILE = folder / "config.json"
        qgui.CONFIG_FILE.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
        app = _app()
        win = qgui.MainWindow()
        win.resize(1180, 820)
        win.show()
        app.processEvents()
        return win

    def test_every_painted_widget_uses_dark_palette(self):
        win = self._dark_window()
        dark = qtheme.PALETTES["dark"]
        self.assertEqual(win.theme_name, qtheme.THEME_DARK)
        self.assertEqual(win.palette["surface"], dark["surface"])
        offenders = []
        candidates = list(win.findChildren(QWidget))
        candidates += [win.structure_block, win.structure_box, win.lyrics_block, win.lyrics_switch]
        for widget in candidates:
            palette = getattr(widget, "_palette", None)
            if isinstance(palette, dict) and palette.get("surface") != dark["surface"]:
                offenders.append(f"{type(widget).__name__}:{palette.get('surface')}")
        self.assertEqual(offenders, [])
        win.close()

    def test_segmented_button_both_segments_are_dark(self):
        win = self._dark_window()
        dark = qtheme.PALETTES["dark"]
        segments = win.structure_box.findChildren(m3widgets._M3Segment)
        self.assertEqual(len(segments), 2)
        for segment in segments:
            self.assertEqual(segment._palette["surface"], dark["surface"])
            # 未选中段的文字与底色必须真的分得开（用户看到的就是这一段整块消失）
            self.assertGreaterEqual(qtheme.contrast_ratio(dark["on_surface"], segment._palette["surface"]), 3.0)
        self.assertEqual(
            segments[0]._palette["on_secondary_container"],
            dark["on_secondary_container"],
        )
        win.close()

    def test_switch_is_dark(self):
        win = self._dark_window()
        self.assertEqual(win.lyrics_switch._palette["surface"], qtheme.PALETTES["dark"]["surface"])
        win.close()


class RecordsDialogThemeTest(unittest.TestCase):
    """整理记录是独立顶层窗口，主窗口的 findChildren 看不到它（设计 D3）。"""

    def setUp(self):
        qtheme.set_current(qtheme.THEME_LIGHT)

    def tearDown(self):
        qtheme.set_current(qtheme.THEME_LIGHT)

    def _open_records(self, theme: str):
        folder = Path(tempfile.mkdtemp(prefix="sas-records-"))
        qgui.CONFIG_DIR = folder
        qgui.CONFIG_FILE = folder / "config.json"
        qgui.CONFIG_FILE.write_text(json.dumps({"theme": theme}), encoding="utf-8")
        app = _app()
        win = qgui.MainWindow()
        win.resize(1180, 820)
        win.show()
        app.processEvents()
        win.current_root = Path(tempfile.mkdtemp(prefix="sas-records-root-"))
        win.open_records()
        app.processEvents()
        return win, win._records

    def test_dialog_opens_dark_on_cold_start(self):
        win, dialog = self._open_records("dark")
        dark = qtheme.PALETTES["dark"]
        self.assertEqual(dialog.palette["surface"], dark["surface"])
        for widget in (dialog.undo_btn, dialog.close_btn, dialog.dialogs):
            self.assertEqual(widget._palette["surface"], dark["surface"], type(widget).__name__)
        self.assertEqual(dialog.batch_list.itemDelegate().base, dark["surface_container_low"])
        dialog.close()
        win.close()

    def test_open_dialog_follows_theme_switch(self):
        win, dialog = self._open_records("light")
        light = qtheme.PALETTES["light"]
        self.assertEqual(dialog.undo_btn._palette["surface"], light["surface"])
        win.toggle_theme()
        app = _app()
        app.processEvents()
        dark = qtheme.PALETTES["dark"]
        self.assertEqual(dialog.palette["surface"], dark["surface"])
        self.assertEqual(dialog.undo_btn._palette["surface"], dark["surface"])
        self.assertEqual(dialog.close_btn._palette["surface"], dark["surface"])
        self.assertEqual(dialog.dialogs._palette["surface"], dark["surface"])
        self.assertEqual(dialog.batch_list.itemDelegate().base, dark["surface_container_low"])
        dialog.close()
        win.close()


if __name__ == "__main__":
    unittest.main()
