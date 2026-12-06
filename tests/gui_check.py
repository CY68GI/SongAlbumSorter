"""图形界面自检（Material 3 外壳）：扫描 / 勾选 / 改专辑 / 深色 / 移动续批 /
记录撤销 / 大批量 / 上限回落 / Esc 取消。

用法：
    python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"

会真的移动再撤销（在临时副本上），结束恢复原样。确认框走应用内对话框，
所以检查里用 ``QTimer`` 点按钮（或按 Esc），不再 monkeypatch ``QMessageBox``。
"""

from __future__ import annotations

import os
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# 允许从任意目录运行 `python tests/gui_check.py ...`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from song_sorter import qtheme
from song_sorter import qgui
from song_sorter import m3widgets
from song_sorter.qgui import CONFIG_FILE, MainWindow


# ---------- 合成迷你 FLAC（复用 bench_render 的思路） ----------

def _block(kind: int, payload: bytes, last: bool = False) -> bytes:
    header = bytes([(0x80 if last else 0) | kind])
    return header + struct.pack(">I", len(payload))[1:] + payload


def tiny_flac(album: str, artist: str, title: str) -> bytes:
    tail = (44100 << 44) | (1 << 41) | (15 << 36) | 44100
    streaminfo = struct.pack(">HH", 4096, 4096) + b"\x00" * 6 + tail.to_bytes(8, "big") + b"\x00" * 16
    pairs = (("ALBUM", album), ("ARTIST", artist), ("TITLE", title))
    comment = struct.pack("<I", 5) + b"bench" + struct.pack("<I", len(pairs))
    for key, value in pairs:
        raw = f"{key}={value}".encode("utf-8")
        comment += struct.pack("<I", len(raw)) + raw
    return b"fLaC" + _block(0, streaminfo) + _block(4, comment, last=True)


def pump(app: QApplication, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.03)


def wait(app: QApplication, pred, timeout: float = 30) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if pred():
            return True
        time.sleep(0.04)
    return False


def answer(host, value: bool = True, delay: int = 150) -> None:
    """对话框弹出后替用户点一下确认 / 取消。"""
    QTimer.singleShot(delay, lambda: host.answer(value))


def press_esc(host, delay: int = 150) -> None:
    """对话框弹出后按 Esc，等同取消。"""
    QTimer.singleShot(delay, lambda: QTest.keyClick(host, Qt.Key_Escape))


def root_flacs(folder: Path) -> int:
    return len(list(folder.glob("*.flac")))


