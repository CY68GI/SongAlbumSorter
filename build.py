"""构建脚本：从 __version__ 拼出带版本号的产物名，调用 PyInstaller 打包。

用法：
    python build.py            # 在项目根运行
    python <项目根>/build.py    # 从任意目录运行（脚本会自动切到项目根）

产物：
    dist/SongAlbumSorter-<版本>.exe
    dist/SongAlbumSorter-<版本>-cli.exe
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# 保证在任意目录调用都能导入 song_sorter（版本号唯一来源）
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from song_sorter import __version__  # noqa: E402

GUI_NAME = f"SongAlbumSorter-{__version__}"
CLI_NAME = f"SongAlbumSorter-{__version__}-cli"

ICON_PATH = ROOT / "build" / "app-icon.ico"

# 两条入口各管一件事：图形版不带命令行解析器，命令行版不带 Qt。
GUI_ENTRY = "gui_entry.py"
CLI_ENTRY = "cli_entry.py"


def ensure_icon() -> Path | None:
    """打包前生成多尺寸 .ico（与运行时窗口图标同源），失败则退回默认图标。"""
    try:
        from tools import gen_icon

        return gen_icon.write_ico(ICON_PATH)
    except Exception as exc:  # noqa: BLE001  图标缺失不该挡住打包
        print(f"警告：图标生成失败（{exc}），将使用 PyInstaller 默认图标")
        return None


def main() -> int:
    import PyInstaller.__main__

    # PyInstaller 以项目根为工作目录，入口脚本与 spec 都落在根下
    os.chdir(ROOT)

    icon = ensure_icon()
    icon_args = ["--icon", str(icon)] if icon else []

    print(f"构建 GUI: {GUI_NAME}.exe")
    PyInstaller.__main__.run([
        str(ROOT / GUI_ENTRY),
        "--onefile",
        "--windowed",
        "--name", GUI_NAME,
        "--noconfirm",
        *icon_args,
    ])

    print(f"构建 CLI: {CLI_NAME}.exe")
    PyInstaller.__main__.run([
        str(ROOT / CLI_ENTRY),
        "--onefile",
        "--console",
        "--name", CLI_NAME,
        "--noconfirm",
        *icon_args,
    ])

    print(f"完成：dist/{GUI_NAME}.exe 与 dist/{CLI_NAME}.exe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
