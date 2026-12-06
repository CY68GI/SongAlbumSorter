import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from song_sorter.executor import (
    execute_plan,
    latest_journal,
    list_summaries,
    read_journal,
    undo_journal,
)
from song_sorter.scanner import parse_batch_limit
from song_sorter.metadata import parse_filename
from song_sorter.naming import (
    UNKNOWN_ALBUM,
    album_folder_name,
    sanitize_component,
    unique_path,
)
from song_sorter.scanner import (
    CONFLICT_RENAME,
    CONFLICT_SKIP,
    STATUS_MOVE,
    STATUS_SKIP,
    STRUCTURE_ALBUM,
    STRUCTURE_ARTIST_ALBUM,
    Track,
    UNKNOWN_SKIP,
    count_audio,
    count_subfolders,
    make_items,
    refresh_plan,
    scan_folder,
    summarize,
)


class NamingTest(unittest.TestCase):
    def test_replaces_windows_illegal_chars(self):
        self.assertEqual(sanitize_component("PUZZLE/Revive"), "PUZZLE／Revive")
        self.assertEqual(sanitize_component('a:b*c?d"e<f>g|h\\i'), "a：b＊c？d＂e＜f＞g｜h＼i")

    def test_strips_trailing_dots_and_spaces(self):
        self.assertEqual(sanitize_component("专辑名... "), "专辑名")

    def test_control_chars_removed(self):
        self.assertEqual(sanitize_component("专\x00辑\x1f名"), "专辑名")

    def test_reserved_names_escaped(self):
        self.assertEqual(sanitize_component("CON"), "_CON")

    def test_empty_gets_fallback(self):
        self.assertEqual(sanitize_component("   "), "未命名")
        self.assertEqual(sanitize_component("", fallback="未知专辑"), "未知专辑")

    def test_truncates_long_names(self):
        name = "长" * 200
        self.assertEqual(len(sanitize_component(name, max_len=90)), 90)

    def test_structure_paths(self):
        self.assertEqual(
            album_folder_name("君の名は。", "RADWIMPS", STRUCTURE_ALBUM), Path("君の名は。")
        )
        self.assertEqual(
            album_folder_name("君の名は。", "RADWIMPS", STRUCTURE_ARTIST_ALBUM),
            Path("RADWIMPS") / "君の名は。",
        )

    def test_unique_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "歌.flac"
            target.write_bytes(b"x")
            self.assertEqual(unique_path(target).name, "歌 (2).flac")


class MetadataTest(unittest.TestCase):
    def test_parse_filename(self):
        self.assertEqual(parse_filename("My Soul - July"), ("My Soul", "July"))
        self.assertEqual(
            parse_filename("Time after time ~花舞う街で~ (Remix) - 倉木麻衣"),
            ("Time after time ~花舞う街で~ (Remix)", "倉木麻衣"),
        )
        self.assertEqual(parse_filename("纯音乐"), ("纯音乐", ""))


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _touch(self, name: str, content: bytes = b"fake-audio") -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_scan_pairs_lyrics_and_warns(self):
        self._touch("歌A.flac")
        self._touch("歌A.lrc")
        self._touch("歌B.flac")
        self._touch("歌B.txt")
        self._touch("说明.txt")

        tracks = scan_folder(self.root)
        self.assertEqual(len(tracks), 2)
        by_name = {t.path.name: t for t in tracks}
        self.assertEqual([c.name for c in by_name["歌A.flac"].companions], ["歌A.lrc"])
        # .txt 只有完全同名才带走
        self.assertEqual([c.name for c in by_name["歌B.flac"].companions], ["歌B.txt"])
        self.assertEqual(by_name["歌A.flac"].album, UNKNOWN_ALBUM)

    def test_scan_ignores_subfolders(self):
        self._touch("A/B/C/歌.flac")
        self.assertEqual(scan_folder(self.root), [])

    def test_scan_does_not_borrow_folder_name(self):
        self._touch("专辑X/深层.flac")
        self._touch("散歌.flac")
        tracks = scan_folder(self.root)
        self.assertEqual([t.path.name for t in tracks], ["散歌.flac"])
        self.assertEqual(tracks[0].album, UNKNOWN_ALBUM)
        self.assertEqual(tracks[0].source, "none")

    def test_count_subfolders_ignores_hidden_and_files(self):
        self._touch("歌.flac")
        for name in ("专辑A", "专辑B", "专辑C", ".git"):
            (self.root / name).mkdir()
        self.assertEqual(count_subfolders(self.root), 3)
        self.assertEqual(count_subfolders(self.root / "不存在"), 0)

    def test_scan_rejects_missing_folder(self):
        with self.assertRaises(NotADirectoryError):
            scan_folder(self.root / "不存在")

    def test_limit_truncates_by_filename_order(self):
        for name in ("c.flac", "a.flac", "b.flac"):
            self._touch(name)
        self.assertEqual([t.path.name for t in scan_folder(self.root, limit=2)], ["a.flac", "b.flac"])
        # 同一批重复扫描拿到同一集合，不会每次换一批
        self.assertEqual(
            [t.path.name for t in scan_folder(self.root, limit=2)],
            [t.path.name for t in scan_folder(self.root, limit=2)],
        )
        self.assertEqual(len(scan_folder(self.root, limit=1000)), 3)
        self.assertEqual(scan_folder(self.root, limit=0), [])
        self.assertEqual(len(scan_folder(self.root)), 3)

    def test_count_audio_counts_root_files_only(self):
        self._touch("a.flac")
        self._touch("b.mp3")
        self._touch("c.lrc")
        self._touch("专辑/d.flac")
        self.assertEqual(count_audio(self.root), 2)
        self.assertEqual(count_audio(self.root / "不存在"), 0)


