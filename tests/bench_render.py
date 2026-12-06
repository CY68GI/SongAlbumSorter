"""Qt 基准：1000 行结果的首屏绘制时间与常驻内存增量。

    python tests/bench_render.py                # 曲库建在系统临时目录，跑完即删
    python tests/bench_render.py --keep         # 保留生成的曲库并打印路径
    python tests/bench_render.py --dir D:\\bench # 指定曲库目录（不自动删除）
    python tests/bench_render.py --count 1000 --platform windows

材料是 114 字节的迷你 FLAC：只有 STREAMINFO 与 VORBIS_COMMENT 两个元数据块，
mutagen 读得出专辑标签，因此读标签成本与真实文件同一量级。

验收线（`m3-redesign` 5.3）：1000 行相对空表的常驻内存增幅 ≤ 10 MB，
首屏绘制 ≤ 300 ms。
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
import os
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MEMORY_LIMIT_MB = 10.0
FIRST_PAINT_LIMIT_MS = 300.0
RIPPLE_FRAME_LIMIT_MS = 2.0
SHADOW_FRAME_LIMIT_MS = 1.0


# ---------------------------------------------------------------- 合成曲库

def _block(kind: int, payload: bytes, last: bool = False) -> bytes:
    header = bytes([(0x80 if last else 0) | kind])
    return header + struct.pack(">I", len(payload))[1:] + payload


def tiny_flac(album: str, artist: str, title: str) -> bytes:
    """最小可解析 FLAC：采样率/声道/位深/总样本数齐全，否则 mutagen 会拒读。"""
    tail = (44100 << 44) | (1 << 41) | (15 << 36) | 44100
    streaminfo = struct.pack(">HH", 4096, 4096) + b"\x00" * 6 + tail.to_bytes(8, "big") + b"\x00" * 16
    assert len(streaminfo) == 34
    pairs = (("ALBUM", album), ("ARTIST", artist), ("TITLE", title))
    comment = struct.pack("<I", 5) + b"bench" + struct.pack("<I", len(pairs))
    for key, value in pairs:
        raw = f"{key}={value}".encode("utf-8")
        comment += struct.pack("<I", len(raw)) + raw
    return b"fLaC" + _block(0, streaminfo) + _block(4, comment, last=True)


def make_library(folder: Path, count: int, per_album: int = 10) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        album = f"专辑 {index // per_album + 1:03d}"
        artist = f"歌手 {index % 7 + 1}"
        title = f"曲目 {index + 1:04d}"
        path = folder / f"{title} - {artist}.flac"
        if not path.exists():
            path.write_bytes(tiny_flac(album, artist, title))
    return folder


# ---------------------------------------------------------------- 内存

class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.wintypes.DWORD),
        ("PageFaultCount", ctypes.wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def resident_mb() -> float:
    """当前进程的常驻内存（MB）；拿不到时返回 0。"""
    if sys.platform != "win32":
        return 0.0
    kernel32 = ctypes.windll.kernel32
    kernel32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
    handle = kernel32.GetCurrentProcess()
    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    for library, name in ((ctypes.windll.psapi, "GetProcessMemoryInfo"), (kernel32, "K32GetProcessMemoryInfo")):
        fn = getattr(library, name, None)
        if fn is None:
            continue
        fn.argtypes = [ctypes.wintypes.HANDLE, ctypes.c_void_p, ctypes.wintypes.DWORD]
        fn.restype = ctypes.wintypes.BOOL
        if fn(handle, ctypes.byref(counters), ctypes.sizeof(counters)):
            return counters.WorkingSetSize / (1024 * 1024)
    return 0.0


def cpu_name() -> str:
    try:
        import subprocess

        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        return out.stdout.strip() or "?"
    except Exception:
        return "?"


# ---------------------------------------------------------------- 基准

def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Qt 首屏与内存基准")
    parser.add_argument("--dir", type=Path, default=None, help="曲库根目录，默认用系统临时目录")
    parser.add_argument("--keep", action="store_true", help="保留本次生成的曲库")
    parser.add_argument("--count", type=int, default=1000, help="行数，默认 1000")
    parser.add_argument("--platform", default="offscreen", help="Qt 平台插件，默认 offscreen")
    args = parser.parse_args(argv)

    os.environ.setdefault("QT_QPA_PLATFORM", args.platform)

    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QApplication

    from PySide6 import __version__ as qt_version
    from PySide6.QtWidgets import QAbstractItemView

    from song_sorter import qgui
    from song_sorter.scanner import STRUCTURE_ALBUM, make_items, refresh_plan, scan_folder

    app = QApplication.instance() or QApplication(sys.argv)

    base = args.dir or Path(tempfile.mkdtemp(prefix="sas-bench-"))
    library = make_library(base / f"lib-{args.count}", args.count)

    print("=" * 66)
    print(f"系统：{sys.platform}  Python：{sys.version.split()[0]}  Qt：{qt_version}")
    print(f"CPU：{cpu_name()}  平台插件：{args.platform}")
    print("=" * 66)

    empty_rss = resident_mb()
    win = qgui.MainWindow()
    win.resize(1180, 760)
    win.show()
    app.processEvents()
    idle_rss = resident_mb()

    started = time.perf_counter()
    tracks = scan_folder(library, limit=None)
    scan_ms = (time.perf_counter() - started) * 1000

    items = make_items(tracks)
    started = time.perf_counter()
    refresh_plan(items, library, structure=STRUCTURE_ALBUM, conflict="skip")
    plan_ms = (time.perf_counter() - started) * 1000

    win.current_root = library
    win.items = items
    win.root_total = len(tracks)
    started = time.perf_counter()
    win.model.set_items(items, library)
    model_ms = (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    win.show()
    app.processEvents()
    win.grab()
    first_paint_ms = (time.perf_counter() - started) * 1000

    loaded_rss = resident_mb()

    # 滚动一圈：确认没有按行建控件的那种卡顿（每帧都重绘）
    win.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    started = time.perf_counter()
    for offset in range(0, 2000, 200):
        win.table.verticalScrollBar().setValue(offset)
        app.processEvents()
    scroll_ms = (time.perf_counter() - started) * 1000

    print(f"扫描 {len(tracks)} 个文件：      {scan_ms:8.1f} ms")
    print(f"重算目标路径：               {plan_ms:8.1f} ms")
    print(f"模型装载 {len(items)} 行：        {model_ms:8.1f} ms")
    print(f"首屏绘制：                   {first_paint_ms:8.1f} ms")
    print(f"滚动 10 屏：                 {scroll_ms:8.1f} ms")
    print("-" * 66)
    print(f"内存：空窗口 {idle_rss:6.1f} MB -> {len(items)} 行 {loaded_rss:6.1f} MB")
    print(f"      基准起 {empty_rss:6.1f} MB，增量 {loaded_rss - idle_rss:5.1f} MB（上限 {MEMORY_LIMIT_MB:.0f} MB）")
    print("-" * 66)

    increase = loaded_rss - idle_rss
    memory_ok = increase <= MEMORY_LIMIT_MB
    paint_ok = first_paint_ms <= FIRST_PAINT_LIMIT_MS
    # 涟漪单帧：只重绘按钮自身（典型 140×40）
    from song_sorter import m3widgets, qtheme

    button = m3widgets.M3Button("执行移动", "filled")
    button.adjustSize()
    control = m3widgets.ripple()
    control.start(button, QPointF(6, 6))
    control.set_progress(0.5)
    frames = 20
    started = time.perf_counter()
    for _ in range(frames):
        button.repaint()
        app.processEvents()
    ripple_ms = (time.perf_counter() - started) * 1000 / frames
    control.cancel()

    # FAB 阴影复绘：一次位图 blit
    fab = m3widgets.M3Fab("执行移动", icon="drive_file_move")
    fab.adjustSize()
    fab.set_palette(qtheme.palette(qtheme.THEME_LIGHT))
    started = time.perf_counter()
    for _ in range(frames):
        fab.repaint()
        app.processEvents()
    shadow_ms = (time.perf_counter() - started) * 1000 / frames

    print("-" * 66)
    print(f"涟漪单帧重绘：               {ripple_ms:8.2f} ms（上限 {RIPPLE_FRAME_LIMIT_MS:.0f} ms）")
    print(f"FAB 复绘（含阴影）：         {shadow_ms:8.2f} ms（上限 {SHADOW_FRAME_LIMIT_MS:.0f} ms）")
    print("-" * 66)

    ripple_ok = ripple_ms <= RIPPLE_FRAME_LIMIT_MS
    shadow_ok = shadow_ms <= SHADOW_FRAME_LIMIT_MS
    print(f"内存 ≤ {MEMORY_LIMIT_MB:.0f} MB：{'通过' if memory_ok else '超标'}")
    print(f"首屏 ≤ {FIRST_PAINT_LIMIT_MS:.0f} ms：{'通过' if paint_ok else '超标'}")
    print(f"涟漪单帧 ≤ {RIPPLE_FRAME_LIMIT_MS:.0f} ms：{'通过' if ripple_ok else '超标'}")
    print(f"FAB 复绘 ≤ {SHADOW_FRAME_LIMIT_MS:.0f} ms：{'通过' if shadow_ok else '超标'}")

    win.close()
    if args.keep or args.dir:
        print(f"\n曲库保留在：{library}")
    else:
        shutil.rmtree(base, ignore_errors=True)

    return 0 if (memory_ok and paint_ok and ripple_ok and shadow_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
