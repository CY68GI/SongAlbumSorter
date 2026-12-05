# Tasks

## 1. 构建脚本

- [x] 1.1 新增 `build.py`：`from song_sorter import __version__` 拼出 `SongAlbumSorter-<版本>` 与 `SongAlbumSorter-<版本>-cli` 两个 name，再以 `--onefile` 调 PyInstaller（GUI 加 `--windowed`，CLI 加 `--console`）。验证：`python build.py` 在 `dist/` 产出 `SongAlbumSorter-1.2.0.exe` 与 `SongAlbumSorter-1.2.0-cli.exe`
- [x] 1.2 `build.py` 开头把项目根加入 `sys.path`，保证在任意目录调用都能导入 `song_sorter`。验证：从项目根以外的目录运行 `python <项目根>/build.py`，仍能正确读出 `__version__` 并产出带版本号的文件

## 2. 产物重命名

- [x] 2.1 把 `dist/` 现有 4 个文件重命名为新规则名：`SongAlbumSorter.exe`→`SongAlbumSorter-1.2.0.exe`、`SongAlbumSorter-cli.exe`→`SongAlbumSorter-1.2.0-cli.exe`、`SongAlbumSorter-old-1.1.0.exe`→`SongAlbumSorter-1.1.0.exe`、`SongAlbumSorter-old-1.1.0-cli.exe`→`SongAlbumSorter-1.1.0-cli.exe`。验证：`dist/` 下 4 个文件名均为 `SongAlbumSorter-<版本>[-cli].exe`，无裸名、无 `-old` 前缀

## 3. 文档

- [x] 3.1 更新 `README.md`「直接使用」「开发」两节：`dist/` 文件名改为带版本号，构建命令改为 `python build.py`。验证：`grep -n "SongAlbumSorter.exe" README.md` 无裸名残留（带版本号的 `SongAlbumSorter-*.exe` 除外）

## 4. 发布

- [x] 4.1 用 `gh` 重传 v1.2.0 release 附件为 `SongAlbumSorter-1.2.0.exe` 与 `SongAlbumSorter-1.2.0-cli.exe`，删除旧裸名附件。验证：`gh release view v1.2.0` 列出附件名为带版本号的文件名

## Workflow follow-up

- 归档本 change 后，主规格 `build-naming` 落地，构建命名规则长期生效。
