# Proposal

## Why

项目已有 270 个 `unittest` 用例、一个会真的移动再撤销的界面自检 `tests/gui_check.py`、一个 1000 行性能基准和一次打包流程，但它们各自为战：没有单一入口，命令和期望散在 README 里（还写着过期的 162 个用例），全靠提交者自觉按顺序跑。更严重的是 `gui_check.py` 会直接删掉 `%APPDATA%\SongAlbumSorter\config.json` 再断言外部真实曲库，跑一次自检就把用户的主题、路径、批次设置清零；它也无法在另一台机器上原样复现，因为断言写死了"5 首、3 批"。

结果是测试只在开发机上成立：这次对话框不可见的问题能存在两个版本，正是因为测试对隐藏控件调用 `click()`，而没有人把"打开对话框、看卡片是否真的出现"变成一条可重复执行的检查。打包产物更是完全靠人眼。

## What Changes

- **单一校验入口**：新增 `tools/verify.py`，提供 `--fast` / `--full` / `--release` 三档，统一设置离屏平台、隔离配置目录、生成临时曲库，按层执行并在结尾打印用例数与各档耗时，失败以非零退出。
- **测试与用户数据彻底隔离**：runner 为每次运行创建临时 `APPDATA` 与合成曲库；`gui_check.py` 不再删除真实配置，也不再要求外部曲库路径；跑完自动清理。
- **共享测试素材**：把两份重复的迷你 FLAC 构造函数收敛到 `tests/fixtures.py`，供自检、性能基准与新加的打包冒烟复用。
- **打包冒烟进流程**：新增 `tools/exe_smoke.py`，用 Windows UI Automation 在真实 exe 上触发「执行移动」，断言对话框标题与「取消」按钮出现，取消后文件数不变，再关闭窗口。
- **CI 门禁**：GitHub Actions 在 `windows-latest` 上跑 `--fast`（push）与 `--full`（PR），发布标签或手动触发时跑 `--release`。
- **文档说真话**：README 的开发与发版步骤只引用命令，不再写死用例数；修 bug 必须带"先红后绿"用例的约定写进开发说明。

不改变整理行为、CLI 参数、配置格式、界面与打包产物本身。

## Capabilities

### New Capabilities

- `quality-gate`: 项目的测试与打包校验流程——三档命令、数据隔离、分层预算、打包冒烟与 CI 触发条件。

### Modified Capabilities

（无）

## Impact

- 新增：`tools/verify.py`、`tools/exe_smoke.py`、`tests/fixtures.py`、`.github/workflows/test.yml`。
- 修改：`tests/gui_check.py`（配置隔离、曲库由 runner 生成）、`tests/bench_render.py`（复用 fixtures）、`README.md`（开发与发版命令、约定）、`CHANGELOG.md`（一条流程说明）。
- 不改：`song_sorter/` 任何运行时模块、CLI、配置读写、产物命名。
- 依赖：不新增 Python 依赖；打包冒烟复用 PowerShell 自带 UI Automation，截图用现有 ctypes + PrintWindow 方式。
- 假定：CI 平台为 GitHub Actions（公开仓库）；若实际托管在 Gitee，workflow 需另写一份，但 `verify.py` 的本地契约与分层不变。
- 风险：UI Automation 在无交互桌面的 runner 上可能不可用，因此打包冒烟只在发布标签/手动触发执行，不进每 PR 门禁。
