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


def main() -> int:
    import PyInstaller.__main__

    # PyInstaller 以项目根为工作目录，main.py 与 spec 都落在根下
    os.chdir(ROOT)

    print(f"构建 GUI: {GUI_NAME}.exe")
    PyInstaller.__main__.run([
        str(ROOT / "main.py"),
        "--onefile",
        "--windowed",
        "--name", GUI_NAME,
        "--noconfirm",
    ])

    print(f"构建 CLI: {CLI_NAME}.exe")
    PyInstaller.__main__.run([
        str(ROOT / "main.py"),
        "--onefile",
        "--console",
        "--name", CLI_NAME,
        "--noconfirm",
    ])

    print(f"完成：dist/{GUI_NAME}.exe 与 dist/{CLI_NAME}.exe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
