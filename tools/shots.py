"""离屏截图工具：给文档与改前改后对比出图。

同一次运行只出一张图，缩放必须由父进程设好环境变量，所以 150% 那一张
自己再投一次子进程（``QT_SCALE_FACTOR`` 必须在 ``QApplication`` 之前）。

    python tools/shots.py --out build/base_light.png
    python tools/shots.py --theme dark --out build/base_dark.png
    python tools/shots.py --width 860 --out build/base_narrow.png
    python tools/shots.py --scale 1.5 --out build/base_150.png

扫描是只读的：只摆出结果表，不动任何文件。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEFAULT_MUSIC = "C:/Data/Cindy_Projects/Lx_Songs"


def _pump(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def _wait(app, pred, timeout: float = 20.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if pred():
            return True
        time.sleep(0.03)
    return False


def shoot(out: Path, *, theme: str, width: int, height: int, music: str) -> Path:
    from PySide6.QtWidgets import QApplication

    from song_sorter import qgui

    folder = Path(tempfile.mkdtemp(prefix="sas-shots-"))
    qgui.CONFIG_DIR = folder
    qgui.CONFIG_FILE = folder / "config.json"

    app = QApplication.instance() or QApplication(sys.argv[:1])
    win = qgui.MainWindow()
    win.resize(width, height)
    win.show()
    if theme == "dark" and win.theme_name != "dark":
        win.toggle_theme()
    _pump(app, 0.3)

    if Path(music).is_dir():
        win.folder_edit.setText(str(Path(music)))
        win.scan()
        _wait(app, lambda: not win.busy and win.items)
        _pump(app, 0.6)

    out.parent.mkdir(parents=True, exist_ok=True)
    # 优先抓屏幕上的真实像素：win.grab() 在某些会话里拿不到字体，会全是豆腐块
    screen = app.primaryScreen()
    pixmap = screen.grabWindow(win.winId()) if screen is not None else QPixmap()
    if pixmap.isNull():
        pixmap = win.grab()
    pixmap.save(str(out))
    win.close()
    print(f"{out}  {pixmap.width()}x{pixmap.height()}  dpr={pixmap.devicePixelRatio()}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--theme", choices=["light", "dark"], default="light")
    parser.add_argument("--width", type=int, default=1180)
    parser.add_argument("--height", type=int, default=820)
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--music", default=DEFAULT_MUSIC)
    parser.add_argument("--child", action="store_true", help="内部用：已在设定缩放后执行")
    args = parser.parse_args(argv)
    out = Path(args.out)

    if args.scale != 1.0 and not args.child:
        env = dict(os.environ)
        env["QT_SCALE_FACTOR"] = f"{args.scale:g}"
        cmd = [sys.executable, str(Path(__file__)), *sys.argv[1:], "--child"]
        return subprocess.call(cmd, env=env)

    shoot(
        out,
        theme=args.theme,
        width=args.width,
        height=args.height,
        music=args.music,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
