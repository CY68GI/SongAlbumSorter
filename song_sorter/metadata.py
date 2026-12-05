"""读取音频标签。

优先用 mutagen（flac / mp3 / m4a / ogg / wav 都支持）；
mutagen 缺失或读取失败时退回文件名解析，不让软件直接罢工。
"""

from __future__ import annotations

import re
from pathlib import Path

try:  # pragma: no cover - 取决于运行环境
    from mutagen import File as _MutagenFile
except Exception:  # pragma: no cover
    _MutagenFile = None

MEDIA_EXTS = {
    ".flac",
    ".mp3",
    ".m4a",
    ".mp4",
    ".aac",
    ".ogg",
    ".oga",
    ".opus",
    ".wav",
    ".wma",
    ".ape",
    ".aiff",
    ".aif",
}

# 会被当成歌词一起搬走的扩展名
LYRIC_EXTS = {".lrc", ".ass", ".ssa", ".srt", ".ksc", ".qrc", ".krc"}
# .txt 太容易误伤（readme 之类），只在文件名完全一致时才带上
LYRIC_EXTS_EXACT_ONLY = {".txt"}

_SPLIT_RE = re.compile(r"\s+-\s+")


def parse_filename(stem: str) -> tuple[str, str]:
    """把 “标题 - 歌手” 拆开；拆不出就整段当标题。"""
    parts = [p.strip() for p in _SPLIT_RE.split(stem) if p.strip()]
    if len(parts) >= 2:
        return parts[0], parts[-1]
    return stem.strip(), ""


def _first(tags, *keys: str) -> str:
    for key in keys:
        try:
            value = tags.get(key)
        except Exception:
            value = None
        if not value:
            continue
        if isinstance(value, (list, tuple)):
            value = value[0] if value else ""
        text = str(value).strip()
        if text:
            return text
    return ""


def _parse_track_number(raw: str) -> int | None:
    match = re.match(r"\s*(\d+)", raw or "")
    return int(match.group(1)) if match else None


def read_metadata(path: Path) -> dict:
    """返回 title / artist / album / album_artist / track_no / source / warnings。"""
    info = {
        "title": "",
        "artist": "",
        "album": "",
        "album_artist": "",
        "track_no": None,
        "source": "filename",
        "warnings": [],
    }
    tags = None
    if _MutagenFile is not None:
        try:
            audio = _MutagenFile(str(path), easy=True)
        except Exception as exc:  # 损坏文件、未知格式
            info["warnings"].append(f"读取标签失败：{exc}")
            audio = None
        if audio is not None:
            tags = audio.tags or {}
            info["title"] = _first(tags, "title", "TIT2")
            info["artist"] = _first(tags, "artist", "albumartist")
            info["album_artist"] = _first(tags, "albumartist", "album artist", "album_artist")
            info["album"] = _first(tags, "album", "TALB")
            info["track_no"] = _parse_track_number(_first(tags, "tracknumber", "track"))
            if info["album"]:
                info["source"] = "tag"
    else:  # pragma: no cover
        info["warnings"].append("未安装 mutagen，改用文件名解析")

    if not info["title"] or not info["artist"]:
        fname_title, fname_artist = parse_filename(path.stem)
        info["title"] = info["title"] or fname_title
        info["artist"] = info["artist"] or fname_artist
    return info
