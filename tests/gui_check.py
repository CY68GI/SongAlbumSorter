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
from song_sorter import records as records_module  # noqa: E402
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


def click_row(app: App, iid: str, column: str = gui.COL_SELECT) -> None:
    bbox = app.tree.bbox(iid, column)
    assert bbox, "行不在可视区域"
    x, y, w, h = bbox
    cx, cy = x + w // 2, y + h // 2
    app.tree.event_generate("<ButtonPress-1>", x=cx, y=cy)
    app.tree.event_generate("<ButtonRelease-1>", x=cx, y=cy)


def bulk_render_check(root: tk.Tk, app: App) -> None:
    """[8] 大批结果分批插入，且插入途中再刷新不会产生重复行。"""
    from bench_render import make_library

    bulk = Path(tempfile.mkdtemp(prefix="sorter_bulk_"))
    try:
        lib = make_library(bulk / "lib", 450)
        app.batch_var.set("450")
        app._on_batch_commit()
        app.folder_var.set(str(lib))
        app.scan()
        assert wait_until(root, lambda: app.items and not app.busy, 120), "大批扫描超时"
        assert len(app.items) == 450, len(app.items)

        # 插入链正跑着的时候再刷新一次：重入必须中断旧链，不能插出重复行。
        app.refresh()
        first = app.tree.get_children()[0]
        click_row(app, first)
        assert wait_until(root, lambda: len(app.tree.get_children()) == 450, 60), "分批填充超时"
        pump(root, 0.2)

        rows = app.tree.get_children()
        assert len(rows) == 450, len(rows)
        assert len(set(rows)) == 450, "有重复行"
        assert len(app.row_items) == 450, len(app.row_items)
        assert app.row_items["row0"].enabled is False, "重入后勾选状态丢了"
        print(f"[8] 450 行分批插入完成：{len(rows)} 行无重复，行内勾选状态正确")

        # 改上限不截断当前结果：只影响下一次取批
        app.batch_var.set("50")
        app._on_batch_commit()
        pump(root, 0.1)
        assert len(app.tree.get_children()) == 450, "改上限把当前结果截断了"
        app.next_batch()
        assert wait_until(root, lambda: not app.busy and len(app.items) == 50, 60), "下一批不是 50"
        assert app.summary_var.get().startswith("本批 50 / 根层共 450"), app.summary_var.get()
        print(f"[9] 上限改为 50 后行数不变，下一批：{app.summary_var.get()}")

        # 非法上限回落到 200，并挂提示条
        for raw in ("0", "abc", "5000", "-5"):
            app.batch_var.set(raw)
            app._on_batch_commit()
            pump(root, 0.05)
            assert app.batch_var.get() == "200", raw
            assert "已按 200 处理" in app.banner_var.get(), app.banner_var.get()
            assert len(app.tree.get_children()) == 50, "回落时动了表格"
        print("[10] 0 / abc / 5000 / -5 均回落 200 且不动表格")
    finally:
        shutil.rmtree(bulk, ignore_errors=True)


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
    banners: list[str] = []
    gui.messagebox.askyesno = lambda *a, **k: True  # type: ignore[assignment]
    records_module.messagebox.askyesno = lambda *a, **k: True  # type: ignore[assignment]
    gui.messagebox.showinfo = lambda *a, **k: dialogs.append(str(a[-1]))  # type: ignore[assignment]
    gui.messagebox.showwarning = lambda *a, **k: dialogs.append(str(a[-1]))  # type: ignore[assignment]
    gui.messagebox.showerror = lambda *a, **k: dialogs.append("错误：" + str(a[-1]))  # type: ignore[assignment]

    root = tk.Tk()
    try:
        app = App(root, initial_folder=str(work))
        _show_banner = app.show_banner

        def record_banner(text: str, seconds: int = 6) -> None:
            banners.append(text)
            _show_banner(text, seconds)

        app.show_banner = record_banner  # type: ignore[assignment]
        # 从全量开始，免得上次运行留下的每批数量把这一次的批次切碎
        app.batch_var.set("200")
        app._on_batch_commit()
        app.scan()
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
        shown = app.column_value(target_iid, gui.COL_TARGET)
        assert "手工改名／测试" in shown, shown
        print(f"[3] 双击改专辑名 -> 目标：{shown}")

        # 深色 / 浅色
        app.set_theme(theme.THEME_DARK)
        pump(root, 0.5)
        assert app.theme_name == theme.THEME_DARK
        assert root.cget("background") == app.palette["bg"]
        assert "theme" in gui.CONFIG_FILE.read_text(encoding="utf-8")
        print(
            f"[4] 切到深色：背景 {app.palette['bg']}，"
            f"待移动行底色 {app.tree.tag_configure('move', 'background')}"
        )
        app.set_theme(theme.THEME_LIGHT)
        pump(root, 0.5)
        assert app.theme_name == theme.THEME_LIGHT
        print("[5] 切回浅色正常")

        # 执行：每一批都要确认一次，批次之间自动续扫
        for _ in range(20):
            if "本层没有未分类的音乐了" in banners:
                break
            if not any(i.status == "move" for i in app.items):
                pump(root, 0.4)
                continue
            app.apply()
            assert wait_until(
                root, lambda: not app.busy and len(banners) > 0, 20
            ), "执行超时"
            pump(root, 0.2)
        assert any(b.startswith("已移动") for b in banners), "没有移动成功提示"
        assert wait_until(root, lambda: "本层没有未分类的音乐了" in banners, 30), "没有整理完毕提示"
        moved = list(work.rglob("*.flac"))
        assert moved, "没有移动任何文件"
        assert (work / "手工改名／测试").is_dir(), "没有生成清洗后的文件夹"
        assert not list(work.glob("*.flac")), "根层还有残留"
        print(f"[6] 执行完成：{[b for b in banners if b.startswith('已移动')][-1]}；"
              f"续批后提示「本层没有未分类的音乐了」")

        # 撤销：走记录窗口，按批次撤销
        app.open_records()
        window = app._records
        assert window is not None, "记录窗口没打开"
        pump(root, 0.3)
        batch_rows = window.batch_tree.get_children()
        assert len(batch_rows) == 1, batch_rows
        window.batch_tree.selection_set(batch_rows[0])
        pump(root, 0.3)
        assert len(window.detail_tree.get_children()) == 10, len(window.detail_tree.get_children())
        assert "记录" in window.hint_var.get() or "批" in window.hint_var.get()
        print(f"[7] 记录窗口：{window.hint_var.get()}；明细 {len(window.detail_tree.get_children())} 条")
        window.undo_selected()
        assert wait_until(root, lambda: "已还原" in window.status_var.get() and not app.busy, 20), "撤销超时"
        pump(root, 0.5)
        state = window.batch_tree.item(window.batch_tree.get_children()[0], "values")[3]
        assert "已撤销" in state, state
        assert "disabled" in window.undo_btn.state(), "已撤销的批次还能再撤销"
        assert list(work.glob("*.flac")), "文件没有回到原位"
        print(f"[7b] 撤销完成：{window.status_var.get()}；批次状态「{state}」")
        window.destroy()
        pump(root, 0.3)
        assert app._records is None, "关窗后没有释放"

        bulk_render_check(root, app)
    finally:
        root.destroy()
        if backup is not None:
            gui.CONFIG_FILE.write_text(backup, encoding="utf-8")
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n图形界面自检通过 ✔")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
