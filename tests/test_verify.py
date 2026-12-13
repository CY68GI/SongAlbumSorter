"""tools/verify.py 的自测：环境构造、曲库路径守卫、参数与退出码。"""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import verify  # noqa: E402


class EnvTest(unittest.TestCase):
    def test_offscreen_env_sets_appdata_and_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = verify.build_env(offscreen=True, appdata=Path(tmp))
            self.assertEqual(env["QT_QPA_PLATFORM"], "offscreen")
            self.assertEqual(env["APPDATA"], tmp)
            self.assertIn(str(ROOT), env["PYTHONPATH"].split(os.pathsep))

    def test_smoke_env_removes_offscreen_leak(self):
        with mock.patch.dict(os.environ, {"QT_QPA_PLATFORM": "offscreen"}):
            env = verify.build_env(offscreen=False)
            self.assertNotIn("QT_QPA_PLATFORM", env)


class WorkspaceGuardTest(unittest.TestCase):
    def test_accepts_library_inside_workspace(self):
        with tempfile.TemporaryDirectory(prefix="sas_verify_") as tmp:
            workspace = Path(tmp)
            library = workspace / "library"
            library.mkdir()
            self.assertEqual(verify.ensure_workspace_path(library, workspace), library.resolve())

    def test_rejects_library_outside_workspace(self):
        with tempfile.TemporaryDirectory(prefix="sas_verify_") as tmp:
            workspace = Path(tmp)
            outside = workspace.parent / "somewhere_else"
            with self.assertRaises(verify.GateError):
                verify.ensure_workspace_path(outside, workspace)

    def test_rejects_workspace_without_prefix(self):
        with tempfile.TemporaryDirectory(prefix="other_") as tmp:
            workspace = Path(tmp)
            with self.assertRaises(verify.GateError):
                verify.ensure_workspace_path(workspace / "library", workspace)


class ParseTest(unittest.TestCase):
    def test_parse_ran(self):
        self.assertEqual(verify.parse_ran("Ran 270 tests in 24.3s"), 270)
        self.assertEqual(verify.parse_ran("Ran 1 test in 0.1s"), 1)
        self.assertIsNone(verify.parse_ran("nothing here"))

    def test_default_mode_is_fast(self):
        self.assertEqual(verify.parse_args([]).mode, "fast")
        self.assertEqual(verify.parse_args(["--full"]).mode, "full")
        self.assertEqual(verify.parse_args(["--release"]).mode, "release")

    def test_modes_are_mutually_exclusive(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            verify.parse_args(["--fast", "--full"])
        self.assertEqual(caught.exception.code, 2)

    def test_unknown_argument_exits_2(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            verify.parse_args(["--bogus"])
        self.assertEqual(caught.exception.code, 2)

    def test_app_version_is_semver(self):
        self.assertRegex(verify.app_version(), r"^\d+\.\d+\.\d+$")


class ExitCodeTest(unittest.TestCase):
    def test_success_runs_only_unit_layer(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "layer_unit") as unit, \
                mock.patch.object(verify, "layer_scenario") as scenario, \
                mock.patch.object(verify, "layer_build") as build:
            with contextlib.redirect_stdout(io.StringIO()):
                code = verify.main(["--fast", "--report", str(Path(tmp) / "report.txt")])
            self.assertEqual(code, 0)
            unit.assert_called_once()
            scenario.assert_not_called()
            build.assert_not_called()
            self.assertTrue((Path(tmp) / "report.txt").exists())

    def test_assertion_failure_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(verify, "layer_unit", side_effect=AssertionError("坏断言")):
            with contextlib.redirect_stdout(io.StringIO()):
                code = verify.main(["--fast", "--report", str(Path(tmp) / "r.txt")])
            self.assertEqual(code, 1)
            self.assertIn("FAILED: 坏断言", (Path(tmp) / "r.txt").read_text(encoding="utf-8"))

    def test_environment_error_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(verify, "layer_unit", side_effect=verify.GateError("缺 exe")):
            with contextlib.redirect_stdout(io.StringIO()):
                code = verify.main(["--fast", "--report", str(Path(tmp) / "r.txt")])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
