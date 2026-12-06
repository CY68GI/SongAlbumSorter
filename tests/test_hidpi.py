"""150% 缩放与键盘遍历的自检（`m3-redesign` 5.4）。

两件事分开验：
* 键盘：Tab 顺序与视觉顺序一致（路径 -> 扫描 -> 选项 -> 表格 -> 主操作 -> 应用栏）。
* 缩放：在 150% 的独立进程里跑一遍窗口，确认行高/图标/圆角没有被二次放大，
  图标按设备像素比出图（20dp 的图标在 1.5x 上画成 30px 的位图）。

缩放必须在 `QApplication` 之前设环境变量，所以这一项用子进程跑本文件的 --probe。

    python -m unittest tests.test_hidpi
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from song_sorter import qgui  # noqa: E402


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _isolated_config() -> None:
    """别动用户真实的 %APPDATA%/SongAlbumSorter/config.json。"""
    folder = Path(tempfile.mkdtemp(prefix="sas-hidpi-"))
    qgui.CONFIG_DIR = folder
    qgui.CONFIG_FILE = folder / "config.json"


class TabOrderTest(unittest.TestCase):
    def test_tab_order_follows_visual_order(self) -> None:
        app = _app()
        _isolated_config()
        win = qgui.MainWindow()
        win.show()
        app.processEvents()

        watched = [
            win.folder_edit,
            win.pick_btn,
            win.scan_btn,
            win.structure_box,
            win.conflict_box,
            win.unknown_box,
            win.batch_edit,
            win.lyrics_switch,
            win.select_all,
            win.table,
            win.open_btn,
            win.records_text_btn,
            win.fab,
            win.theme_btn,
            win.records_btn,
            win.more_btn,
        ]

        chain: list[int] = []
        widget = win.folder_edit
        for _ in range(400):
            chain.append(id(widget))
            widget = widget.nextInFocusChain()
            if widget is win.folder_edit:
                break
        positions = []
        for target in watched:
            self.assertIn(id(target), chain, f"{target} 不在焦点链里")
            positions.append(chain.index(id(target)))
        self.assertEqual(positions, sorted(positions), "Tab 顺序与视觉顺序不一致")

        win.close()
        app.processEvents()

    def test_text_fields_forward_focus_to_their_edit(self) -> None:
        app = _app()
        _isolated_config()
        win = qgui.MainWindow()
        win.show()
        app.processEvents()
        win.folder_edit.setFocus()
        app.processEvents()
        # 容器拿到焦点后要把焦点交给内部输入框，否则标注浮不起来
        self.assertTrue(win.folder_edit.hasFocus() or win.folder_edit.edit.hasFocus())
        win.close()
        app.processEvents()


def _probe() -> int:
    """在 150% 缩放的独立进程里检查一遍（只在子进程里跑）。"""
    from PySide6.QtWidgets import QApplication as App

    from song_sorter import m3widgets, qicons

    app = App(sys.argv)
    _isolated_config()
    scale = app.primaryScreen().devicePixelRatio()
    assert abs(scale - 1.5) < 1e-6, f"没拿到 150% 缩放：{scale}"

    win = qgui.MainWindow()
    win.resize(1180, 760)
    win.show()
    app.processEvents()

    assert abs(win.devicePixelRatioF() - 1.5) < 1e-6, win.devicePixelRatioF()
    # 逻辑尺寸不该被二次放大
    assert win.app_bar.height() == 64, win.app_bar.height()
    assert win.bottom_bar.height() == 80, win.bottom_bar.height()
    # FAB 可见形状 56dp，控件含 5dp 焦点带（设计 D5）
    assert win.fab.body_rect().height() == 56, win.fab.body_rect().height()
    row_height = win.table.verticalHeader().defaultSectionSize()
    assert row_height == m3widgets.ROW_HEIGHT, row_height
    # 行高是 48 的整数倍时才谈得上"行不糊"
    for widget in (win.pick_btn, win.scan_btn):
        assert widget.body_rect().height() == 40, (widget, widget.body_rect().height())

    # 图标按设备像素比出图：20dp -> 30px，圆角本身还是逻辑值
    pixmap = qicons.pixmap("refresh", 20, "#000000", scale)
    assert pixmap.devicePixelRatio() == 1.5, pixmap.devicePixelRatio()
    assert pixmap.width() == 30 and pixmap.height() == 30, (pixmap.width(), pixmap.height())
    # 窗口图标同样是高清渲染
    assert win.windowIcon().availableSizes(), "窗口图标为空"
    from song_sorter import appicon

    icon_pixmap = appicon.pixmap(int(round(32 * scale)))
    assert icon_pixmap.devicePixelRatio() == scale, icon_pixmap.devicePixelRatio()
    assert icon_pixmap.width() == 48, icon_pixmap.width()

    # 1.5x 下首屏照样画完（不崩、不空白）
    win.grab()
    win.close()
    print("PROBE OK")
    return 0


class HiDpiTest(unittest.TestCase):
    def test_window_at_150_percent(self) -> None:
        import subprocess

        env = dict(os.environ)
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["QT_SCALE_FACTOR"] = "1.5"
        result = subprocess.run(
            [sys.executable, str(Path(__file__)), "--probe"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=180,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"150% 缩放自检失败：\n{result.stdout}\n{result.stderr}",
        )
        self.assertIn("PROBE OK", result.stdout)


if __name__ == "__main__":
    if "--probe" in sys.argv:
        raise SystemExit(_probe())
    unittest.main()
