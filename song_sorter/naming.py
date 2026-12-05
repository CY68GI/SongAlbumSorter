"""文件夹名清洗规则。

Windows 不允许的字符会被替换成视觉上等价的全角字符，
这样既保住了原来的信息，又不会出现非法路径。
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

# Windows 不允许的九个字符 -> 全角替代
ILLEGAL_MAP = {
    "/": "／",
    "\\": "＼",
    ":": "：",
    "*": "＊",
    "?": "？",
    '"': "＂",
    "<": "＜",
    ">": "＞",
    "|": "｜",
}

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_SPACE_RE = re.compile(r"\s+")

_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

# 目录名长度上限：Windows 整条路径 260 字符，留足余量。
MAX_ALBUM_LEN = 90
MAX_ARTIST_LEN = 60

UNKNOWN_ALBUM = "未知专辑"
UNKNOWN_ARTIST = "未知歌手"
UNTITLED = "未命名"


def sanitize_component(name: str, max_len: int = MAX_ALBUM_LEN, fallback: str = UNTITLED) -> str:
    """把任意文本变成安全的单层文件夹名。"""
    if not name:
        return fallback

    chars = []
    for ch in name:
        ch = ILLEGAL_MAP.get(ch, ch)
        if ord(ch) < 32 or ord(ch) == 127:
            continue
        chars.append(ch)

    text = "".join(chars)
    text = unicodedata.normalize("NFC", text)
    text = _SPACE_RE.sub(" ", text).strip()
    # Windows 会静默丢掉结尾的点和空格
    text = text.rstrip(". ")
    if not text:
        return fallback

    if text.upper() in _RESERVED:
        text = "_" + text

    if len(text) > max_len:
        text = text[:max_len].rstrip(". ") or fallback
    return text


def album_folder_name(album: str, artist: str = "", structure: str = "album") -> Path:
    """返回相对目标路径（专辑一层，或 歌手/专辑 两层）。"""
    album_part = sanitize_component(album, MAX_ALBUM_LEN, UNKNOWN_ALBUM).strip()
    album_part = album_part or UNKNOWN_ALBUM
    if structure == "artist_album":
        artist_part = sanitize_component(artist, MAX_ARTIST_LEN, UNKNOWN_ARTIST).strip()
        artist_part = artist_part or UNKNOWN_ARTIST
        return Path(artist_part) / album_part
    return Path(album_part)


def unique_path(path: Path) -> Path:
    """同名冲突时生成 “名称 (2).扩展名”。"""
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    n = 2
    while True:
        candidate = path.with_name(f"{stem} ({n}){suffix}")
        if not candidate.exists():
            return candidate
        n += 1
