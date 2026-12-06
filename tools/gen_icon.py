"""生成图标派生文件：打包用的多尺寸 ``.ico`` 与 README 用的预览图。

图案本身由 :func:`song_sorter.appicon.paint` 绘制，这里只负责把渲染结果拼进容器，
所以窗口图标与 exe 图标永远是同一种画法。

``.ico`` 容器用手写（ICONDIR + ICONDIRENTRY + PNG 载荷），只用标准库，
不引入 Pillow 之类的依赖。

用法：
    python tools/gen_icon.py           # 写 build/app-icon.ico 与 docs/icon-preview.png
    python tools/gen_icon.py --ico build/app-icon.ico
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ICO_PATH = ROOT / "build" / "app-icon.ico"
PREVIEW_PATH = ROOT / "docs" / "icon-preview.png"

# exe 内嵌必须覆盖 16/32/48/256，其余档位给窗口与任务栏用。
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
PREVIEW_SIZES = (256, 48, 32, 16)


def _png_bytes(size: int, theme: str) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray

    from song_sorter import appicon

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.WriteOnly)
    appicon.image(size, theme).save(buffer, "PNG")
    buffer.close()
    return bytes(data)


def write_ico(path: Path = ICO_PATH, sizes: tuple[int, ...] = ICO_SIZES,
              theme: str = "light") -> Path:
    """按给定尺寸写一个 PNG 压缩的多尺寸 .ico。"""
    payloads = [(size, _png_bytes(size, theme)) for size in sizes]

    header = struct.pack("<HHH", 0, 1, len(payloads))
    entries = b""
    offset = len(header) + 16 * len(payloads)
    for size, blob in payloads:
        # 宽高各 1 字节，256 记作 0；固定 1 平面 / 32 位，Windows Vista 起均接受 PNG 载荷。
        entries += struct.pack(
            "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(blob), offset
        )
        offset += len(blob)

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(header)
        handle.write(entries)
        for _, blob in payloads:
            handle.write(blob)
    return path


def write_preview(path: Path = PREVIEW_PATH) -> Path:
    """把几档尺寸并排画到一张图上，供 README 展示。"""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

    from song_sorter import appicon, qtheme

    padding, gap = 32, 36
    width = padding * 2 + sum(PREVIEW_SIZES) + gap * (len(PREVIEW_SIZES) - 1)
    height = padding * 2 + max(PREVIEW_SIZES)

    canvas = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    canvas.fill(QColor(qtheme.PALETTES[qtheme.THEME_LIGHT]["surface_container"]))
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.Antialiasing, True)
    x = padding
    for size in PREVIEW_SIZES:
        pm = QPixmap.fromImage(appicon.image(size))
        top = (height - size) / 2
        painter.drawPixmap(QRectF(x, top, size, size), pm, QRectF(0, 0, size, size))
        x += size + gap
    painter.end()

    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(path))
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gen_icon", description="生成 .ico 与预览图")
    parser.add_argument("--ico", default=str(ICO_PATH), help="输出的 .ico 路径")
    parser.add_argument("--preview", default=str(PREVIEW_PATH), help="输出预览图路径，传空跳过")
    args = parser.parse_args(argv)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication

    from song_sorter import qtheme

    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])

    ico = write_ico(Path(args.ico), theme=qtheme.THEME_LIGHT)
    print(f"写出 {ico}（{len(ICO_SIZES)} 个尺寸）")
    if args.preview:
        preview = write_preview(Path(args.preview))
        print(f"写出 {preview}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
