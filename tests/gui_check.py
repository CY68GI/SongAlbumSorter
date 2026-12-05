"""手动运行的图形界面自检（需要桌面环境，不属于单元测试）。

用法：
    python tests/gui_check.py "C:/某个测试文件夹"

它会真的移动文件，最后再撤销，所以请用一个测试专用文件夹。
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from song_sorter import gui, theme  # noqa: E402
from song_sorter.gui import App  # noqa: E402


def pump(root: tk.Tk, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def wait_until(root: tk.Tk, predicate, timeout: float = 10.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        root.update()
        if predicate():
            return True
        time.sleep(0.03)
    return False


def click_row(app: App, iid: str, column: str = "#1") -> None:
    bbox = app.tree.bbox(iid, column)
    assert bbox, "行不在可视区域"
    x, y, w, h = bbox
    cx, cy = x + w // 2, y + h // 2
    app.tree.event_generate("<ButtonPress-1>", x=cx, y=cy)
    app.tree.event_generate("<ButtonRelease-1>", x=cx, y=cy)


def main() -> int:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    tmp = tempfile.mkdtemp(prefix="sorter_gui_")
    work = Path(tmp)
    if source:
        for item in Path(source).iterdir():
            if item.is_file() and item.suffix.lower() in {".flac", ".lrc", ".mp3"}:
                shutil.copy2(item, work / item.name)
    if not any(work.iterdir()):
        raise SystemExit("测试文件夹是空的")

    backup = gui.CONFIG_FILE.read_text(encoding="utf-8") if gui.CONFIG_FILE.exists() else None

    dialogs: list[str] = []
    gui.messagebox.askyesno = lambda *a, **k: True  # type: ignore[assignment]
    gui.messagebox.showinfo = lambda *a, **k: dialogs.append(str(a[-1]))  # type: ignore[assignment]
    gui.messagebox.showwarning = lambda *a, **k: dialogs.append(str(a[-1]))  # type: ignore[assignment]
    gui.messagebox.showerror = lambda *a, **k: dialogs.append("错误：" + str(a[-1]))  # type: ignore[assignment]

    root = tk.Tk()
    try:
        app = App(root, initial_folder=str(work))
        assert wait_until(root, lambda: not app.busy and app.items), "扫描超时"
        total = len(app.items)
        print(f"[1] 扫描到 {total} 首，摘要：{app.summary_var.get()}")

        # 取消第一行的勾选
        first = app.tree.get_children()[0]
        click_row(app, first)
        pump(root, 0.45)
        assert app.row_items[first].enabled is False, "点击复选框没有生效"
        assert app.summary_var.get().count("待移动") == 1
        print("[2] 单击复选框取消勾选 -> 生效")
        click_row(app, first)
        pump(root, 0.45)
        assert app.row_items[first].enabled is True

        # 改专辑名
        target_iid = app.tree.get_children()[1] if total > 1 else first
        app._begin_edit(target_iid)
        pump(root, 0.2)
        app._editor.delete(0, "end")
        app._editor.insert(0, "手工改名/测试")
        app._commit_edit()
        pump(root, 0.3)
        shown = app.tree.item(target_iid, "values")[4]
        assert "手工改名／测试" in shown, shown
        print(f"[3] 双击改专辑名 -> 目标：{shown}")

        # 深色 / 浅色
        app.dark_var.set(True)
        app.toggle_theme()
        pump(root, 0.5)
        assert app.theme_name == theme.THEME_DARK
        assert root.cget("background") == app.palette["bg"]
        assert "theme" in gui.CONFIG_FILE.read_text(encoding="utf-8")
        print(
            f"[4] 切到深色：背景 {app.palette['bg']}，"
            f"待移动行底色 {app.tree.tag_configure('move', 'background')}"
        )
        app.dark_var.set(False)
        app.toggle_theme()
        pump(root, 0.5)
        assert app.theme_name == theme.THEME_LIGHT
        print("[5] 切回浅色正常")

        # 执行
        app.apply()
        assert wait_until(root, lambda: dialogs and not app.busy, 15), "执行超时"
        print(f"[6] 执行完成：{dialogs[-1].splitlines()[0]}")
        moved = list(work.rglob("*.flac"))
        assert moved, "没有移动任何文件"
        assert (work / "手工改名／测试").is_dir(), "没有生成清洗后的文件夹"

        # 撤销
        app.undo()
        assert wait_until(root, lambda: len(dialogs) >= 2 and not app.busy, 15), "撤销超时"
        pump(root, 0.6)
        print(f"[7] 撤销完成：{dialogs[-1].splitlines()[0]}")
        assert list(work.glob("*.flac")), "文件没有回到原位"
    finally:
        root.destroy()
        if backup is not None:
            gui.CONFIG_FILE.write_text(backup, encoding="utf-8")
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n图形界面自检通过 ✔")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
