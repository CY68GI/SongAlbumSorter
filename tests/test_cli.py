"""命令行：子命令、帮助、确认、退出码、JSON 输出，以及两个入口的隔离。"""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from song_sorter.cli import COMMANDS, main

ROOT = Path(__file__).resolve().parent.parent


class FakeTTY(io.StringIO):
    """冒充终端：``isatty()`` 为真，``readline()`` 返回预设的一行。"""

    def isatty(self) -> bool:  # noqa: D102  与 io.StringIO 的签名一致
        return True


def run(argv, stdin=None):
    """跑一次 main()，返回 (退出码, stdout, stderr)。"""
    out, err = io.StringIO(), io.StringIO()
    saved = sys.stdin
    if stdin is not None:
        sys.stdin = FakeTTY(stdin) if isinstance(stdin, str) else stdin
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
    finally:
        sys.stdin = saved
    return code, out.getvalue(), err.getvalue()


def make_folder(tmp: str, *names: str) -> Path:
    root = Path(tmp)
    for name in names:
        (root / name).write_bytes(b"audio")
    return root


class HelpTest(unittest.TestCase):
    def test_three_help_spellings_are_identical(self):
        outputs = set()
        for flag in ("-h", "--help", "-help"):
            code, out, err = run([flag])
            self.assertEqual(code, 0, flag)
            self.assertEqual(err, "", flag)
            outputs.add(out)
        self.assertEqual(len(outputs), 1, "三种写法的帮助必须完全一致")

    def test_top_help_lists_every_command(self):
        _, out, _ = run(["-h"])
        for command in COMMANDS:
            self.assertIn(command, out)

    def test_subcommand_help_has_options_and_example(self):
        for command in ("scan", "apply", "undo", "history"):
            code, out, _ = run([command, "-h"])
            self.assertEqual(code, 0, command)
            self.assertIn("示例：", out, f"{command} 的帮助缺少示例")
            self.assertIn("folder", out, f"{command} 的帮助缺少位置参数")
        code, out, _ = run(["apply", "-h"])
        self.assertIn("--limit", out)
        self.assertIn("--yes", out)

    def test_version(self):
        code, out, _ = run(["version"])
        self.assertEqual(code, 0)
        self.assertIn("专辑整理器", out)


class DispatchTest(unittest.TestCase):
    def test_unknown_command_lists_commands_and_exits_2(self):
        code, out, err = run(["bogus"])
        self.assertEqual(code, 2)
        self.assertIn("未知命令", err)
        for command in COMMANDS:
            self.assertIn(command, err)

    def test_no_arguments_prints_help_and_exits_2(self):
        code, _, err = run([])
        self.assertEqual(code, 2)
        self.assertIn("usage", err)

    def test_legacy_flat_flags_explain_the_new_form(self):
        code, _, err = run(["--apply"])
        self.assertEqual(code, 2)
        self.assertIn("apply", err)
        self.assertIn("--yes", err)

    def test_legacy_folder_first_form_points_at_scan(self):
        code, _, err = run(["C:/Music"])
        self.assertEqual(code, 2)
        self.assertIn("scan", err)


class ScanTest(unittest.TestCase):
    def test_json_is_parseable_and_describes_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac", "歌B - 歌手.flac")
            code, out, err = run(["scan", str(root), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(err, "", "结果之外的诊断不该混进 stdout")
        payload = json.loads(out)
        self.assertEqual(payload["root"], str(root))
        self.assertEqual(len(payload["items"]), 2)
        self.assertEqual(payload["summary"]["total"], 2)
        first = payload["items"][0]
        for key in ("file", "album", "artist", "target", "status", "enabled", "note", "lyrics"):
            self.assertIn(key, first)

    def test_limit_truncates_and_keeps_rest_for_next_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "a.flac", "b.flac", "c.flac")
            code, out, _ = run(["scan", str(root), "--limit", "2", "--json"])
            payload = json.loads(out)
            self.assertEqual(code, 0)
            self.assertEqual(len(payload["items"]), 2)
            self.assertTrue(payload["truncated"])
            self.assertEqual(payload["root_total"], 3)
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["a.flac", "b.flac", "c.flac"])

    def test_limit_out_of_range_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "a.flac")
            code, _, err = run(["scan", str(root), "--limit", "5000"])
        self.assertEqual(code, 2)
        self.assertIn("--limit", err)

    def test_missing_folder_is_a_usage_error(self):
        code, _, err = run(["scan", str(ROOT / "no-such-folder")])
        self.assertEqual(code, 2)
        self.assertIn("文件夹不存在", err)


