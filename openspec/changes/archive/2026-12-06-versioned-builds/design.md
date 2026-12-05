# Design

## Context

现在构建靠 `README.md`「开发」一节里的两条手写 PyInstaller 命令，`--name` 固定为 `SongAlbumSorter` 与 `SongAlbumSorter-cli`，版本号只写在 `song_sorter/__init__.py` 的 `__version__`。`dist/` 现有 4 个 exe：两个裸名（1.2.0）、两个 `-old-1.1.0` 前缀。约束：PyInstaller 是构建期工具，不进 `requirements.txt`；产物是 onefile 单文件。动机见 proposal.md - Why。

## Goals / Non-Goals

**Goals:**
- 一条命令构建出两个带版本号的文件，版本号唯一来源是 `__version__`。
- `README.md` 的构建说明与产物命名一致，不再出现裸名。

**Non-Goals:**
- 不改任何运行时源码，不新增运行时依赖。
- 不做自动打 tag、自动发 release（仍为手动/独立操作）。

## Decisions

1. **用 `build.py` 脚本替代两条手写命令**
   脚本 `from song_sorter import __version__`，拼出 `SongAlbumSorter-{__version__}` 与 `SongAlbumSorter-{__version__}-cli`，再调 PyInstaller 并显式传 `--name`。
   备选：继续手写命令、把版本号写进命令 —— 否决，手写必漂移；靠 `.spec` 文件写 `name` —— 否决，`.spec` 里的 `name` 同样是手写。

2. **命名格式用连字符，CLI 加 `-cli` 后缀**
   `SongAlbumSorter-1.2.0.exe` 与 `SongAlbumSorter-1.2.0-cli.exe`。
   备选：下划线或无分隔 —— 否决，连字符最清晰，且与 GitHub release 附件惯例一致。

3. **现有 `dist/` 文件重命名而非重建**
   `SongAlbumSorter.exe` → `SongAlbumSorter-1.2.0.exe`、`SongAlbumSorter-cli.exe` → `SongAlbumSorter-1.2.0-cli.exe`、`SongAlbumSorter-old-1.1.0.exe` → `SongAlbumSorter-1.1.0.exe`（cli 同理）。
   备选：重新 checkout 1.1.0 源码重建 —— 否决，重命名等价且省去 checkout 成本。

4. **版本号用 `import song_sorter` 读取**
   备选：正则解析 `__init__.py` 文本 —— 否决，import 更稳且天然指向单一来源。

## Risks / Trade-offs

- [build.py 被当成运行时入口] → 放在项目根、不进 `dist/`，并在 README 说明只用于构建。
- [重命名后 release 附件与本地文件名不一致] → v1.2.0 release 附件按新规则重传，列为显式任务。
- [旧 `.spec` 文件仍用旧 name] → build.py 用命令行 `--name` 显式覆盖；`.spec` 本就被 gitignore，随构建重新生成，无影响。
- [import `song_sorter` 依赖 cwd] → 脚本开头把项目根加入 `sys.path`，保证在任何目录调用都能导入。

## Migration Plan

1. 新增 `build.py`，跑通 `python build.py` 产出两个带版本号的 exe。
2. 重命名 `dist/` 现有 4 个文件为新规则名。
3. 更新 `README.md` 的 `dist/` 引用与构建命令。
4. 用 `gh` 重传 v1.2.0 release 附件为带版本号文件名（删除旧裸名附件）。
5. 回滚：删除 `build.py` 即回到手写命令；`dist/` 文件名可随时改回（不影响程序运行）。
