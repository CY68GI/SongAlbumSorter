"""把本地已有的所有版本发布到 Gitee Release。

正文取自 GitHub 上同名 release（保持一致），附件取 dist/ 里的 GUI 与 CLI 两个 exe。
用法：python tools/gitee_release.py [--only v2.2.0] [--skip-assets]
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

OWNER = "CY68EWZRY"
REPO = "SongAlbumSorter"
API = f"https://gitee.com/api/v5/repos/{OWNER}/{REPO}"
ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
TAGS = ["v1.1.0", "v1.2.0", "v1.3.0", "v2.0.0", "v2.1.0", "v2.2.0", "v2.3.0"]

TOKEN = os.environ.get("GITEE_TOKEN", "")


def request(path: str, data: dict | None = None, *, raw: bytes | None = None,
            headers: dict | None = None, method: str | None = None, timeout: int = 120):
    sep = "&" if "?" in path else "?"
    url = f"{API}{path}{sep}access_token={TOKEN}"
    body = raw if raw is not None else (urllib.parse.urlencode(data).encode() if data else None)
    hdrs = {"User-Agent": "song-album-sorter"}
    if raw is None and data is not None:
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = r.read().decode("utf-8", "replace")
    return json.loads(text) if text.strip() else {}


def github_body(tag: str) -> str:
    out = subprocess.run(["gh", "release", "view", tag, "--json", "body", "-q", ".body"],
                         capture_output=True, text=True, encoding="utf-8")
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[:200])
    return out.stdout


def existing() -> dict[str, dict]:
    rows = request("/releases", method="GET")
    return {r["tag_name"]: r for r in rows}


def create(tag: str, body: str) -> dict:
    return request("/releases", {
        "tag_name": tag,
        "name": tag,
        "body": body,
        "target_commitish": "main",
        "prerelease": "false",
    })


def attach(release_id: int, path: Path) -> dict:
    boundary = "----sas" + uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    payload = head + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    return request(f"/releases/{release_id}/attach_files", raw=payload,
                   headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                   timeout=900)


def main() -> int:
    if not TOKEN:
        print("缺少 GITEE_TOKEN")
        return 2
    only = None
    skip_assets = "--skip-assets" in sys.argv
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1]

    have = existing()
    print(f"Gitee 上已有 {len(have)} 个 release：{sorted(have) or '（无）'}")

    for tag in TAGS:
        if only and tag != only:
            continue
        body = github_body(tag)
        rel = have.get(tag)
        if rel:
            print(f"[{tag}] 已存在，跳过创建（id={rel['id']}）")
        else:
            rel = create(tag, body)
            print(f"[{tag}] 已创建 id={rel['id']}")
            time.sleep(1)

        if skip_assets:
            continue
        version = tag.lstrip("v")
        names = {a["name"] for a in (rel.get("assets") or [])}
        for suffix in ("", "-cli"):
            path = DIST / f"SongAlbumSorter-{version}{suffix}.exe"
            if not path.exists():
                print(f"  ! 缺少 {path}")
                continue
            if path.name in names:
                print(f"  = {path.name} 已上传")
                continue
            started = time.time()
            try:
                res = attach(rel["id"], path)
            except urllib.error.HTTPError as exc:
                print(f"  x {path.name} 上传失败 {exc.code}: {exc.read()[:200]!r}")
                continue
            name = (res.get("name") or path.name) if isinstance(res, dict) else path.name
            print(f"  + {name} 上传完成（{path.stat().st_size / 1e6:.1f} MB，{time.time() - started:.1f}s）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
