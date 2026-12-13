"""打包冒烟：在真实 exe 上打开「执行移动」确认，断言对话框可见，取消后文件数不变。

    python tools/exe_smoke.py                       # 用 dist 里最新版本的 exe
    python tools/exe_smoke.py --exe path/to/app.exe

全程不移动鼠标：用 Windows UI Automation 按名称找到按钮并 Invoke，用
PrintWindow 只截目标窗口。临时配置与合成曲库都放在系统临时目录，退出清理。
退出码：0 通过；1 断言失败；2 环境不可用（没有窗口、UIA 或 exe）。
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import ctypes.wintypes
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.fixtures import make_case_library  # noqa: E402

WINDOW_TITLE = "专辑整理器"
ARTIFACTS = ROOT / "build" / "test-artifacts"
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)


def windows_titled() -> dict[int, str]:
    found: dict[int, str] = {}

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if not length:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        if buf.value.startswith(WINDOW_TITLE):
            found[int(hwnd)] = buf.value
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return found


def powershell(script: str, timeout: int = 60) -> str:
    preamble = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
    encoded = base64.b64encode((preamble + script).encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError(f"PowerShell 调用失败：{result.stderr.strip()[:400]}")
    return result.stdout.strip()


def uia_snapshot(hwnd: int) -> list[dict]:
    script = f"""
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$el = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]::new({hwnd}))
$all = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants,
    [System.Windows.Automation.Condition]::TrueCondition)
$rows = @()
foreach ($e in $all) {{
    $c = $e.Current
    $rows += [pscustomobject]@{{
        name = $c.Name
        type = $c.ControlType.ProgrammaticName
        offscreen = $c.IsOffscreen
        enabled = $c.IsEnabled
    }}
}}
ConvertTo-Json -InputObject @($rows) -Compress
"""
    raw = powershell(script)
    data = json.loads(raw) if raw else []
    if isinstance(data, dict):
        data = [data]
    return data


def uia_invoke(hwnd: int, name: str, control_type: str = "ControlType.Button") -> bool:
    script = f"""
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$el = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]::new({hwnd}))
$cond = New-Object System.Windows.Automation.AndCondition(
    (New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, '{name}')),
    (New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::{control_type.replace('ControlType.', '')})))
