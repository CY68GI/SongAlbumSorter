# Tasks

## 1. 扫描范围收敛到根层

- [x] 1.1 移除 `recursive` 参数：改 `scan_folder`、`_iter_files`、`_index_lyrics` 三者签名与实现，候选一律用 `folder.glob("*")`。验证：`grep -n "rglob" song_sorter/` 无输出，且 `python -m unittest discover -s tests` 中三个 `ScanTest` 用例通过
- [x] 1.2 删除 `Track.source == "folder"` 分支（借用父文件夹名当专辑名）。验证：新建根层无标签文件，`scan_folder` 后其 `album == UNKNOWN_ALBUM` 且 `source == "none"`
- [x] 1.3 新增 `count_subfolders(folder) -> int`，统计根层下非隐藏目录数。验证：临时目录放 3 个子目录 + 1 个 `.git` 式隐藏目录 + 2 个文件，返回 3
- [x] 1.4 改写扫描测试：删除 `test_scan_recursive_uses_folder_name_as_album`；新增"根层为空但存在 `A/B/C/歌.flac` 时候选为 0"与"根层缺标签文件不借用任何文件夹名"两个用例。验证：`python -m unittest discover -s tests` 全绿

## 2. 状态集合从五个收敛到四个

- [x] 2.1 删除 `STATUS_SAME` 常量与 `refresh_plan` 里的 same 判定分支，其余四项判定顺序保持不变。验证：`grep -rn "STATUS_SAME" song_sorter/` 无输出；`test_plan_targets_and_summary`、`test_conflict_skip_and_rename`、`test_unknown_album_can_stay_put`、`test_duplicate_target_detected` 全部通过
- [x] 2.2 `summarize()` 去掉 `same` 计数键。验证：新增断言 `set(summarize(items)) == {"total","move","skip","conflict","error","selected","albums","lyrics"}`
- [x] 2.3 保留 `theme.tree_tags` 里的 `"same"` 项与 `same_fg` 键不动（界面重构时再处理）。验证：`python -m unittest tests.test_theme` 仍全绿

## 3. 界面最小配合改动

- [x] 3.1 删除 `recursive_var`、「含子文件夹」复选框、`_apply_config`/`_save_config` 里的 `recursive`、`scan()` 传参。验证：`grep -rn "recursive" song_sorter/gui.py` 无输出，`python main.py` 能打开窗口并扫描
- [x] 3.2 删除 `STATUS_TEXT` 与 `_row_tags` 中的 `STATUS_SAME` 分支。验证：对一个只有根层文件的目录扫描后，`set(app.tree.item(iid,"tags")[0] for iid in app.tree.get_children()) ⊆ {"move","skip","conflict","warn"}`
- [x] 3.3 空结果提示改造：根层无候选时调用 `count_subfolders`，说明"子文件夹被当作已分类跳过"并给出数量；完全空目录显示另一种文案。验证：对只含子目录的目录扫描，摘要含子目录数量；对空目录扫描，摘要不含该说明
- [x] 3.4 摘要文案去掉"已就位"。验证：`python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"` 走完 [1]–[7] 全部断言

## 4. 命令行随之收敛

- [x] 4.1 删除 `--recursive` 参数、`STATUS_MARK["same"]`、摘要里的"已就位"。验证：新增用例断言 `main([dir, "--recursive"])` 抛 `SystemExit` 且退出码为 2，目录内容不变
- [x] 4.2 改写 `test_second_run_is_noop`：改为"执行一次移动后再次扫描，候选为 0、`selected` 为 0"。验证：`python -m unittest discover -s tests` 全绿
- [x] 4.3 现有 `test_apply_then_undo` 与 `test_dry_run_changes_nothing` 必须仍然通过（`--undo` 撤销最近一次的行为不变）。验证：两个用例单独运行通过

## 5. 文档与变更记录

- [x] 5.1 改写 `README.md` 四处过期内容：安全设计表的"已就位"行、整理规则里的"已就位"条目、"直接使用"第 1 步的"勾上含子文件夹"、CLI 示例里的 `--recursive`。验证：`grep -n "递归\|含子文件夹\|已就位" README.md` 只剩解释"为什么不递归"的内容
- [x] 5.2 README 增加一段升级说明：旧版本用 `--recursive` 整理深层文件的人，需要先把待整理的歌移到根层。验证：该段能从 README 目录跳到并从"升级"关键词搜到
- [x] 5.3 在 `CHANGELOG.md` 顶部新增 `1.2.0 (未发布)` 段落并单列 **BREAKING** 小节说明扫描范围变化（实际版本号提升由 `modernize-ui` 完成）。验证：`CHANGELOG.md` 首段标题为 1.2.0 且含 BREAKING 小节

## 6. 集成验证

- [x] 6.1 用 `C:\Data\Cindy_Projects\Lx_Songs` 实测：5 首根层 flac + 5 个 lrc，扫描后候选 5 首、随行歌词 5 个；执行移动后根层无 flac；再次扫描候选为 0 且提示子文件夹数量正确。验证：手工走一遍，记录实际摘要文本
- [x] 6.2 全量回归：`python -m unittest discover -s tests`、`python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"`、`openspec validate classify-by-location` 三者全过。验证：三条命令的退出码均为 0

## Workflow follow-up

- 本 change 完成后先不归档：`modernize-ui` 会在同一版本里继续改 `gui.py` 与 `theme.py`，两者一并评审后再归档。
- 归档前确认 `theme.py` 的 `"same"` tag 已由 `modernize-ui` 删除，否则会留下一个永不使用的 tag。
