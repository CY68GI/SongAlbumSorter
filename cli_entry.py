"""命令行版入口：配好输出编码，交给 ``song_sorter.cli``。

不 import 任何 Qt 模块，纯控制台会话里也能跑。打包时这是 ``--console`` 那条入口。
"""

from __future__ import annotations

import sys


def _utf8(stream) -> None:
    """Windows 控制台默认代码页会把中文变成问号；这里统一成 UTF-8 且不因个别字符报错。"""
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is None:
        return
    try:
        reconfigure(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        pass


def main(argv: list[str] | None = None) -> int:
    _utf8(sys.stdout)
    _utf8(sys.stderr)
    from song_sorter.cli import main as cli_main

    return cli_main(list(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    raise SystemExit(main())
