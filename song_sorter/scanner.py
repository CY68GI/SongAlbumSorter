"""扫描目录、配对歌词、生成可预览的整理计划。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .metadata import LYRIC_EXTS, LYRIC_EXTS_EXACT_ONLY, MEDIA_EXTS, read_metadata
from .naming import UNKNOWN_ALBUM, album_folder_name, sanitize_component, unique_path

CONFLICT_SKIP = "skip"
CONFLICT_RENAME = "rename"
CONFLICT_OVERWRITE = "overwrite"
CONFLICT_CHOICES = (CONFLICT_SKIP, CONFLICT_RENAME, CONFLICT_OVERWRITE)

CONFLICT_LABELS = {
    CONFLICT_SKIP: "跳过",
    CONFLICT_RENAME: "重命名",
    CONFLICT_OVERWRITE: "覆盖",
}

STRUCTURE_ALBUM = "album"
STRUCTURE_ARTIST_ALBUM = "artist_album"
STRUCTURE_LABELS = {
    STRUCTURE_ALBUM: "只分专辑一层",
    STRUCTURE_ARTIST_ALBUM: "歌手 / 专辑 两层",
}

UNKNOWN_FOLDER = "folder"  # 放进「未知专辑」
UNKNOWN_SKIP = "skip"  # 保持原地

STATUS_MOVE = "move"
STATUS_SKIP = "skip"
STATUS_CONFLICT = "conflict"
STATUS_ERROR = "error"
ACTIVE_STATUSES = (STATUS_MOVE,)


@dataclass
class Track:
    path: Path
    title: str = ""
    artist: str = ""
    album: str = ""
    album_artist: str = ""
    track_no: int | None = None
    source: str = "filename"
    companions: list[Path] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def path_artist(self) -> str:
        return self.album_artist or self.artist


def _iter_files(folder: Path):
    """只给出根层的音频文件；子文件夹里的文件已经被视为分好类了。"""
    for path in folder.glob("*"):
        if path.is_file() and path.suffix.lower() in MEDIA_EXTS and not path.name.startswith("."):
            yield path


def _index_lyrics(folder: Path) -> dict[Path, list[Path]]:
    allowed = LYRIC_EXTS | LYRIC_EXTS_EXACT_ONLY
    index: dict[Path, list[Path]] = {}
    for path in folder.glob("*"):
        if not path.is_file() or path.suffix.lower() not in allowed:
            continue
        if path.name.startswith("."):
            continue
        index.setdefault(path.parent, []).append(path)
    return index


def count_subfolders(folder: str | Path) -> int:
    """数一数根层下有几个可见的子文件夹，用来解释“为什么一首都没有”。

    只列目录项，不进入任何目录，也不读任何标签。
    """
    try:
        return sum(1 for p in Path(folder).iterdir() if p.is_dir() and not p.name.startswith("."))
    except OSError:
        return 0


def count_audio(folder: str | Path) -> int:
    """数根层有几个音频文件：只列目录项、不读标签，上万个文件也很快。"""
    try:
        return sum(1 for _ in _iter_files(Path(folder)))
    except OSError:
        return 0


def _pick_companions(media: Path, candidates: list[Path], used: set[Path]) -> list[Path]:
    """先找完全同名的歌词，再允许唯一的前缀匹配。"""
    stem = media.stem.lower()
    picked: list[Path] = []
    rest: list[Path] = []

    for cand in candidates:
        if cand in used:
            continue
        if cand.stem.lower() == stem:
            picked.append(cand)
            used.add(cand)
        else:
            rest.append(cand)

    if picked:
        return picked

    fuzzy = [
        c
        for c in rest
        if c.suffix.lower() not in LYRIC_EXTS_EXACT_ONLY
        and (
            c.stem.lower().startswith(stem)
            or stem.startswith(c.stem.lower())
        )
    ]
    if len(fuzzy) == 1:
        chosen = fuzzy[0]
        picked.append(chosen)
        used.add(chosen)
    return picked


def scan_folder(folder: str | Path, limit: int | None = None) -> list[Track]:
    """扫描根层的音频文件。子文件夹一律视为已分类，不读取、不返回。

    ``limit`` 在读取标签之前截断，所以“每批 200”同时也限住了单次扫描的耗时，
    不是“先读完全部再截前 200”。排序按文件名，同一批重复扫描得到同一集合。
    """
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir():
        raise NotADirectoryError(f"文件夹不存在：{folder}")

    paths = sorted(_iter_files(folder), key=lambda p: p.name.lower())
    if limit is not None:
        paths = paths[: max(int(limit), 0)]

    lyrics_index = _index_lyrics(folder)
    used_lyrics: set[Path] = set()
    tracks: list[Track] = []

    for media in paths:
        meta = read_metadata(media)
        track = Track(
            path=media,
            title=meta["title"],
            artist=meta["artist"],
            album=meta["album"],
            album_artist=meta["album_artist"],
            track_no=meta["track_no"],
            source=meta["source"],
            warnings=list(meta["warnings"]),
        )

        if not track.album:
            track.album = UNKNOWN_ALBUM
            track.warnings.append("缺少专辑标签，将放入「未知专辑」")
            track.source = "none"

        track.companions = _pick_companions(media, lyrics_index.get(media.parent, []), used_lyrics)
        tracks.append(track)

    return tracks


@dataclass
class PlanItem:
    track: Track
    album: str
    enabled: bool = True
    status: str = STATUS_MOVE
    target_dir: Path | None = None
    target_file: Path | None = None
    companion_targets: list[tuple[Path, Path]] = field(default_factory=list)
    note: str = ""

    @property
    def name(self) -> str:
        return self.track.path.name

    @property
    def artist(self) -> str:
        return self.track.path_artist


def make_items(tracks: list[Track]) -> list[PlanItem]:
    """把扫描结果包成可编辑的计划项，初始全部勾选。"""
    return [PlanItem(track=track, album=track.album) for track in tracks]


def refresh_plan(
    items: list[PlanItem],
    root: str | Path,
    structure: str = STRUCTURE_ALBUM,
    conflict: str = CONFLICT_SKIP,
    unknown: str = UNKNOWN_FOLDER,
) -> list[PlanItem]:
    """按当前设置重算每一条的目标路径与状态（不改动磁盘）。

    ``enabled`` 只表示用户是否勾选，这里绝不改动它；
    能不能搬由 ``status`` 判断。每次调用都会完整重算，
    所以改了专辑名或换了设置后结果都会跟着变。
    """
    root = Path(root).resolve()
    claimed: dict[Path, PlanItem] = {}

    for item in items:
        item.note = ""
        item.companion_targets = []
        album = sanitize_component(item.album or UNKNOWN_ALBUM, fallback=UNKNOWN_ALBUM)
        target_rel = album_folder_name(album, item.artist, structure)
        target_dir = root / target_rel
        target_file = target_dir / item.track.path.name

        item.target_dir = target_dir
        item.target_file = target_file

        if item.track.album == UNKNOWN_ALBUM and unknown == UNKNOWN_SKIP:
            item.status = STATUS_SKIP
            item.note = "缺少专辑标签（保持原地）"
            continue

        # 同一批里两个文件抢同一个目标名
        if target_file in claimed:
            item.status = STATUS_CONFLICT
            item.note = f"与其他文件同名：{claimed[target_file].name}"
            continue

        if target_file.exists():
            if conflict == CONFLICT_RENAME:
                target_file = unique_path(target_file)
                item.target_file = target_file
                item.note = "目标已存在，自动改名"
            elif conflict == CONFLICT_OVERWRITE:
                item.note = "目标已存在，将覆盖"
            else:
                item.status = STATUS_SKIP
                item.note = "目标已存在（跳过）"
                claimed[target_file] = item
                continue

        item.status = STATUS_MOVE
        if item.track.album == UNKNOWN_ALBUM and not item.note:
            item.note = "缺少专辑标签"
        claimed[target_file] = item

        for companion in item.track.companions:
            if companion.stem == item.track.path.stem:
                cname = target_file.stem + companion.suffix
            else:
                cname = companion.name
            item.companion_targets.append((companion, target_dir / cname))

    return items


def summarize(items: list[PlanItem]) -> dict:
    counts = {STATUS_MOVE: 0, STATUS_SKIP: 0, STATUS_CONFLICT: 0, STATUS_ERROR: 0}
    for item in items:
        counts[item.status] = counts.get(item.status, 0) + 1
    return {
        "total": len(items),
        **counts,
        "selected": sum(1 for i in items if i.enabled and i.status == STATUS_MOVE),
        "albums": len({str(i.target_dir) for i in items if i.target_dir}),
        "lyrics": sum(len(i.companion_targets) for i in items if i.status == STATUS_MOVE),
    }


# 每批处理数量：默认 200，用户可改，硬上限 1000。
BATCH_DEFAULT = 200
BATCH_MIN = 1
BATCH_MAX = 1000


def parse_batch_limit(raw: str) -> tuple[int, bool]:
    """解析每批数量，返回 (生效值, 是否回落)。只认半角阿拉伯数字。"""
    text = (raw or "").strip()
    if text.isascii() and text.isdigit():
        value = int(text)
        if BATCH_MIN <= value <= BATCH_MAX:
            return value, False
    return BATCH_DEFAULT, True
