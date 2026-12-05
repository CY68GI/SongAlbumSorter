"""手工基准脚本：合成曲库 + 扫描 / 插表耗时。

不属于 unittest 收集范围（文件名不以 `test_` 开头），供 `modernize-ui` 的
D3（分批渲染）与 D13（扫描截断）在定常量前后对比用：

    python tests/bench_render.py                 # 曲库建在系统临时目录，跑完即删
    python tests/bench_render.py --keep          # 保留生成的曲库，打印其路径
    python tests/bench_render.py --dir D:\\bench  # 指定曲库目录（不自动删除）

合成曲库用 114 字节的迷你 FLAC：只有 STREAMINFO 与 VORBIS_COMMENT 两个元数据块，
mutagen 能正常读出专辑标签，因此读标签的成本与真实文件同一量级，而不是"空文件
立刻失败"的乐观值。
"""

from __future__ import annotations

import argparse
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from song_sorter.metadata import read_metadata  # noqa: E402
from song_sorter.scanner import scan_folder  # noqa: E402

COLUMNS = ("sel", "name", "artist", "album", "target", "note")
REPEATS = 3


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
        (folder / f"{title} - {artist}.flac").write_bytes(tiny_flac(album, artist, title))
    return folder


# ---------------------------------------------------------------- 计时工具

def timeit(fn, repeats: int = REPEATS) -> tuple[float, float]:
    """返回 (中位数, 最小值)，单位毫秒。"""
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    samples.sort()
    return samples[len(samples) // 2], samples[0]


def env_info() -> list[str]:
    def ps(command: str) -> str:
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", command],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            return out.stdout.strip() or "?"
        except Exception:
            return "?"

    return [
        f"系统：{sys.platform} {ps('(Get-CimInstance Win32_OperatingSystem).Caption')}",
        f"CPU：{ps('(Get-CimInstance Win32_Processor).Name')}（{ps('(Get-CimInstance Win32_Processor).NumberOfCores')} 核）",
        f"内存：{ps('[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1)')} GB",
        f"磁盘：{ps('(Get-CimInstance Win32_DiskDrive | Select-Object -First 1).Model')}",
        f"Python：{sys.version.split()[0]}  Tk：{tk.TkVersion}",
    ]


# ---------------------------------------------------------------- 插表基准

def build_tree() -> tuple[tk.Tk, ttk.Treeview]:
    root = tk.Tk()
    root.title("bench")
    root.geometry("1000x560")
    frame = ttk.Frame(root, padding=(16, 14, 16, 12))
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=COLUMNS, show="headings")
    for column in COLUMNS:
        tree.heading(column, text=column)
        tree.column(column, width=150, minwidth=90)
    bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    root.update()
    return root, tree


def make_rows(count: int) -> list[tuple[str, ...]]:
    return [
        (
            "☑",
            f"曲目 {i + 1:04d} - 歌手 {i % 7 + 1}.flac",
            f"歌手 {i % 7 + 1}",
            f"专辑 {i // 10 + 1:03d}",
            f"C:\\Music\\专辑 {i // 10 + 1:03d}\\曲目 {i + 1:04d} - 歌手 {i % 7 + 1}.flac",
            "缺少专辑标签，将放入「未知专辑」" if i % 13 == 0 else "",
        )
        for i in range(count)
    ]


def bench_oneshot(root: tk.Tk, tree: ttk.Treeview, rows: list[tuple[str, ...]]) -> float:
    """从清表到绘制完成，整个抹不开的一次阻塞（毫秒）。"""
    start = time.perf_counter()
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=row)
    root.update()
    return (time.perf_counter() - start) * 1000


def bench_chunked(
    root: tk.Tk, tree: ttk.Treeview, rows: list[tuple[str, ...]], chunk: int
) -> tuple[float, float]:
    """返回 (合计毫秒, 单帧最长毫秒)；每帧都显式 update()，把重绘算进停顿。"""
    tree.delete(*tree.get_children())
    root.update()
    step_time: list[float] = []
    total = 0.0

    for start in range(0, len(rows), chunk):
        begin = time.perf_counter()
        for row in rows[start:start + chunk]:
            tree.insert("", "end", values=row)
        root.update()
        cost = (time.perf_counter() - begin) * 1000
        step_time.append(cost)
        total += cost
    return total, max(step_time, default=0.0)