class ConfirmTest(unittest.TestCase):
    def test_apply_without_yes_in_a_pipe_moves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            code, _, err = run(["apply", str(root)], stdin=io.StringIO("y\n"))
            self.assertEqual(code, 1)
            self.assertIn("--yes", err)
            self.assertTrue((root / "歌A - 歌手.flac").is_file())

    def test_apply_declined_in_a_terminal_moves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            code, _, _ = run(["apply", str(root)], stdin="n\n")
            self.assertEqual(code, 1)
            self.assertTrue((root / "歌A - 歌手.flac").is_file())
            self.assertFalse((root / ".song_sorter").exists())

    def test_apply_confirmed_in_a_terminal_moves_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            code, _, _ = run(["apply", str(root)], stdin="y\n")
            self.assertEqual(code, 0)
            self.assertFalse((root / "歌A - 歌手.flac").exists())

    def test_scan_never_asks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            code, out, _ = run(["scan", str(root)], stdin="")
        self.assertEqual(code, 0)
        self.assertIn("预演", out)


class HistoryAndUndoTest(unittest.TestCase):
    def _two_batches(self, root: Path):
        run(["apply", str(root), "--yes"])
        make_folder(str(root), "歌B - 歌手.flac")
        run(["apply", str(root), "--yes"])

    def test_history_numbers_batches_newest_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            self._two_batches(root)
            code, out, _ = run(["history", str(root), "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual([b["index"] for b in payload["batches"]], [1, 2])
            for key in ("index", "time", "files", "size", "undone"):
                self.assertIn(key, payload["batches"][0])

    def test_undo_batch_restores_only_that_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            self._two_batches(root)
            self.assertFalse((root / "歌A - 歌手.flac").exists())

            code, out, _ = run(["undo", str(root), "--batch", "2", "--yes"])
            self.assertEqual(code, 0)
            self.assertIn("1", out)  # 已还原 1 个文件
            self.assertTrue((root / "歌A - 歌手.flac").is_file())
            self.assertFalse((root / "歌B - 歌手.flac").exists())

    def test_undo_batch_out_of_range_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            self._two_batches(root)
            code, _, err = run(["undo", str(root), "--batch", "9", "--yes"])
        self.assertEqual(code, 2)
        self.assertIn("9", err)

    def test_undo_needs_a_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            code, _, err = run(["undo", str(root), "--yes"])
        self.assertEqual(code, 2)
        self.assertIn("--last", err)

    def test_undo_last_reports_nothing_left(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            run(["apply", str(root), "--yes"])
            self.assertEqual(run(["undo", str(root), "--last", "--yes"])[0], 0)
            code, _, err = run(["undo", str(root), "--last", "--yes"])
        self.assertEqual(code, 1)
        self.assertIn("没有可撤销", err)

    def test_undo_already_undone_batch_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            run(["apply", str(root), "--yes"])
            run(["undo", str(root), "--batch", "1", "--yes"])
            code, _, err = run(["undo", str(root), "--batch", "1", "--yes"])
        self.assertEqual(code, 1)
        self.assertIn("已经撤销", err)

    def test_undo_without_yes_in_a_pipe_moves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_folder(tmp, "歌A - 歌手.flac")
            run(["apply", str(root), "--yes"])
            code, _, err = run(["undo", str(root), "--last"], stdin=io.StringIO("y\n"))
            self.assertEqual(code, 1)
            self.assertIn("--yes", err)
            self.assertFalse((root / "歌A - 歌手.flac").exists())


class EntryIsolationTest(unittest.TestCase):
    def _run(self, script: str) -> str:
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_cli_entry_loads_no_qt(self):
        script = (
            "import io, contextlib, json, sys\n"
            "sys.argv = ['cli_entry.py', '-h']\n"
            "import cli_entry\n"
            "with contextlib.redirect_stdout(io.StringIO()):\n"
            "    cli_entry.main()\n"
            "print(json.dumps([m for m in sys.modules if m.startswith(('PySide6', 'song_sorter.q'))]))\n"
        )
        self.assertEqual(self._run(script), "[]")

    def test_gui_entry_loads_no_cli_parser(self):
        script = (
            "import json, sys\n"
            "import gui_entry\n"
            "print(json.dumps([m for m in sys.modules if m in ('song_sorter.cli', 'argparse')]))\n"
        )
        self.assertEqual(self._run(script), "[]")

    def test_old_single_entry_is_gone(self):
        self.assertFalse((ROOT / "main.py").exists(), "main.py 已拆成 gui_entry.py / cli_entry.py")


if __name__ == "__main__":
    unittest.main()
