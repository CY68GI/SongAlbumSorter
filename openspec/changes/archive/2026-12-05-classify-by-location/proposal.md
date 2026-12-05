# Proposal

## Why

现在的模型把"子文件夹"当成还需要处理的东西：勾上「含子文件夹」会把已经归档好的专辑再扫一遍，刷出一堆"已就位"的行，这些行不能勾选、不能移动，只是让表格变长。库里越整理、表格越脏。

而实际用法相反 —— 文件一旦进了子文件夹，分类这件事就已经完成了。需要处理的永远只有根层那一层散落的文件。把这个事实写进扫描范围，表格就只剩下待办事项。

## What Changes

- **BREAKING** 扫描只看根层：`scan_folder` 不再接受 `recursive`；CLI 的 `--recursive` 移除；界面的「含子文件夹」复选框移除。
- **BREAKING** 位置即状态：位于根层的音频文件 = 未分类（生成计划项）；位于任意子文件夹内的文件 = 已分类（不扫描、不展示、不计入统计）。
- 删除 `STATUS_SAME`（已就位）。非递归下它不可达，不是"用得少"而是"不可能出现"：源文件恒在根层，目标恒在 `根层/专辑名/`，二者路径永不相等。
- 状态集合从五个减到四个：`move` / `skip` / `conflict` / `error`；`summarize()` 不再返回 `same` 计数。
- 删除"递归时用父文件夹名当专辑名"的分支。根层文件没有父文件夹名可用，缺标签一律按现有规则处理（进「未知专辑」或按设置保持原地）。
- 界面与 CLI 的空结果提示改为能解释新语义：不是"没有找到音频文件"，而是"本层没有未分类的音乐"，并说明子文件夹被当作已分类跳过、其中有多少个文件夹。

## Capabilities

### New Capabilities

- `library-scope`: 一次整理处理哪些文件、什么算已分类、单个文件有哪几种状态，以及统计口径。这是后续所有界面与流程设计的语义地基。

### Modified Capabilities

无。本 change 建立第一个能力 spec，此前项目没有 `openspec/specs/` 内容。

## Impact

受影响的代码：

- `song_sorter/scanner.py` —— `scan_folder` 签名与实现、`_iter_files`、`_index_lyrics`、`STATUS_SAME` 常量、`refresh_plan` 的 same 分支、`summarize` 的计数键。
- `song_sorter/cli.py` —— `--recursive` 参数、`STATUS_MARK` 的 same 项、摘要文案里的"已就位"。
- `song_sorter/gui.py` —— 只做最小的配套改动（去掉 import 与复选框、摘要文案去掉"已就位"）；界面重构另见 `modernize-ui`。
- `tests/test_core.py` —— `test_scan_recursive_uses_folder_name_as_album` 删除，`test_second_run_is_noop` 改写。

受影响的既有数据与文档：

- `%APPDATA%\SongAlbumSorter\config.json` 里的 `recursive` 字段变成孤儿键。读取时忽略即可，不做迁移、不主动删除（旧版本回退时还能用）。
- `README.md` 有四处会变成错话：安全设计表里的"已就位"、整理规则里的"已就位"条目、直接使用里的"勾上含子文件夹"、CLI 示例里的 `--recursive`。

不受影响：`naming.py`、`metadata.py`、`executor.py`（移动与撤销逻辑）、`.song_sorter/undo-*.json` 的格式。