# ---------------------------------------------------------------- 主流程

def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="合成曲库与插表耗时基准")
    parser.add_argument("--dir", type=Path, default=None, help="曲库根目录，默认用系统临时目录")
    parser.add_argument("--keep", action="store_true", help="保留本次生成的曲库")
    parser.add_argument("--counts", default="200,1000", help="曲库规模，默认 200,1000")
    parser.add_argument("--rows", type=int, default=1000, help="插表基准的行数，默认 1000")
    parser.add_argument("--chunk", type=int, default=100, help="拟采用的分帧行数，默认 100")
    args = parser.parse_args(argv)

    base = args.dir or Path(tempfile.mkdtemp(prefix="sas-bench-"))
    counts = [int(part) for part in args.counts.split(",") if part.strip()]

    print("=" * 66)
    for line in env_info():
        print("  " + line)
    print("=" * 66)

    libraries: dict[int, Path] = {}
    for count in counts:
        folder = make_library(base / f"lib-{count}", count)
        cold = None
        warm: list[float] = []
        for attempt in range(REPEATS):
            started = time.perf_counter()
            tracks = scan_folder(folder)
            cost = (time.perf_counter() - started) * 1000
            if attempt == 0:
                cold = cost
            else:
                warm.append(cost)
        libraries[count] = folder
        warm.sort()
        print(
            f"\n曲库 {count:>5} 首  →  scan_folder 扫到 {len(tracks)} 条："
            f"首次 {cold:7.1f} ms，热态中位数 {warm[len(warm) // 2]:7.1f} ms"
        )

        paths = [track.path for track in tracks]
        started = time.perf_counter()
        for path in paths:
            read_metadata(path)
        read_ms = (time.perf_counter() - started) * 1000
        print(
            f"{'':>18}读标签 {len(paths)} 次：{read_ms:7.1f} ms"
            f"（{read_ms / max(len(paths), 1):.2f} ms/首）"
        )

    root, tree = build_tree()
    try:
        rows = make_rows(args.rows)
        print(f"\n插表基准：{args.rows} 行、{len(COLUMNS)} 列、Treeview {tree.winfo_width()}×{tree.winfo_height()} px")

        shots = sorted(bench_oneshot(root, tree, rows) for _ in range(REPEATS))
        print(
            f"  一次性插入（含重绘，整段时间界面不动）：{shots[len(shots) // 2]:7.1f} ms"
            f"（{shots[0]:.0f}–{shots[-1]:.0f}）"
        )

        chunked = sorted(bench_chunked(root, tree, rows, args.chunk) for _ in range(REPEATS))
        middle = chunked[len(chunked) // 2]
        print(
            f"  每帧 {args.chunk:>3} 行：合计 {middle[0]:7.1f} ms，单帧最长 {middle[1]:6.1f} ms"
            f"（这就是用户能感知到的最大停顿）"
        )

        for other in (50, 200):
            if other == args.chunk:
                continue
            trial = sorted(bench_chunked(root, tree, rows, other) for _ in range(REPEATS))
            middle = trial[len(trial) // 2]
            print(
                f"  每帧 {other:>3} 行：合计 {middle[0]:7.1f} ms，单帧最长 {middle[1]:6.1f} ms"
            )

        small = make_rows(200)
        small_shots = sorted(bench_oneshot(root, tree, small) for _ in range(REPEATS))
        print(f"  200 行一次性插入：{small_shots[len(small_shots) // 2]:6.1f} ms")
        mid = make_rows(400)
        mid_shots = sorted(bench_oneshot(root, tree, mid) for _ in range(REPEATS))
        print(f"  400 行一次性插入：{mid_shots[len(mid_shots) // 2]:6.1f} ms")
    finally:
        root.destroy()

    if args.keep or args.dir:
        print(f"\n曲库保留在：{base}")
    else:
        shutil.rmtree(base, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
