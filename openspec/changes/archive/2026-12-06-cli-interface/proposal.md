# Proposal

## Why

现在图形界面和命令行共用一个入口：`main.py` 只有 9 行，全部转给 `cli.main()`，于是图形界面启动也要先跑一遍 `argparse`。命令行版则是同一个 `main.py` 加 `--console` 打包，两边能力还不一致：图形界面能做到按批次撤销、限制每批数量、翻看历史，命令行只能"撤销最近一次"，也没有每批上限和历史清单。命令行自己也没法独立说明"我能干什么"。

## What Changes

- 拆成两条互不依赖的入口：图形版不加载命令行解析器，命令行版不加载任何图形库。
- 命令行改成子命令结构：`scan`（预演）、`apply`（执行）、`undo`（按批次撤销）、`history`（历史清单）、`version`。
- 帮助统一为 `-h`、`--help`、`-help` 三种写法，每条子命令都有自己的帮助。
- 命令行补齐图形界面已有的能力：每批数量上限、按批次撤销、历史清单。
- 所有列表类命令支持 `--json`；退出码统一为 0 成功、1 部分失败、2 参数或路径错误。
- **BREAKING**：旧的扁平参数（`--apply`、`--undo`、`--json` 直接跟在文件夹后）不再接受，改为子命令；图形版可执行文件不再兼作命令行工具。

## Capabilities

### New Capabilities

- `cli-interface`: 规定命令行的入口独立性、子命令与选项、帮助、确认流程、输出格式与退出码，以及与图形界面的能力对齐。

### Modified Capabilities

无。构建产物的命名规则不变（仍是 `SongAlbumSorter-<版本>` 与 `-cli` 后缀），变的是入口脚本与命令结构。

## Impact

- 改写 `song_sorter/cli.py`（子命令实现），新增根部 `gui_entry.py` 与 `cli_entry.py`，删除 `main.py`。
- `build.py` 改为分别以两个入口打包，图形版保持 `--windowed`，命令行版保持 `--console`。
- `tests/test_core.py` 里现有的命令行断言（`main([root, "--apply"])` 等）按新命令重写；新增 `tests/test_cli.py` 覆盖帮助、退出码、JSON 与入口隔离。
- `README.md` 的命令行章节重写；`CHANGELOG.md` 记 BREAKING。
