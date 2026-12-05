"""命令行入口：预演、执行、撤销。"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path

from . import __version__
from .executor import execute_plan, latest_journal, undo_journal
from .scanner import (
    CONFLICT_CHOICES,
    CONFLICT_LABELS,
    CONFLICT_SKIP,
    STATUS_MOVE,
    STRUCTURE_ALBUM,
    STRUCTURE_ARTIST_ALBUM,
    UNKNOWN_FOLDER,
    UNKNOWN_SKIP,
    make_items,
    refresh_plan,
    scan_folder,
    summarize,
)
from .naming import UNKNOWN_ALBUM

STATUS_MARK = {
    "move": "→",
    "same": "=",
    "skip": "-",
    "conflict": "!",
    "error": "x",
}


def _width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def _fit(text: str, width: int) -> str:
    text = text or ""
    if _width(text) <= width:
        return text + " " * (width - _width(text))
    out, used = [], 0
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        if used + w > width - 1:
            break
        out.append(ch)
        used += w
    return "".join(out) + "…" + " " * max(0, width - used - 1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="专辑整理器",
        description="按专辑标签把音乐和歌词分类到文件夹（默认只预演，不动文件）。",
    )
    parser.add_argument("folder", nargs="?", help="要整理的文件夹；不填则打开图形界面")
    parser.add_argument("--gui", action="store_true", help="强制打开图形界面")
    parser.add_argument("--apply", action="store_true", help="真正移动文件（默认只预演）")
    parser.add_argument("--undo", action="store_true", help="撤销这个文件夹里最近一次整理")
    parser.add_argument("--recursive", action="store_true", help="同时扫描子文件夹")
    parser.add_argument(
        "--structure",
        choices=[STRUCTURE_ALBUM, STRUCTURE_ARTIST_ALBUM],
        default=STRUCTURE_ALBUM,
        help="目录结构：album=只分专辑，artist_album=歌手/专辑",
    )
    parser.add_argument(
        "--conflict",
        choices=list(CONFLICT_CHOICES),
        default=CONFLICT_SKIP,
        help="同名冲突处理：skip / rename / overwrite（默认 skip）",
    )
    parser.add_argument(
        "--unknown",
        choices=[UNKNOWN_FOLDER, UNKNOWN_SKIP],
        default=UNKNOWN_FOLDER,
        help="缺少专辑标签时：folder=放进「未知专辑」，skip=保持原地",
    )
    parser.add_argument("--no-lyrics", action="store_true", help="只移动音频，不带走歌词")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果，便于脚本调用")
    parser.add_argument("--version", action="version", version=f"专辑整理器 {__version__}")
    return parser


def _print_plan(items, root: Path) -> None:
    print(f"\n文件夹：{root}")
    groups: dict[str, list] = {}
    for item in items:
        rel = item.target_dir.relative_to(root) if item.target_dir else Path("?")
        groups.setdefault(str(rel), []).append(item)

    for folder, group in groups.items():
        print(f"\n【{folder}】 {len(group)} 首")
        for item in group:
            mark = STATUS_MARK.get(item.status, "?")
            flag = "☑" if item.enabled else "☐"
            line = f"  {flag} {mark} {item.name}"
            if _width(line) > 96:
                line = "  " + flag + " " + mark + " " + _fit(item.name, 92)
            print(line)
            if item.note:
                print(f"        · {item.note}")
            for companion, _ in item.companion_targets:
                print(f"        + 歌词 {companion.name}")

    stats = summarize(items)
    print(
        f"\n合计 {stats['total']} 首 · 待移动 {stats['selected']} · "
        f"已就位 {stats['same']} · 跳过 {stats['skip']} · "
        f"冲突 {stats['conflict']} · 目标专辑 {stats['albums']} 个 · "
        f"随行歌词 {stats['lyrics']} 个"
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.gui or not args.folder:
        from .gui import run_gui

        return run_gui(args.folder)

    root = Path(args.folder).expanduser().resolve()
    if not root.is_dir():
        print(f"文件夹不存在：{root}", file=sys.stderr)
        return 2

    if args.undo:
        journal = latest_journal(root)
        if not journal:
            print("没有找到可撤销的记录。")
            return 1
        result = undo_journal(journal)
        print(f"已还原 {result.restored} 个文件。")
        for err in result.errors:
            print(f"  ! {err}")
        return 0 if not result.errors else 1

    tracks = scan_folder(root, recursive=args.recursive)
    items = make_items(tracks)
    refresh_plan(items, root, structure=args.structure, conflict=args.conflict, unknown=args.unknown)

    if args.json:
        payload = {
            "root": str(root),
            "items": [
                {
                    "file": item.name,
                    "album": item.album,
                    "target": str(item.target_file or ""),
                    "status": item.status,
                    "enabled": item.enabled,
                    "note": item.note,
                    "lyrics": [str(c.name) for c, _ in item.companion_targets],
                }
                for item in items
            ],
            "summary": summarize(items),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_plan(items, root)

    if not args.apply:
        print("\n这是预演，磁盘没有任何改动。确认无误后加 --apply 执行。")
        return 0

    result = execute_plan(
        items,
        root,
        conflict=args.conflict,
        move_lyrics=not args.no_lyrics,
    )
    print(
        f"\n完成：移动 {result.moved_tracks} 首 / {result.moved_files} 个文件。"
        f"冲突策略：{CONFLICT_LABELS.get(args.conflict, args.conflict)}"
    )
    if result.journal:
        print(f"撤销记录：{result.journal}")
        print("需要还原时运行： main.py \"%s\" --undo" % root)
    for err in result.errors:
        print(f"  ! {err}")
    if UNKNOWN_ALBUM and any(i.track.album == UNKNOWN_ALBUM for i in items):
        print("提示：缺少专辑标签的文件都进了「未知专辑」，可以手动改名后重跑。")
    return 0 if not result.errors else 1
