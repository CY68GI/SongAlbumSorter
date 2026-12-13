"""统一校验入口：快速 / 完整 / 发布三档。

    python tools/verify.py --fast      # 单元与离屏渲染测试
    python tools/verify.py --full      # fast + 合成曲库上的界面自检
    python tools/verify.py --release   # full + 打包 + exe 冒烟 + 性能基准
    python tools/verify.py --full --report build/test-report.txt

隔离策略：所有子进程使用本次运行的临时 APPDATA 与临时曲库，退出时清理；
真实配置与真实曲库不会被读写。退出码：0 全部通过，1 测试/断言失败，
2 环境或打包错误（例如 exe 未生成、UI Automation 不可用）。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODES = ("fast", "full", "release")
WORKSPACE_PREFIX = "sas_verify_"


class GateError(RuntimeError):
    """环境类问题：缺文件、打包失败、外部工具不可用。"""


def build_env(offscreen: bool = True, appdata: Path | None = None) -> dict[str, str]:
    """构造子进程环境：离屏平台、临时配置目录、仓库根进 PYTHONPATH。"""
    env = {key: value for key, value in os.environ.items() if key != "QT_QPA_PLATFORM"}
    if offscreen:
        env["QT_QPA_PLATFORM"] = "offscreen"
    if appdata is not None:
        env["APPDATA"] = str(appdata)
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(ROOT) if not existing else str(ROOT) + os.pathsep + existing
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def ensure_workspace_path(path: Path, workspace: Path) -> Path:
    """只允许在本次运行的 sas_verify_* 目录下写曲库，防止误传真实曲库。"""
    resolved = Path(path).resolve()
    root = Path(workspace).resolve()
    if resolved != root and root not in resolved.parents:
        raise GateError(f"拒绝在临时目录之外操作曲库：{resolved}")
    if not root.name.startswith(WORKSPACE_PREFIX):
        raise GateError(f"临时目录前缀不符合 {WORKSPACE_PREFIX}*：{root.name}")
    return resolved


def parse_ran(output: str) -> int | None:
    match = re.search(r"Ran (\d+) tests?", output)
    return int(match.group(1)) if match else None


def app_version() -> str:
    text = (ROOT / "song_sorter" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not match:
        raise GateError("读不到 song_sorter/__init__.py 的 __version__")
    return match.group(1)


def run_child(args: list[str], env: dict[str, str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            [sys.executable, *args],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise GateError(f"子进程超时 {timeout} s：{' '.join(args)}") from exc


def tail(text: str, lines: int = 25) -> str:
    rows = [row for row in text.strip().splitlines() if row.strip()]
    return "\n".join(rows[-lines:])


def make_case_library(folder: Path) -> Path:
    sys.path.insert(0, str(ROOT))
    from tests.fixtures import make_case_library as build

    return build(folder)


class Report:
    def __init__(self, path: Path | None):
        self.path = path
        self.lines: list[str] = []

    def say(self, text: str) -> None:
        print(text)
        self.lines.append(text)

    def write(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def layer_unit(env: dict[str, str], report: Report) -> None:
    started = time.perf_counter()
    result = run_child(["-m", "unittest", "discover", "-s", "tests"], env, timeout=600)
    elapsed = time.perf_counter() - started
    output = result.stdout + result.stderr
    if result.returncode != 0:
        report.say(tail(output))
        raise AssertionError("单元/渲染测试失败")
    count = parse_ran(output)
    report.say(f"[fast] {count if count is not None else '?'} tests, {elapsed:.1f} s, OK")


def layer_scenario(env: dict[str, str], workspace: Path, report: Report) -> None:
    library = ensure_workspace_path(workspace / "library", workspace)
    make_case_library(library)
    started = time.perf_counter()
    result = run_child(["tests/gui_check.py", str(library)], env, timeout=600)
    elapsed = time.perf_counter() - started
    if result.returncode != 0:
        report.say(tail(result.stdout + result.stderr))
        raise AssertionError("界面场景自检失败")
    report.say(f"[scenario] 5 首合成曲库，{elapsed:.1f} s, OK")


def layer_build(env: dict[str, str], report: Report) -> Path:
    started = time.perf_counter()
    result = run_child(["build.py"], env, timeout=1800)
    elapsed = time.perf_counter() - started
    if result.returncode != 0:
        report.say(tail(result.stdout + result.stderr))
        raise GateError("打包失败")
    exe = ROOT / "dist" / f"SongAlbumSorter-{app_version()}.exe"
    if not exe.exists():
        raise GateError(f"没有找到打包产物：{exe}")
    report.say(f"[build] {exe.name}, {elapsed:.1f} s, OK")
    return exe


def layer_smoke(env: dict[str, str], exe: Path, report: Report) -> None:
    started = time.perf_counter()
    result = run_child(["tools/exe_smoke.py", "--exe", str(exe)], env, timeout=300)
    elapsed = time.perf_counter() - started
    if result.returncode == 2:
        report.say(tail(result.stdout + result.stderr))
        raise GateError("exe 冒烟无法执行（缺少 UI Automation 或窗口）")
    if result.returncode != 0:
        report.say(tail(result.stdout + result.stderr))
        raise AssertionError("exe 冒烟断言失败")
    report.say(f"[smoke] 对话框可见 + 取消无改动，{elapsed:.1f} s, OK")


def layer_bench(env: dict[str, str], report: Report) -> None:
    started = time.perf_counter()
    result = run_child(["tests/bench_render.py", "--count", "1000", "--json"], env, timeout=900)
    elapsed = time.perf_counter() - started
    if result.returncode != 0:
        report.say(tail(result.stdout + result.stderr))
        raise AssertionError("性能基准未达标")
    payload = None
    for line in reversed(result.stdout.strip().splitlines()):
        if line.startswith("{"):
            payload = json.loads(line)
            break
    if payload is None:
        raise GateError("基准没有输出可解析的 JSON 摘要")
    limits = payload["limits"]
    report.say(
        f"[bench] {payload['count']} 行：首屏 {payload['first_paint_ms']} ms（≤{limits['first_paint_ms']:.0f}）、"
        f"内存 +{payload['memory_increase_mb']} MB（≤{limits['memory_mb']:.0f}），{elapsed:.1f} s, OK"
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="项目统一校验")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fast", action="store_const", const="fast", dest="mode")
    group.add_argument("--full", action="store_const", const="full", dest="mode")
    group.add_argument("--release", action="store_const", const="release", dest="mode")
    parser.add_argument("--report", type=Path, default=None, help="把同样的输出写入文件")
    parser.set_defaults(mode="fast")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = Report(args.report)
    workspace = Path(tempfile.mkdtemp(prefix=WORKSPACE_PREFIX))
    appdata = workspace / "appdata"
    appdata.mkdir(parents=True, exist_ok=True)
    env = build_env(offscreen=True, appdata=appdata)
    exe: Path | None = None
    exit_code = 0
    try:
        layer_unit(env, report)
        if args.mode in ("full", "release"):
            layer_scenario(env, workspace, report)
        if args.mode == "release":
            exe = layer_build(env, report)
            layer_smoke(build_env(offscreen=False), exe, report)
            layer_bench(env, report)
    except AssertionError as exc:
        report.say(f"[{args.mode}] FAILED: {exc}")
        exit_code = 1
    except GateError as exc:
        report.say(f"[{args.mode}] ERROR: {exc}")
        exit_code = 2
    except KeyboardInterrupt:
        report.say(f"[{args.mode}] 已中断")
        exit_code = 2
    finally:
        shutil.rmtree(workspace, ignore_errors=True)
        report.write()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
