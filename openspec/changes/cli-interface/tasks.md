# Tasks

## 1. 入口拆分

- [x] 1.1 新增根目录 `gui_entry.py`：手写处理一个可选文件夹参数与 `--version`，创建 `QApplication` 并调用 `run_gui(folder)`，不 import `argparse` 与 `song_sorter.cli`
- [x] 1.2 新增根目录 `cli_entry.py`：把 `sys.stdout/stderr` 配成 UTF-8（`errors="replace"`），调用命令行主函数并 `raise SystemExit(code)`
- [x] 1.3 `build.py` 改为分别以 `gui_entry.py`（`--windowed`）和 `cli_entry.py`（`--console`）打包，产物名规则不变
- [x] 1.4 删除 `main.py`，同步改掉 README、`tests/`、`build.py` 里所有对它的引用；在 README 给新旧命令对照表

## 2. 子命令实现

- [x] 2.1 顶层解析器：`add_help=False` + 显式注册 `-h` / `--help` / `-help`，列出 `scan`、`apply`、`undo`、`history`、`version`
- [x] 2.2 公共选项组（目录结构、同名冲突、无专辑标签、是否移动歌词、`--limit`），供 `scan` 与 `apply` 共用
- [x] 2.3 `scan`：只读预演，打印分组计划与汇总，支持 `--json`
- [x] 2.4 `apply`：先打印计划与影响摘要，再按 `isatty`/`--yes` 决定是否执行；执行后打印移动数量与批次路径
- [x] 2.5 `undo`：`--list` 打印批次清单（最新在前，1 开始编号）、`--batch N` 撤销指定批次、`--last` 撤销最近一个未撤销批次、`--yes` 跳过询问
- [x] 2.6 `history`：打印批次清单（时间、文件数、体积、状态），支持 `--json`

## 3. 输出与退出码

- [x] 3.1 统一结果对象 → 文本与 JSON 两套渲染，字段一一对应（`scan` 含 items/summary，`history` 含 batches，`undo` 含 restored/errors）
- [x] 3.2 诊断写 stderr、结果写 stdout；退出码集中映射：0 成功、1 部分失败或无可撤销、2 参数/路径错误；旧扁平参数命中时提示对应新命令

## 4. 测试

- [x] 4.1 新增 `tests/test_cli.py`：三种帮助写法输出一致、`apply -h` 有示例、未知子命令退出 2、`--json` 可解析、非交互缺 `--yes` 被拒绝
- [x] 4.2 入口隔离断言：子进程跑 `cli_entry.py --help` 后进程内无 `PySide6`；`gui_entry.py` 导入链上无 `song_sorter.cli`
- [x] 4.3 重写 `tests/test_core.py` 里的命令行用例为子命令写法，并补一条"命令行移动 → `undo --batch` 还原"的端到端用例（在临时副本上）

## 5. 文档

- [x] 5.1 `README.md` 命令行章节按子命令重写，补新旧命令对照与 `--yes` 说明
- [x] 5.2 `CHANGELOG.md` 在 2.0.0 段标 **BREAKING**：扁平参数改为子命令，图形版不再兼作命令行工具

## 6. 打包冒烟

- [x] 6.1 构建后分别运行 `SongAlbumSorter-<版本>.exe`（双击、拖文件夹）与 `-cli.exe -h`、`-cli.exe scan <测试文件夹>`，确认两条入口行为正确
