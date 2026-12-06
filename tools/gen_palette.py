"""从 seed 色生成 Material 3 语义色角色，写回 ``song_sorter/qtheme.py`` 的 PALETTES。

依赖 Node 与 Google 官方 ``@material/material-color-utilities``（安装在 tools/ 下）。
生成结果落在 qtheme.py 的静态常量里，运行时零依赖。

用法：
    python tools/gen_palette.py            # 用默认 seed
    python tools/gen_palette.py "#6750A4"  # 指定 seed 色
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
QTHEME = ROOT / "song_sorter" / "qtheme.py"


def run_node(seed: str) -> dict:
    proc = subprocess.run(
        ["node", str(TOOLS_DIR / "gen_palette.cjs"), seed],
        cwd=TOOLS_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def format_palettes(data: dict) -> str:
    """把 JSON 里的两套角色格式化成 PALETTES 的 Python 字面量。"""
    lines = ["PALETTES = {"]
    for theme in ("light", "dark"):
        lines.append(f'    "{theme}": {{')
        for role, color in data[theme].items():
            lines.append(f'        "{role}": "{color}",')
        lines.append("    },")
    lines.append("}")
    return "\n".join(lines)


def write_back(block: str) -> None:
    """用括号计数精确定位并替换 qtheme.py 里的 PALETTES 块。"""
    text = QTHEME.read_text(encoding="utf-8")
    start = text.index("PALETTES = {")
    depth = 0
    i = text.index("{", start)
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                break
        i += 1
    QTHEME.write_text(text[:start] + block + text[i + 1 :], encoding="utf-8")


def main() -> int:
    seed = (sys.argv[1] if len(sys.argv) > 1 else "#2F6FEB").strip()
    data = run_node(seed)
    if set(data["light"]) != set(data["dark"]):
        raise SystemExit("浅深两套角色键不一致，中止写回。")
    write_back(format_palettes(data))
    print(f"已用 seed {data['seed']} 生成 {len(data['light'])} 个角色，写回 {QTHEME.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
