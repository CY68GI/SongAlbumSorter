"""命令行：``scan`` / ``apply`` / ``undo`` / ``history`` / ``version``。

和图形界面共用 scanner / executor 两层，两边读写同一份 ``.song_sorter`` 记录。
本模块不 import 任何 Qt 模块，纯控制台会话里也能完整工作。
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .executor import (
    execute_plan,
    human_size,
    latest_journal,
    list_summaries,
    undo_journal,
)
from .naming import UNKNOWN_ALBUM
from .scanner import (
    BATCH_DEFAULT,
    BATCH_MAX,
    BATCH_MIN,
    CONFLICT_CHOICES,
    CONFLICT_LABELS,
    CONFLICT_SKIP,
    STATUS_MOVE,
    STRUCTURE_ALBUM,
    STRUCTURE_ARTIST_ALBUM,
    UNKNOWN_FOLDER,
    UNKNOWN_SKIP,
    count_audio,
    count_subfolders,
    make_items,
    refresh_plan,
    scan_folder,
    summarize,
)

PROG = "专辑整理器"
HELP_ALIASES = ("-h", "--help", "-help")
COMMANDS = ("scan", "apply", "undo", "history", "version")

COMMAND_HELP = {
    "scan": "预演：列出计划，不动磁盘",
    "apply": "执行：真正移动文件",
    "undo": "撤销：按批次还原",
    "history": "历史：列出各批整理记录",
    "version": "版本：打印版本号",
}

EXIT_OK = 0
EXIT_PARTIAL = 1
EXIT_USAGE = 2

STATUS_MARK = {
    "move": "→",
    "skip": "-",
    "conflict": "!",
    "error": "x",
}

# 旧扁平参数 → 新写法，命中时直接告诉用户怎么改。
LEGACY_HINTS = {
    "--apply": "apply <文件夹> --yes",
    "--undo": "undo <文件夹> --last",
    "--gui": "直接运行图形版（SongAlbumSorter-<版本>.exe）",
    "--structure": "scan / apply 的 --structure",
    "--conflict": "scan / apply 的 --conflict",
    "--unknown": "scan / apply 的 --unknown",
    "--no-lyrics": "scan / apply 的 --no-lyrics",
    "--json": "子命令后加 --json，例如 scan <文件夹> --json",
}


# ---------- 输出模型 ----------


@dataclass
class Outcome:
    """一次子命令的结果：结构化数据 + 由它渲染出的文本行。"""

    data: dict
    lines: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    code: int = EXIT_OK

    def emit(self, as_json: bool) -> int:
        """结果写 stdout，诊断写 stderr；退出码在这里统一落地。"""
        if as_json:
            payload = dict(self.data)
            if self.errors:
                payload.setdefault("errors", self.errors)
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            for line in self.lines:
                print(line)
        for err in self.errors:
            print(err, file=sys.stderr)
        return self.code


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


def _clip(text: str, width: int) -> str:
    """按显示宽度截断到 ``width``，超长补省略号。"""
    if _width(text) <= width:
        return text
    out, used = [], 0
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        if used + w > width - 1:
            break
        out.append(ch)
        used += w
    return "".join(out) + "…"


# ---------- 计划渲染 ----------


def _plan_data(root: Path, items, limit: int | None, total: int) -> dict:
    stats = summarize(items)
    truncated = bool(limit) and total > len(items)
    return {
        "root": str(root),
        "limit": limit,
        "root_total": total,
        "truncated": truncated,
        "items": [
            {
                "file": item.name,
                "album": item.album,
                "artist": item.artist,
                "target": str(item.target_file or ""),
                "status": item.status,
                "enabled": item.enabled,
                "note": item.note,
                "lyrics": [str(companion.name) for companion, _ in item.companion_targets],
            }
            for item in items
        ],
        "summary": stats,
    }


def _plan_lines(data: dict) -> list[str]:
    root = Path(data["root"])
    lines = [f"文件夹：{root}"]
    if data["truncated"]:
        remaining = data["root_total"] - len(data["items"])
        lines.append(
            f"本次只取前 {data['limit']} 首（共 {data['root_total']} 首），"
            f"还剩 {remaining} 首没处理；再跑一次可以接着处理。"
        )
    elif data["root_total"]:
        lines.append(f"根层共 {data['root_total']} 首。")

    groups: dict[str, list[dict]] = {}
    for item in data["items"]:
        target = Path(item["target"]).parent if item["target"] else None
        try:
            rel = str(target.relative_to(root)) if target else "?"
        except ValueError:
            rel = str(target or "?")
        groups.setdefault(rel, []).append(item)

    for folder, group in groups.items():
        lines.append("")
        lines.append(f"【{folder}】 {len(group)} 首")
        for item in group:
            mark = STATUS_MARK.get(item["status"], "?")
            flag = "☑" if item["enabled"] else "☐"
            lines.append(f"  {flag} {mark} {_clip(item['file'], 80)}")
            if item["note"]:
                lines.append(f"        · {item['note']}")
            for lyric in item["lyrics"]:
                lines.append(f"        + 歌词 {lyric}")

    stats = data["summary"]
    if not data["items"]:
        lines.append("")
        lines.append("这一层没有可整理的音乐文件。")
    lines.append("")
    lines.append(
        f"合计 {stats['total']} 首 · 待移动 {stats['selected']} · "
        f"跳过 {stats['skip']} · 冲突 {stats['conflict']} · "
        f"目标专辑 {stats['albums']} 个 · 随行歌词 {stats['lyrics']} 个"
    )
    return lines


def _build_plan(root: Path, args) -> tuple[list, dict]:
    """扫描 + 算目标路径，返回 (items, 计划数据)。"""
    total = count_audio(root)
    tracks = scan_folder(root, limit=args.limit)
    items = make_items(tracks)
    refresh_plan(
        items,
        root,
        structure=args.structure,
        conflict=args.conflict,
        unknown=args.unknown,
    )
    return items, _plan_data(root, items, args.limit, total)


# ---------- 确认 ----------


def _interactive() -> bool:
    stream = sys.stdin
    try:
        return bool(stream) and stream.isatty()
    except (AttributeError, ValueError):
        return False


def _confirm(prompt: str, assume_yes: bool) -> bool:
    """终端里就地询问；非终端必须显式 --yes。"""
    if assume_yes:
        return True
    if not _interactive():
        return False
    print(prompt, end="", file=sys.stderr, flush=True)
    try:
        answer = sys.stdin.readline()
    except (OSError, ValueError):
        return False
    return answer.strip().lower() in ("y", "yes", "是", "确认")


CANCEL_TEXT = "已取消，磁盘没有任何改动。脚本或批处理里请显式加 --yes。"


# ---------- 各子命令 ----------


def _resolve(raw: str) -> tuple[Path | None, str | None]:
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        return None, f"文件夹不存在：{root}"
    return root, None


def _missing_folder(raw: str) -> Outcome:
    root = Path(raw).expanduser().resolve()
    message = f"文件夹不存在：{root}"
    return Outcome(data={"root": str(root), "error": message}, errors=[message], code=EXIT_USAGE)


def _cmd_scan(args) -> Outcome:
    root, problem = _resolve(args.folder)
    if problem:
        return _missing_folder(args.folder)
    items, data = _build_plan(root, args)
    lines = _plan_lines(data)
    lines.append("")
    if data["items"]:
        lines.append("这是预演，磁盘没有任何改动。确认无误后用 apply 执行。")
    else:
        subfolders = count_subfolders(root)
        if subfolders:
            lines.append(
                f"子文件夹里有 {subfolders} 个文件夹，按「在文件夹里 = 已分类」跳过了；"
                "要整理其中的歌，请先移到这一层再扫描。"
            )
        else:
            lines.append("这个文件夹里没有音频文件。")
    return Outcome(data=data, lines=lines)


def _cmd_apply(args) -> Outcome:
    root, problem = _resolve(args.folder)
    if problem:
        return _missing_folder(args.folder)

    items, data = _build_plan(root, args)
    plan_text = "\n".join(_plan_lines(data))
    print(plan_text, file=sys.stderr)

    stats = data["summary"]
    pending = [item for item in items if item.enabled and item.status == STATUS_MOVE]
    if not pending:
        message = "没有可以移动的文件（都跳过了）。磁盘没有任何改动。"
        return Outcome(data={**data, "moved_tracks": 0, "moved_files": 0, "journal": None},
                       errors=[message], code=EXIT_PARTIAL)

    files = len(pending) + sum(len(item.companion_targets) for item in pending)
    summary = (
        f"将移动 {len(pending)} 首 / {files} 个文件，目标专辑 {stats['albums']} 个，"
        f"冲突策略：{CONFLICT_LABELS.get(args.conflict, args.conflict)}"
    )
    if not _confirm(f"{summary}。确认执行？[y/N] ", args.yes):
        return Outcome(data={**data, "moved_tracks": 0, "moved_files": 0, "journal": None},
                       errors=[CANCEL_TEXT], code=EXIT_PARTIAL)

    result = execute_plan(
        items,
        root,
        conflict=args.conflict,
        move_lyrics=not args.no_lyrics,
    )
    payload = {
        "root": str(root),
        "moved_tracks": result.moved_tracks,
        "moved_files": result.moved_files,
        "journal": str(result.journal) if result.journal else None,
        "conflict": args.conflict,
        "summary": stats,
        "errors": list(result.errors),
    }
    lines = [
        f"完成：移动 {result.moved_tracks} 首 / {result.moved_files} 个文件。"
        f"冲突策略：{CONFLICT_LABELS.get(args.conflict, args.conflict)}"
    ]
    if result.journal:
        lines.append(f"撤销记录：{result.journal}")
        lines.append(f'需要还原时运行：undo "{root}" --last')
    if any(item.track.album == UNKNOWN_ALBUM for item in items):
        lines.append("提示：缺少专辑标签的文件都进了「未知专辑」，可以手动改名后重跑。")
    return Outcome(
        data=payload,
        lines=lines,
        errors=list(result.errors),
        code=EXIT_OK if not result.errors else EXIT_PARTIAL,
    )


def _batch_data(root: Path) -> list[dict]:
    batches = []
    for index, summary in enumerate(list_summaries(root), start=1):
        batches.append(
            {
                "index": index,
                "time": summary.time,
                "files": summary.files,
                "size": summary.size,
                "size_text": human_size(summary.size),
                "undone": summary.undone,
                "undone_at": summary.undone_at,
                "path": str(summary.path),
            }
        )
    return batches


def _batch_lines(root: Path, batches: list[dict]) -> list[str]:
    lines = [f"文件夹：{root}"]
    if not batches:
        lines.append("还没有整理记录。用 apply 执行一次之后这里就会出现批次。")
        return lines
    lines.append(f"共 {len(batches)} 批，最新的在最上面；编号就是 --batch 的取值。")
    lines.append("")
    lines.append("  #  时间                 文件  体积       状态")
    for batch in batches:
        stamp = str(batch["time"]).replace("T", " ")
        state = "可撤销"
        if batch["undone"]:
            undone_at = str(batch["undone_at"] or "").replace("T", " ")
            state = f"已撤销（{undone_at[-8:] or undone_at}）"
        lines.append(
            f"  {batch['index']:>2}  {_fit(stamp, 20)} {batch['files']:>4}  "
            f"{_fit(batch['size_text'], 10)} {state}"
        )
    return lines


def _cmd_history(args) -> Outcome:
    root, problem = _resolve(args.folder)
    if problem:
        return _missing_folder(args.folder)
    batches = _batch_data(root)
    data = {"root": str(root), "batches": batches}
    return Outcome(data=data, lines=_batch_lines(root, batches))


def _cmd_undo(args) -> Outcome:
    root, problem = _resolve(args.folder)
    if problem:
        return _missing_folder(args.folder)

    if args.list:
        batches = _batch_data(root)
        data = {"root": str(root), "batches": batches}
        return Outcome(data=data, lines=_batch_lines(root, batches))

    if args.batch is not None and args.last:
        message = "--batch 和 --last 只能二选一。"
        return Outcome(data={"root": str(root), "error": message}, errors=[message],
                       code=EXIT_USAGE)
    if args.batch is None and not args.last:
        message = "请指定要撤销的批次：--last 撤销最近一批，--batch N 撤销第 N 批。"
        return Outcome(data={"root": str(root), "error": message}, errors=[message],
                       code=EXIT_USAGE)

    batches = _batch_data(root)
    target = None
    if args.last:
        journal = latest_journal(root)
        if journal is None:
            message = "没有可撤销的批次（都撤销过了，或者这个文件夹还没有记录）。"
            return Outcome(data={"root": str(root), "batch": None, "restored": 0},
                           errors=[message], code=EXIT_PARTIAL)
        target = next((b for b in batches if b["path"] == str(journal)), None)
    else:
        if not batches or not 1 <= args.batch <= len(batches):
            message = f"没有第 {args.batch} 批；这个文件夹一共 {len(batches)} 批，用 history 看一眼。"
            return Outcome(data={"root": str(root), "batch": args.batch, "restored": 0},
                           errors=[message], code=EXIT_USAGE)
        target = batches[args.batch - 1]

    if target is None:
        message = "找不到对应的批次记录。"
        return Outcome(data={"root": str(root), "batch": args.batch, "restored": 0},
                       errors=[message], code=EXIT_PARTIAL)
    if target["undone"]:
        message = f"第 {target['index']} 批已经撤销过了，跳过。"
        return Outcome(data={"root": str(root), "batch": target["index"], "restored": 0},
                       errors=[message], code=EXIT_PARTIAL)

    stamp = str(target["time"]).replace("T", " ")
    actions = f"第 {target['index']} 批（{stamp}，{target['files']} 个文件）"
    print(f"将还原{actions}。", file=sys.stderr)
    if not _confirm("确认还原？[y/N] ", args.yes):
        return Outcome(data={"root": str(root), "batch": target["index"], "restored": 0},
                       errors=[CANCEL_TEXT], code=EXIT_PARTIAL)

    result = undo_journal(target["path"])
    data = {
        "root": str(root),
        "batch": target["index"],
        "restored": result.restored,
        "errors": list(result.errors),
    }
    return Outcome(
        data=data,
        lines=[f"已还原 {result.restored} 个文件。"],
        errors=list(result.errors),
        code=EXIT_OK if not result.errors else EXIT_PARTIAL,
    )


def _cmd_version(args) -> Outcome:
    text = f"{PROG} {__version__}"
    return Outcome(data={"version": __version__, "program": PROG}, lines=[text])


# ---------- 解析器 ----------


def _add_help(parser: argparse.ArgumentParser) -> None:
    """显式注册三种帮助写法，不依赖 argparse 的缩写行为。"""
    parser.add_argument(
        *HELP_ALIASES,
        action="help",
        default=argparse.SUPPRESS,
        help="显示帮助并退出",
    )


def _common_options() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("folder", help="要整理的文件夹")
    common.add_argument(
        "--structure",
        choices=[STRUCTURE_ALBUM, STRUCTURE_ARTIST_ALBUM],
        default=STRUCTURE_ALBUM,
        help="目录结构：album=只分专辑，artist_album=歌手/专辑（默认 album）",
    )
    common.add_argument(
        "--conflict",
        choices=list(CONFLICT_CHOICES),
        default=CONFLICT_SKIP,
        help="同名冲突处理：skip / rename / overwrite（默认 skip）",
    )
    common.add_argument(
        "--unknown",
        choices=[UNKNOWN_FOLDER, UNKNOWN_SKIP],
        default=UNKNOWN_FOLDER,
        help="缺少专辑标签时：folder=放进「未知专辑」，skip=保持原地（默认 folder）",
    )
    common.add_argument("--no-lyrics", action="store_true", help="只移动音频，不带走歌词")
    common.add_argument(
        "--limit",
        type=int,
        default=BATCH_DEFAULT,
        metavar="N",
        help=f"本次最多处理多少首（{BATCH_MIN}–{BATCH_MAX}，默认 {BATCH_DEFAULT}）",
    )
    return common


def _sub(parser, name: str, help_text: str, description: str, example: str, parents=()):
    sub = parser.add_parser(
        name,
        help=help_text,
        description=description,
        epilog=f"示例：\n  {example}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
        parents=list(parents),
    )
    _add_help(sub)
    return sub


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="专辑整理器",
        add_help=False,
        description="按专辑标签把音乐和歌词分类到文件夹。目录结构、同名冲突等选项在各子命令后。",
        epilog=(
            "示例：\n"
            "  scan \"D:\\Music\"            预演，只看计划\n"
            "  apply \"D:\\Music\" --yes     真正移动\n"
            "  history \"D:\\Music\"         看历史批次\n"
            "  undo \"D:\\Music\" --last     撤销最近一批"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_help(parser)
    parser.add_argument(
        "--version",
        action="version",
        version=f"{PROG} {__version__}",
        help="打印版本号并退出",
    )

    sub = parser.add_subparsers(dest="command", metavar="<命令>", title="命令")

    common = _common_options()
    _sub(
        sub, "scan", COMMAND_HELP["scan"],
        "扫描文件夹并打印整理计划。只读，磁盘不会有任何改动。",
        'scan "D:\\Music" --limit 50',
        parents=[common],
    ).add_argument("--json", action="store_true", help="以 JSON 输出结果")

    apply_p = _sub(
        sub, "apply", COMMAND_HELP["apply"],
        "先打印计划与影响摘要，确认后再移动。非交互环境必须加 --yes。",
        'apply "D:\\Music" --yes',
        parents=[common],
    )
    apply_p.add_argument("--yes", action="store_true", help="跳过确认（脚本里必须显式加上）")
    apply_p.add_argument("--json", action="store_true", help="以 JSON 输出结果")

    undo_p = _sub(
        sub, "undo", COMMAND_HELP["undo"],
        "还原某一批已经移走的文件。--last 是最近一个还没撤销的批次，--batch N 是清单里的第 N 批。",
        'undo "D:\\Music" --batch 2 --yes',
    )
    undo_p.add_argument("folder", help="要撤销的文件夹")
    undo_p.add_argument("--last", action="store_true", help="撤销最近一个还没撤销的批次")
    undo_p.add_argument("--batch", type=int, metavar="N", help="撤销清单里第 N 批（从 1 开始，最新在前）")
    undo_p.add_argument("--list", action="store_true", help="只列批次，不撤销")
    undo_p.add_argument("--yes", action="store_true", help="跳过确认")
    undo_p.add_argument("--json", action="store_true", help="以 JSON 输出结果")

    history_p = _sub(
        sub, "history", COMMAND_HELP["history"],
        "列出这个文件夹的整理批次：时间、文件数、体积、是否已撤销。只读。",
        'history "D:\\Music" --json',
    )
    history_p.add_argument("folder", help="要查看的文件夹")
    history_p.add_argument("--list", action="store_true", help="列出批次（默认行为，可省略）")
    history_p.add_argument("--json", action="store_true", help="以 JSON 输出结果")

    _sub(
        sub, "version", COMMAND_HELP["version"],
        "打印程序名与版本号。",
        "version",
    )

    return parser


# ---------- 入口 ----------


def _limit_problem(limit: int) -> str | None:
    if limit < BATCH_MIN or limit > BATCH_MAX:
        return f"--limit 只能是 {BATCH_MIN}–{BATCH_MAX}，收到 {limit}。"
    return None


def _legacy_hint(argv: list[str]) -> str | None:
    """旧扁平写法命中时，直接说清楚该改成什么。"""
    for arg in argv:
        key = arg.split("=", 1)[0]
        if key in LEGACY_HINTS:
            return (
                f"参数 {key} 不再支持。命令结构已改为子命令，对应写法：\n"
                f"  {LEGACY_HINTS[key]}\n"
                f"运行 -h 看完整命令清单。"
            )
    if argv and not argv[0].startswith("-"):
        looks_like_path = any(sep in argv[0] for sep in ("/", "\\", ":")) or Path(argv[0]).exists()
        if not looks_like_path:
            return None
        return (
            f"命令结构已改为子命令，直接在文件夹前加一条命令即可：\n"
            f"  scan \"{argv[0]}\"      预演\n"
            f"  apply \"{argv[0]}\"     移动\n"
            f"运行 -h 看完整命令清单。"
        )
    return None


def _unknown_command(name: str) -> str:
    lines = [f"未知命令：{name}", "可用命令："]
    width = max(len(cmd) for cmd in COMMANDS)
    for cmd in COMMANDS:
        lines.append(f"  {cmd:<{width}}  {COMMAND_HELP[cmd]}")
    lines.append("运行 -h 看完整帮助。")
    return "\n".join(lines)


HANDLERS = {
    "scan": _cmd_scan,
    "apply": _cmd_apply,
    "undo": _cmd_undo,
    "history": _cmd_history,
    "version": _cmd_version,
}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    if not argv:
        build_parser().print_help(sys.stderr)
        return EXIT_USAGE

    if argv[0] not in COMMANDS and argv[0] not in HELP_ALIASES and argv[0] not in ("--version", "-V"):
        hint = _legacy_hint(argv)
        if hint:
            print(hint, file=sys.stderr)
            return EXIT_USAGE
        if not argv[0].startswith("-"):
            print(_unknown_command(argv[0]), file=sys.stderr)
            return EXIT_USAGE

    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # -h / --version / 参数错误都走 argparse 自己的出口
        code = exc.code if isinstance(exc.code, int) else 0
        return EXIT_OK if code == 0 else EXIT_USAGE

    handler = HANDLERS.get(args.command)
    if handler is None:  # 理论上 parse_args 已经挡住
        parser.print_help(sys.stderr)
        return EXIT_USAGE

    if getattr(args, "limit", None) is not None:
        problem = _limit_problem(args.limit)
        if problem:
            print(problem, file=sys.stderr)
            return EXIT_USAGE

    outcome = handler(args)
    return outcome.emit(getattr(args, "json", False))


if __name__ == "__main__":
    raise SystemExit(main())
