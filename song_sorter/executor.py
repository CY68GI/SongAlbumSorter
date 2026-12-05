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


def latest_journal(root: str | Path) -> Path | None:
    journals = list_journals(root)
    return journals[0] if journals else None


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
        journal_path.unlink(missing_ok=True)
        try:
            journal_path.parent.rmdir()  # 日志目录空了就一并清掉
        except OSError:
            pass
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