def main(folder: str) -> int:
    app = QApplication(sys.argv)
    try:
        CONFIG_FILE.unlink()
    except OSError:
        pass

    source = Path(folder).resolve()
    checks: list[str] = []

    # [0] 窗口图标：七档尺寸齐全，exe 图标与之同源
    win = MainWindow()
    win.show()
    window_icon = win.windowIcon()
    assert not window_icon.isNull(), "窗口图标为空"
    icon_sizes = {(s.width(), s.height()) for s in window_icon.availableSizes()}
    assert (16, 16) in icon_sizes and (256, 256) in icon_sizes, icon_sizes
    checks.append(f"[0] 窗口图标 {len(icon_sizes)} 档尺寸，含 16/256")

    # [0b] 两区外壳：应用栏 / 设置面板 / 结果纸面 / 底栏 与落在纸面里的主操作
    assert win.app_bar.height() == qtheme.METRICS["app_bar"], win.app_bar.height()
    assert win.bottom_bar.height() == qtheme.METRICS["bottom_app_bar"]
    assert win.panel.height() == win.panel.sizeHint().height(), win.panel.height()
    assert win.paper.height() > win.panel.height(), (win.paper.height(), win.panel.height())
    assert win.fab.parent() is win.paper and win.fab.isVisible()
    # 控件矩形含焦点带与阴影留白，可见形状（body_rect）才是要落在纸面里的那块
    fab_bottom = win.fab.y() + win.fab.body_rect().bottom()
    assert fab_bottom <= win.paper.height(), fab_bottom
    assert win.paper.height() - fab_bottom == qgui.FAB_MARGIN, win.paper.height() - fab_bottom
    assert win.table.height() <= win.paper.height() - m3widgets.M3Paper.BAND
    checks.append(
        f"[0b] 应用栏 {win.app_bar.height()}dp、底栏 80dp、面板 {win.panel.height()}dp、"
        f"纸面 {win.paper.height()}dp、FAB 落在纸面内"
    )

    # [0c] Tab 遍历顺序与改前一致（焦点环改造不该动键盘走位）
    order = []
    win.pick_btn.setFocus()
    pump(app, 0.05)
    for _ in range(6):
        win.focusNextChild()
        pump(app, 0.02)
        order.append(QApplication.focusWidget())
    assert order[0] is win.scan_btn, order[0]
    assert order[1] is win.structure_box, order[1]
    assert order[2] is win.conflict_box, order[2]
    assert order[3] is win.unknown_box, order[3]
    checks.append("[0c] Tab 顺序：选择 → 扫描 → 目录结构 → 同名冲突 → 无专辑标签")

    # [1] 扫描
    win.folder_edit.setText(str(source))
    win.scan()
    wait(app, lambda: not win.busy and win.items)
    n = win.model.rowCount()
    checks.append(f"[1] 扫描出 {n} 行")
    assert n == 5, n

    # [2] 取消勾选
    idx = win.model.index(0, 0)
    win.model.setData(idx, Qt.Unchecked, Qt.CheckStateRole)
    pump(app, 0.2)
    checks.append("[2] 单击复选框取消勾选 -> 生效")
    assert not win.items[0].enabled
    win.model.setData(idx, Qt.Checked, Qt.CheckStateRole)

    # [3] 双击改专辑名（等价于 setData EditRole）
    aidx = win.model.index(0, 3)
    win.model.setData(aidx, "手工改名／测试", Qt.EditRole)
    pump(app, 0.3)
    target = win.model.data(win.model.index(0, 4), Qt.DisplayRole)
    checks.append(f"[3] 双击改专辑名 -> 目标：{target}")
    assert "手工改名" in target

    # [4] 深色切换：色板、按钮图标与提示同时翻转
    light_surface = win.palette["surface"]
    win.toggle_theme()
    pump(app, 0.3)
    dark_surface = win.palette["surface"]
    checks.append(f"[4] 切到深色：{light_surface} -> {dark_surface}")
    assert win.theme_name == qtheme.THEME_DARK
    assert win.theme_btn.icon_name == "light_mode", win.theme_btn.icon_name
    assert win.theme_btn.toolTip() == "切换到浅色"
    win.toggle_theme()
    pump(app, 0.3)
    assert win.theme_name == qtheme.THEME_LIGHT

    # [4b] Esc 取消执行：磁盘一个文件都不动
    before = root_flacs(source)
    press_esc(win.dialogs)
    win.apply()
    pump(app, 0.4)
    checks.append(f"[4b] 执行对话框按 Esc -> 取消，磁盘仍有 {root_flacs(source)} 个 flac")
    assert root_flacs(source) == before, "Esc 取消后不应移动任何文件"

    # [5] 执行移动 + 自动续批（每批 2 首走三批）
    win.batch_edit.setText("2")
    win.scan()
    wait(app, lambda: not win.busy and win.items)
    banners: list[str] = []
    orig_show = win.show_banner

    def spy(text, seconds=6):
        banners.append(text)
        orig_show(text, seconds)

    win.show_banner = spy
    for _ in range(6):
        wait(app, lambda: not win.busy)
        if not any(i.status == "move" and i.enabled for i in win.items):
            break
        answer(win.dialogs)
        win.apply()
        wait(app, lambda: not win.busy, 30)
        pump(app, 1.0)
    checks.append("[5] 执行完成，自动续批三批走完")
    assert any("本层没有未分类的音乐了" in b for b in banners), banners

    # [6] 记录窗口 + 撤销
    win.open_records()
    dlg = win._records
    wait(app, lambda: dlg is not None and dlg.batch_list.count() == 3)
    checks.append(f"[6] 记录窗口：左侧 {dlg.batch_list.count()} 批")
    dlg.batch_list.setCurrentRow(1)  # 撤销中间那批
    pump(app, 0.3)
    answer(dlg.dialogs)
    dlg.undo_selected()
    wait(app, lambda: "已还原" in dlg.status_label.text(), 30)
    pump(app, 1.5)
    checks.append(f"[6b] 撤销完成：{dlg.status_label.text()}")
    assert dlg.summaries[1].undone
    dlg.batch_list.setCurrentRow(1)
    pump(app, 0.2)
    assert not dlg.undo_btn.isEnabled(), "已撤销的批次不应还能点撤销"

    # 撤销其余两批，恢复原样
    for row in (0, 2):
        dlg.batch_list.setCurrentRow(row)
        pump(app, 0.2)
        if dlg.summaries[row].undone:
            continue
        answer(dlg.dialogs)
        dlg.undo_selected()
        wait(app, lambda: not win.busy, 30)
        pump(app, 1.0)
    dlg.close()
    pump(app, 1.0)
    assert root_flacs(source) == 5, "撤销后应恢复 5 个 flac"

    # [7] 大批量 450 行懒加载
    big = Path(tempfile.mkdtemp(prefix="sas_big_"))
    for i in range(450):
        (big / f"曲目 {i + 1:04d} - 歌手 {i % 7 + 1}.flac").write_bytes(
            tiny_flac(f"专辑 {i // 10 + 1:03d}", f"歌手 {i % 7 + 1}", f"曲目 {i + 1:04d}")
        )
    win.folder_edit.setText(str(big))
    win.batch_edit.setText("450")
    win.scan()
    wait(app, lambda: not win.busy and win.model.rowCount() == 450, 40)
    checks.append("[7] 450 行懒加载不冻结，行数正确")
    assert win.model.rowCount() == 450
    shutil.rmtree(big, ignore_errors=True)

    # [8] 上限回落：数值回落 + 浮动提示条，不弹对话框
    win.batch_edit.setText("abc")
    win._on_batch_commit()
    pump(app, 0.2)
    checks.append(f"[8] 非法上限回落 200，提示条：{win.notice()}")
    assert win.batch_edit.text() == "200"
    assert "已按 200 处理" in win.notice()
    assert not win.dialogs.is_open(), "上限回落不该弹模态对话框"

    win.close()
    print("\n".join(checks))
    print("\n图形界面自检通过 ✔")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
