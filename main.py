#!/usr/bin/env python
"""启动入口：双击 / 无参数 -> 图形界面；带路径 -> 命令行预演。"""

import sys

from song_sorter.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
