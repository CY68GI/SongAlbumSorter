# build-naming Specification

## Purpose

规定构建出的可执行文件（图形界面版与命令行版）必须用「软件名 + 版本号」命名，使文件名即版本、且与代码中的版本号保持一致。

## Requirements

### Requirement: 构建产物以「软件名-版本号」命名
系统 SHALL 在每次构建时产出文件名同时包含软件名与版本号的产物：图形界面为 `SongAlbumSorter-<版本>.exe`，命令行版为 `SongAlbumSorter-<版本>-cli.exe`。

#### Scenario: 构建 1.2.0
- **WHEN** 开发者用 `__version__` 为 `1.2.0` 的源码执行构建
- **THEN** 产出 `SongAlbumSorter-1.2.0.exe` 与 `SongAlbumSorter-1.2.0-cli.exe` 两个文件

#### Scenario: 版本号变化
- **WHEN** 开发者把 `__version__` 改为 `1.3.0` 后再次构建
- **THEN** 产出 `SongAlbumSorter-1.3.0.exe` 与 `SongAlbumSorter-1.3.0-cli.exe`，文件名随之变化

### Requirement: 文件名版本号来源唯一
构建产物文件名中的版本号 MUST 取自 `song_sorter/__init__.py` 的 `__version__`，MUST NOT 在构建命令或脚本里再手写第二份版本号。

#### Scenario: 单一来源
- **WHEN** 开发者运行构建脚本
- **THEN** 脚本从 `__version__` 读取版本号拼出文件名，构建命令中不出现硬编码的版本号
