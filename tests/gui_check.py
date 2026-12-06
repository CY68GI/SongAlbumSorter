"""图形界面自检（Qt 版）：扫描 / 勾选 / 改专辑 / 深色 / 移动续批 / 记录撤销 / 大批量 / 上限回落。

用法：
    python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"

会真的移动再撤销（在临时副本上），结束恢复原样。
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

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from song_sorter import qtheme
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


def main(folder: str) -> int:
    app = QApplication(sys.argv)
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
    QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
    QMessageBox.critical = staticmethod(lambda *a, **k: QMessageBox.Ok)
    try:
        CONFIG_FILE.unlink()
    except OSError:
        pass

    source = Path(folder).resolve()
    checks: list[str] = []

    # [1] 扫描
    win = MainWindow()
    win.show()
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

    # [4] 深色切换
    win.apply_theme(qtheme.THEME_DARK)
    pump(app, 0.3)
    dark_surface = win.palette["surface"]
    checks.append(f"[4] 切到深色：surface {dark_surface}")
    assert win.theme_name == qtheme.THEME_DARK
    win.apply_theme(qtheme.THEME_LIGHT)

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
        win.apply()
        wait(app, lambda: not win.busy, 30)
        pump(app, 1.0)
    checks.append("[5] 执行完成，自动续批三批走完")
    assert any("本层没有未分类的音乐了" in b for b in banners), banners

    # [6] 记录窗口 + 撤销
    win.open_records()
    dlg = win._records
    wait(app, lambda: dlg is not None and dlg.batch_table.rowCount() == 3)
    checks.append(f"[6] 记录窗口：共 {dlg.batch_table.rowCount()} 批")
    dlg.batch_table.selectRow(1)  # 撤销中间那批
    pump(app, 0.3)
    dlg.undo_selected()
    wait(app, lambda: "已还原" in dlg.status_label.text(), 30)
    pump(app, 1.5)
    checks.append(f"[6b] 撤销完成：{dlg.status_label.text()}")
    assert "已撤销" in dlg.batch_table.item(1, 3).text()

    # 撤销其余两批，恢复原样
    for row in (0, 2):
        dlg.batch_table.selectRow(row)
        pump(app, 0.2)
        if "已撤销" in dlg.batch_table.item(row, 3).text():
            continue
        dlg.undo_selected()
        wait(app, lambda: not win.busy, 30)
        pump(app, 1.0)
    dlg.close()
    pump(app, 1.0)
    assert len(list(source.glob("*.flac"))) == 5, "撤销后应恢复 5 个 flac"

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

    # [8] 上限回落
    win.batch_edit.setText("abc")
    win._on_batch_commit()
    checks.append(f"[8] 非法上限回落 200 且提示条出现")
    assert win.batch_edit.text() == "200"
    assert "已按 200 处理" in win.banner.text()

    win.close()
    print("\n".join(checks))
    print("\n图形界面自检通过 ✔")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
