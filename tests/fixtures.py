"""测试素材：迷你 FLAC、合成曲库与曲库指纹。

迷你 FLAC 只有 STREAMINFO 与 VORBIS_COMMENT 两个元数据块，~114 字节，
mutagen 读得出标签，因此扫描与读标签成本跟真实文件同一量级；界面自检、
性能基准与打包冒烟共用这一份，避免各写一套生成器。
"""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

# 5 首：4 个已知专辑（含同一专辑两首、单曲专辑、日文长名），最后 1 首无专辑标签
CASE_TRACKS: tuple[tuple[str | None, str, str], ...] = (
    ("PUZZLE/Revive", "倉木麻衣", "PUZZLE"),
    ("PUZZLE/Revive", "倉木麻衣", "Revive"),
    ("Secret of my heart", "倉木麻衣", "Secret of my heart"),
    ("オリジナルサウンドトラック", "和田薫", "時代を越える想い"),
    (None, "倉木麻衣", "風のららら"),
)


def _block(kind: int, payload: bytes, last: bool = False) -> bytes:
    header = bytes([(0x80 if last else 0) | kind])
    return header + struct.pack(">I", len(payload))[1:] + payload


def tiny_flac(album: str | None, artist: str, title: str) -> bytes:
    """最小可解析 FLAC：采样率/声道/位深/总样本数齐全，否则 mutagen 会拒读。

    ``album`` 传 ``None`` 或空串时不写 ALBUM 标签，用来模拟"无专辑标签"。
    """
    tail = (44100 << 44) | (1 << 41) | (15 << 36) | 44100
    streaminfo = struct.pack(">HH", 4096, 4096) + b"\x00" * 6 + tail.to_bytes(8, "big") + b"\x00" * 16
    pairs = [("ARTIST", artist), ("TITLE", title)]
    if album:
        pairs.insert(0, ("ALBUM", album))
    comment = struct.pack("<I", 5) + b"bench" + struct.pack("<I", len(pairs))
    for key, value in pairs:
        raw = f"{key}={value}".encode("utf-8")
        comment += struct.pack("<I", len(raw)) + raw
    return b"fLaC" + _block(0, streaminfo) + _block(4, comment, last=True)


def make_library(folder: Path, count: int, per_album: int = 10) -> Path:
    """性能基准用的合成曲库：``count`` 首，每 ``per_album`` 首同专辑。"""
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        album = f"专辑 {index // per_album + 1:03d}"
        artist = f"歌手 {index % 7 + 1}"
        title = f"曲目 {index + 1:04d}"
        path = folder / f"{title} - {artist}.flac"
        if not path.exists():
            path.write_bytes(tiny_flac(album, artist, title))
    return folder


def make_case_library(folder: Path) -> Path:
    """界面自检与冒烟用的 5 首曲库：4 个已知专辑 + 1 首无专辑标签，每首带同名歌词。"""
    folder.mkdir(parents=True, exist_ok=True)
    for album, artist, title in CASE_TRACKS:
        path = folder / f"{title} - {artist}.flac"
        path.write_bytes(tiny_flac(album, artist, title))
        path.with_suffix(".lrc").write_text(f"[ti:{title}]\n[ar:{artist}]\n", encoding="utf-8")
    return folder


def library_fingerprint(folder: Path) -> dict[str, tuple[int, str]]:
    """曲库媒体指纹：相对路径 -> (字节数, sha256)，用于断言运行前后未被改动。

    隐藏目录（如 ``.song_sorter`` 记录）不计入：它们是运行过程的正常产物，
    不是用户曲库内容。
    """
    root = Path(folder)
    snapshot: dict[str, tuple[int, str]] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        snapshot[path.relative_to(root).as_posix()] = (path.stat().st_size, digest)
    return snapshot
