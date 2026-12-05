# Proposal

## Why

构建产物现在用裸名（`SongAlbumSorter.exe` / `SongAlbumSorter-cli.exe`）或临时后缀（`SongAlbumSorter-old-1.1.0.exe`），文件名里没有版本号。版本号只存在于 `song_sorter/__init__.py` 的 `__version__`，导致「手里这个 exe 是哪个版本」无法从文件名判断，发布 release 时也要手动改名、容易出错。需要一个确定的命名规则，让文件名永远和版本号一致。

## What Changes

- 构建产物一律按「软件名 + 连字符 + 版本号」命名：GUI 为 `SongAlbumSorter-<版本>.exe`，CLI 为 `SongAlbumSorter-<版本>-cli.exe`（例如 `SongAlbumSorter-1.2.0.exe`、`SongAlbumSorter-1.2.0-cli.exe`）。
- 新增构建脚本，从 `song_sorter/__init__.py` 的 `__version__` 自动拼出 PyInstaller 的 `--name`，保证文件名与版本号永远一致，不再靠手写。
- 更新 `README.md` 的构建命令与 `dist/` 引用，改为带版本号的文件名。
- 现有 `dist/` 里的裸名 / `-old-` 前缀文件重命名为符合新规则的文件名。
- **BREAKING**（仅对发布流程，不影响程序运行）：已发布的 v1.2.0 release 附件目前是裸名，需按新规则重传为带版本号的文件名，保持所有 release 命名一致。

## Capabilities

### New Capabilities

- `build-naming`: 构建产物（GUI 与 CLI 两个可执行文件）的命名必须同时包含软件名与版本号，且版本号来源唯一（`__version__`），保证文件名与版本号一致。

### Modified Capabilities

<!-- 无：本变更不改变现有能力（扫描范围、桌面 UI、分批处理、移动记录）的对外行为。 -->

## Impact

- 代码：新增构建脚本（`build.py`），不改任何运行时源码。
- 文档：`README.md` 的「直接使用」「开发」两节中的 `dist/` 文件名与 PyInstaller 命令。
- 产物：`dist/` 下 4 个现有 exe 重命名；未来每次构建自动产出带版本号的文件。
- 发布：GitHub Release 附件命名规则随之统一（v1.2.0 附件重传为带版本号的文件名）。
- 依赖：无新增（PyInstaller 仍为构建期工具，不进 `requirements.txt`）。
