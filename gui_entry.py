"""图形版入口：只认一个可选文件夹与 ``--version``。

刻意不 import ``argparse`` 和 ``song_sorter.cli``：图形版启动不陪命令行解析器走一遍，
命令行模块出问题时也不该拖住窗口。打包时这是 ``--windowed`` 那条入口。
"""

from __future__ import annotations

import sys
from pathlib import Path


def _say(text: str) -> None:
    """窗口版没有 stdout，打印前先确认目的地还在。"""
    if sys.stdout is not None:
        print(text)


def _folder_from(args: list[str]) -> str | None:
    """取第一个存在的目录当作起始文件夹；文件路径忽略，避免拖一个 mp3 就报错。"""
    for arg in args:
        if arg.startswith("-"):
            continue
        path = Path(arg).expanduser()
        if path.is_dir():
            return str(path.resolve())
    return None


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if "--version" in args or "-V" in args:
        from song_sorter import __version__

        _say(f"专辑整理器 {__version__}")
        return 0

    from song_sorter.qgui import run_gui

    return run_gui(_folder_from(args))


if __name__ == "__main__":
    raise SystemExit(main())