class BatchLimitTest(unittest.TestCase):
    def test_accepts_one_to_thousand(self):
        self.assertEqual(parse_batch_limit("1"), (1, False))
        self.assertEqual(parse_batch_limit(" 50 "), (50, False))
        self.assertEqual(parse_batch_limit("1000"), (1000, False))

    def test_falls_back_to_default(self):
        for raw in ("0", "-5", "5000", "abc", "", "  ", "2.5", "200首", "２００"):
            with self.subTest(raw=raw):
                self.assertEqual(parse_batch_limit(raw), (200, True))


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _track(self, name: str, album: str = "专辑A", artist: str = "歌手") -> Track:
        path = self.root / name
        path.write_bytes(b"audio")
        return Track(path=path, title=name, artist=artist, album=album)

    def test_plan_targets_and_summary(self):
        items = make_items([self._track("a.flac"), self._track("b.flac")])
        refresh_plan(items, self.root, structure=STRUCTURE_ALBUM)
        self.assertEqual(items[0].target_dir, self.root / "专辑A")
        self.assertEqual(items[0].status, STATUS_MOVE)
        self.assertEqual(summarize(items)["selected"], 2)

    def test_illegal_album_name_is_sanitized(self):
        items = make_items([self._track("a.flac", album="PUZZLE/Revive")])
        refresh_plan(items, self.root)
        self.assertEqual(items[0].target_dir, self.root / "PUZZLE／Revive")

    def test_conflict_skip_and_rename(self):
        album_dir = self.root / "专辑A"
        album_dir.mkdir()
        (album_dir / "a.flac").write_bytes(b"old")
        items = make_items([self._track("a.flac")])

        refresh_plan(items, self.root, conflict=CONFLICT_SKIP)
        self.assertEqual(items[0].status, STATUS_SKIP)

        refresh_plan(items, self.root, conflict=CONFLICT_RENAME)
        self.assertEqual(items[0].status, STATUS_MOVE)
        self.assertEqual(items[0].target_file.name, "a (2).flac")

    def test_unknown_album_can_stay_put(self):
        items = make_items([self._track("a.flac", album=UNKNOWN_ALBUM)])
        refresh_plan(items, self.root, unknown=UNKNOWN_SKIP)
        self.assertEqual(items[0].status, STATUS_SKIP)
        refresh_plan(items, self.root)
        self.assertEqual(items[0].status, STATUS_MOVE)

    def test_duplicate_target_detected(self):
        items = make_items([self._track("同名.flac"), self._track("同名.flac")])
        refresh_plan(items, self.root)
        self.assertEqual(items[0].status, STATUS_MOVE)
        self.assertEqual(items[1].status, "conflict")

    def test_summary_has_no_same_key(self):
        items = make_items([self._track("a.flac")])
        refresh_plan(items, self.root)
        self.assertEqual(
            set(summarize(items)),
            {"total", "move", "skip", "conflict", "error", "selected", "albums", "lyrics"},
        )


class ExecuteUndoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "歌A.flac").write_bytes(b"audio-a")
        (self.root / "歌A.lrc").write_text("[00:00.00]歌词", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _touch(self, name: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"audio-b")
        return path

    def _items(self):
        track = Track(
            path=self.root / "歌A.flac",
            title="歌A",
            artist="歌手",
            album="专辑A",
            companions=[self.root / "歌A.lrc"],
        )
        items = make_items([track])
        refresh_plan(items, self.root)
        return items

    def test_execute_moves_audio_and_lyrics(self):
        items = self._items()
        result = execute_plan(items, self.root)
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(result.moved_tracks, 1)
        self.assertEqual(result.moved_files, 2)
        self.assertTrue((self.root / "专辑A" / "歌A.flac").is_file())
        self.assertTrue((self.root / "专辑A" / "歌A.lrc").is_file())
        self.assertFalse((self.root / "歌A.flac").exists())
        self.assertTrue(result.journal and result.journal.is_file())

    def test_second_run_is_noop(self):
        execute_plan(self._items(), self.root)
        # 已经搬进专辑文件夹的文件在子文件夹里，再次扫描看不到它们
        tracks = scan_folder(self.root)
        self.assertEqual(tracks, [])
        items = make_items(tracks)
        refresh_plan(items, self.root)
        self.assertEqual(summarize(items)["selected"], 0)
        result = execute_plan(items, self.root)
        self.assertEqual(result.moved_files, 0)
        self.assertIsNone(result.journal)

    def test_undo_restores_everything(self):
        items = self._items()
        result = execute_plan(items, self.root)
        undo = undo_journal(result.journal)
        self.assertTrue(undo.errors == [], undo.errors)
        self.assertEqual(undo.restored, 2)
        self.assertTrue((self.root / "歌A.flac").is_file())
        self.assertTrue((self.root / "歌A.lrc").is_file())
        self.assertFalse((self.root / "专辑A").exists())
        # 记录不再删除：留下撤销时间，可查看但不可重复撤销
        self.assertTrue(result.journal.is_file())
        self.assertTrue(read_journal(result.journal).get("undone_at"))

    def test_latest_journal(self):
        self.assertIsNone(latest_journal(self.root))

        first = execute_plan(self._items(), self.root).journal
        self.assertEqual(latest_journal(self.root), first)

        # 再搬一首（另一支曲子，两批记录都保持未撤销）
        self._touch("歌B.flac")
        items = make_items(scan_folder(self.root))
        refresh_plan(items, self.root)
        second = execute_plan(items, self.root).journal
        self.assertNotEqual(first, second)
        self.assertEqual(latest_journal(self.root), second)

        # 撤销最新那批后，latest 回退到较旧的那条（即使它已被撤销也一样）
        undo_journal(second)
        self.assertEqual(latest_journal(self.root), first)

    def test_summaries_and_undone_flag(self):
        result = execute_plan(self._items(), self.root)
        summaries = list_summaries(self.root)
        self.assertEqual(len(summaries), 1)
        self.assertEqual(summaries[0].files, 2)
        self.assertGreater(summaries[0].size, 0)
        self.assertFalse(summaries[0].undone)

        undo_journal(result.journal)
        summaries = list_summaries(self.root)
        self.assertEqual(len(summaries), 1)
        self.assertTrue(summaries[0].undone)
        self.assertTrue(summaries[0].undone_at)
        self.assertIsNone(latest_journal(self.root))

    def test_disabled_items_are_skipped(self):
        items = self._items()
        items[0].enabled = False
        result = execute_plan(items, self.root)
        self.assertEqual(result.moved_files, 0)
        self.assertTrue((self.root / "歌A.flac").exists())


class CliTest(unittest.TestCase):
    """命令行只剩子命令；这里只验“能不能把活干完”，细节在 test_cli.py。"""

    def test_flat_args_are_gone(self):
        from song_sorter.cli import main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "歌 - 歌手.flac").write_bytes(b"audio")
            before = sorted(p.name for p in root.iterdir())
            for argv in ([str(root)], [str(root), "--apply"], [str(root), "--recursive"]):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(main(argv), 2, argv)
            self.assertEqual(sorted(p.name for p in root.iterdir()), before)

    def test_scan_changes_nothing(self):
        from song_sorter.cli import main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "歌 - 歌手.flac").write_bytes(b"audio")
            (root / "歌 - 歌手.lrc").write_text("词", encoding="utf-8")
            before = sorted(p.name for p in root.iterdir())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["scan", str(root)]), 0)
            self.assertEqual(sorted(p.name for p in root.iterdir()), before)

    def test_apply_then_undo(self):
        from song_sorter.cli import main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "歌 - 歌手.flac").write_bytes(b"audio")
            quiet = (contextlib.redirect_stdout(io.StringIO()),
                     contextlib.redirect_stderr(io.StringIO()))
            with quiet[0], quiet[1]:
                self.assertEqual(main(["apply", str(root), "--yes"]), 0)
            self.assertTrue((root / UNKNOWN_ALBUM / "歌 - 歌手.flac").is_file())
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["undo", str(root), "--last", "--yes"]), 0)
            self.assertTrue((root / "歌 - 歌手.flac").is_file())


if __name__ == "__main__":
    unittest.main()