$btn = $el.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
if ($null -eq $btn) {{
    Write-Output '{{"ok":false}}'
}} else {{
    $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
    Write-Output '{{"ok":true}}'
}}
"""
    return bool(json.loads(powershell(script)).get("ok"))


class Screen:
    """PrintWindow 截取目标窗口，不抓整屏。"""

    class BMIH(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32),
            ("biWidth", ctypes.c_int32),
            ("biHeight", ctypes.c_int32),
            ("biPlanes", ctypes.c_uint16),
            ("biBitCount", ctypes.c_uint16),
            ("biCompression", ctypes.c_uint32),
            ("biSizeImage", ctypes.c_uint32),
            ("biXPelsPerMeter", ctypes.c_int32),
            ("biYPelsPerMeter", ctypes.c_int32),
            ("biClrUsed", ctypes.c_uint32),
            ("biClrImportant", ctypes.c_uint32),
        ]

    @staticmethod
    def save(hwnd: int, out: Path) -> bool:
        rect = ctypes.wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width <= 0 or height <= 0:
            return False
        hdc = user32.GetWindowDC(hwnd)
        mem = gdi32.CreateCompatibleDC(hdc)
        bmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
        gdi32.SelectObject(mem, bmp)
        try:
            user32.PrintWindow(hwnd, mem, 2)
            info = Screen.BMIH(ctypes.sizeof(Screen.BMIH), width, -height, 1, 32, 0, width * height * 4, 0, 0, 0, 0)
            buf = ctypes.create_string_buffer(width * height * 4)
            gdi32.GetDIBits(mem, bmp, 0, height, buf, ctypes.byref(info), 0)
            from PySide6.QtGui import QImage

            image = QImage(bytes(buf), width, height, width * 4, QImage.Format_ARGB32).copy()
            out.parent.mkdir(parents=True, exist_ok=True)
            return image.save(str(out))
        finally:
            gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(mem)
            user32.ReleaseDC(hwnd, hdc)


def write_config(appdata: Path, library: Path) -> None:
    folder = appdata / "SongAlbumSorter"
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "folder": str(library),
        "structure": "album",
        "conflict": "skip",
        "unknown": "folder",
        "lyrics": True,
        "theme": "light",
        "batch_limit": 200,
    }
    (folder / "config.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def wait_for(predicate, timeout: float, step: float = 0.3):
    end = time.time() + timeout
    while time.time() < end:
        value = predicate()
        if value:
            return value
        time.sleep(step)
    return None


def default_exe() -> Path:
    text = (ROOT / "song_sorter" / "__init__.py").read_text(encoding="utf-8")
    version = re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)
    return ROOT / "dist" / f"SongAlbumSorter-{version}.exe"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="打包冒烟")
    parser.add_argument("--exe", type=Path, default=None)
    args = parser.parse_args(argv)

    exe = Path(args.exe) if args.exe else default_exe()
    if not exe.exists():
        print(f"exe 不存在：{exe}")
        return 2

    workspace = Path(tempfile.mkdtemp(prefix="sas_smoke_"))
    appdata = workspace / "appdata"
    library = workspace / "library"
    appdata.mkdir(parents=True, exist_ok=True)
    make_case_library(library)
    write_config(appdata, library)
    before = len(list(library.glob("*.flac")))

    env = {key: value for key, value in os.environ.items() if key != "QT_QPA_PLATFORM"}
    env["APPDATA"] = str(appdata)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(ROOT)

    known = set(windows_titled())
    process = subprocess.Popen([str(exe), str(library)], cwd=str(exe.parent), env=env)
    hwnd = 0
    try:
        hwnd = wait_for(lambda: next(iter(set(windows_titled()) - known), 0), 40) or 0
        if not hwnd:
            print("没有找到应用窗口")
            return 2

        # 等主操作可用（扫描完成）
        ready = wait_for(
            lambda: any(
                row["name"] == "执行移动" and row["type"] == "ControlType.Button" and not row["offscreen"]
                for row in uia_snapshot(hwnd)
            ),
            40,
        )
        if not ready:
            dump = uia_snapshot(hwnd)
            print("主操作迟迟不可用（扫描未完成？）")
            print(json.dumps([row for row in dump if row["name"]][:40], ensure_ascii=False)[:1500])
            return 1

        if not uia_invoke(hwnd, "执行移动"):
            print("无法触发主操作")
            return 1

        rows: list[dict] = []

        def dialog_rows() -> bool:
            nonlocal rows
            rows = uia_snapshot(hwnd)
            return any(
                row["name"] == "取消" and row["type"] == "ControlType.Button" and not row["offscreen"]
                for row in rows
            )

        cancel_visible = wait_for(dialog_rows, 15)
        if not cancel_visible:
            ARTIFACTS.mkdir(parents=True, exist_ok=True)
            Screen.save(hwnd, ARTIFACTS / "exe-smoke-dialog.png")
            print("对话框里没有可见的「取消」按钮")
            print(json.dumps(rows, ensure_ascii=False)[:800])
            return 1

        has_title = any(
            row["name"] == "执行移动" and row["type"] == "ControlType.Text" and not row["offscreen"]
            for row in rows
        )
        confirm_buttons = [
            row for row in rows
            if row["name"] == "执行移动" and row["type"] == "ControlType.Button" and not row["offscreen"]
        ]
        if not has_title or len(confirm_buttons) < 2:
            ARTIFACTS.mkdir(parents=True, exist_ok=True)
            Screen.save(hwnd, ARTIFACTS / "exe-smoke-dialog.png")
            print(f"对话框结构不完整：标题={has_title}，执行按钮数={len(confirm_buttons)}")
            return 1

        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        Screen.save(hwnd, ARTIFACTS / "exe-smoke-dialog.png")

        if not uia_invoke(hwnd, "取消"):
            print("无法点击取消")
            return 1
        closed = wait_for(
            lambda: not any(
                row["name"] == "取消" and row["type"] == "ControlType.Button"
                for row in uia_snapshot(hwnd)
            ),
            15,
        )
        if not closed:
            print("取消后对话框没有关闭")
            return 1

        after = len(list(library.glob("*.flac")))
        if after != before:
            print(f"取消后文件数变化：{before} -> {after}")
            return 1
        print(f"冒烟通过：对话框可见，取消后仍有 {after} 个 flac")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"冒烟无法执行：{exc}")
        if hwnd:
            ARTIFACTS.mkdir(parents=True, exist_ok=True)
            Screen.save(hwnd, ARTIFACTS / "exe-smoke-error.png")
        return 2
    finally:
        if hwnd:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        shutil.rmtree(workspace, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
