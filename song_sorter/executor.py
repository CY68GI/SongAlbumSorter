"""真正执行移动，并保留可撤销的操作日志。"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .naming import unique_path
from .scanner import (
    ACTIVE_STATUSES,
    CONFLICT_OVERWRITE,
    CONFLICT_RENAME,
    PlanItem,
)

JOURNAL_DIR = ".song_sorter"


@dataclass
class ExecutionResult:
    moved_tracks: int = 0
    moved_files: int = 0
    errors: list[str] = field(default_factory=list)
    journal: Path | None = None

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class UndoResult:
    restored: int = 0
    errors: list[str] = field(default_factory=list)


def _move_file(src: Path, dst: Path, conflict: str) -> Path | None:
    """返回实际落点；抛异常表示失败。"""
    if src.parent == dst.parent and src.name == dst.name:
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        if conflict == CONFLICT_OVERWRITE:
            dst.unlink()
        elif conflict == CONFLICT_RENAME:
            dst = unique_path(dst)
        else:
            raise FileExistsError("目标已存在")
    shutil.move(str(src), str(dst))
    return dst


def execute_plan(
    items: list[PlanItem],
    root: str | Path,
    conflict: str = "skip",
    move_lyrics: bool = True,
    write_journal: bool = True,
) -> ExecutionResult:
    root = Path(root).resolve()
    result = ExecutionResult()
    moves: list[dict] = []

    for item in items:
        if not item.enabled or item.status not in ACTIVE_STATUSES:
            continue
        if item.target_file is None:
            continue

        try:
            landed = _move_file(item.track.path, item.target_file, conflict)
        except Exception as exc:
            result.errors.append(f"{item.name}：{exc}")
            continue

        if landed is not None and landed != item.track.path:
            moves.append({"src": str(item.track.path), "dst": str(landed)})
            item.track.path = landed
        result.moved_tracks += 1
        result.moved_files += 1

        if not move_lyrics:
            continue

        for companion, companion_target in item.companion_targets:
            if not companion.exists():
                continue
            try:
                moved_to = _move_file(companion, companion_target, conflict)
            except Exception as exc:
                result.errors.append(f"{companion.name}：{exc}")
                continue
            if moved_to is not None and moved_to != companion:
                moves.append({"src": str(companion), "dst": str(moved_to)})
                result.moved_files += 1

    if write_journal and moves:
        result.journal = _write_journal(root, moves)
    return result


def _write_journal(root: Path, moves: list[dict]) -> Path:
    journal_dir = root / JOURNAL_DIR
    journal_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = journal_dir / f"undo-{stamp}.json"
    payload = {
        "root": str(root),
        "time": datetime.now().isoformat(timespec="seconds"),
        "moves": moves,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def list_journals(root: str | Path) -> list[Path]:
    journal_dir = Path(root).resolve() / JOURNAL_DIR
    if not journal_dir.is_dir():
        return []
    return sorted(journal_dir.glob("undo-*.json"), reverse=True)


def read_journal(journal_path: str | Path) -> dict:
    return json.loads(Path(journal_path).read_text(encoding="utf-8"))


@dataclass
class JournalSummary:
    """一批记录在列表里需要的那几项：时间、文件数、体积、是否已撤销。"""

    path: Path
    time: str
    files: int
    size: int
    undone_at: str | None = None

    @property
    def undone(self) -> bool:
        return bool(self.undone_at)


def summarize_journal(journal_path: str | Path) -> JournalSummary:
    path = Path(journal_path)
    data = read_journal(path)
    moves = data.get("moves") or []
    size = 0
    for move in moves:
        # 撤销过的批次文件已经搬回原位，落点找不到就退回到原位置去量
        for key in ("dst", "src"):
            try:
                size += Path(move[key]).stat().st_size
                break
            except (OSError, KeyError, TypeError):
                continue
    return JournalSummary(
        path=path,
        time=data.get("time") or path.stem.replace("undo-", ""),
        files=len(moves),
        size=size,
        undone_at=data.get("undone_at"),
    )


def list_summaries(root: str | Path) -> list[JournalSummary]:
    """按时间倒序列出该文件夹的历史批次，坏记录跳过而不是报错。"""
    summaries = []
    for journal in list_journals(root):
        try:
            summaries.append(summarize_journal(journal))
        except (OSError, ValueError):
            continue
    return summaries


def latest_journal(root: str | Path) -> Path | None:
    """最新一条**还没撤销**的记录；撤销过的批次不应该再被当作“上次”。"""
    for journal in list_journals(root):
        try:
            if not read_journal(journal).get("undone_at"):
                return journal
        except (OSError, ValueError):
            continue
    return None


def mark_undone(journal_path: str | Path) -> None:
    """在记录里写上撤销时间；文件保留，历史和“已撤销”状态都还在。"""
    path = Path(journal_path)
    data = read_journal(path)
    data["undone_at"] = datetime.now().isoformat(timespec="seconds")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def undo_journal(journal_path: str | Path) -> UndoResult:
    journal_path = Path(journal_path)
    data = json.loads(journal_path.read_text(encoding="utf-8"))
    root = Path(data.get("root", journal_path.parent.parent)).resolve()
    result = UndoResult()

    for move in reversed(data.get("moves", [])):
        src, dst = Path(move["src"]), Path(move["dst"])
        if not dst.exists():
            result.errors.append(f"{dst.name}：已不存在，跳过")
            continue
        if src.exists():
            result.errors.append(f"{src.name}：原位置已有同名文件，跳过")
            continue
        try:
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(src))
            result.restored += 1
        except Exception as exc:
            result.errors.append(f"{dst.name}：{exc}")
            continue
        _prune_empty_dirs(dst.parent, root)

    if result.restored and not result.errors:
        # 不删记录：写明撤销时间，列表里标记为已撤销、不再允许重复撤销。
        try:
            mark_undone(journal_path)
        except OSError as exc:
            result.errors.append(f"记录未能标记为已撤销：{exc}")
    return result


def _prune_empty_dirs(folder: Path, root: Path) -> None:
    current = folder
    while current != root and root in current.parents:
        try:
            if any(current.iterdir()):
                return
            current.rmdir()
        except OSError:
            return
        current = current.parent


def human_size(size: int) -> str:
    """把字节数写成人能一眼比较的样子。"""
    if size < 1024:
        return f"{size} B"
    for unit in ("KB", "MB", "GB"):
        size /= 1024.0
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"
    return f"{size:.1f} GB"
