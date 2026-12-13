# Tasks

## 1. 让对话框卡片真正显示

- [x] 1.1 `song_sorter/m3widgets.py` 的 `M3DialogHost._run()`：在 `self.show()` 之后显示卡片，`finally` 里收起卡片；键盘抓取、焦点顺序、`_finish()` 逻辑保持不变。验证：运行 `python gui_entry.py`，选好音乐夹点「执行移动」，能看到带标题、影响摘要与「执行移动 / 取消」的卡片浮在变暗的背景上。
- [x] 1.2 用鼠标点击对话框里的「取消」，确认对话框关闭、结果表保持原样、磁盘文件未移动；再点开一次并按 Esc，行为一致。验证：点击取消后窗口恢复正常、底栏提示未出现"已移动"，音乐夹根目录文件数不变。

## 2. 补上回归防线

- [x] 2.1 `tests/test_widgets.py` 的 `DialogHostTest` 新增用例：对话框打开时断言 `card`、`confirm_button()`、`cancel_button()` 三者的 `isVisible()` 为真，`ask()` 返回后 `card` 重新不可见。验证：`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_widgets -v` 新用例通过；临时注释掉 1.1 的改动后该用例必须失败，确认它能抓住这个问题。
- [x] 2.2 `tests/gui_check.py` 在点开执行确认后断言卡片与两个按钮可见，再取消并继续原有检查。验证：`python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"` 输出「图形界面自检通过 ✔」。

## 3. 覆盖四类对话框并全量验证

- [x] 3.1 逐一手工确认四类对话框都可见可点：执行移动确认、记录里某一批的撤销确认、出错提示（例如把文件夹填成不存在的路径后扫描）、记录对话框里的撤销确认。验证：四个对话框都能看到卡片与按钮，鼠标点击生效。
- [x] 3.2 全量测试：`QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests`。验证：全部通过，且用例数不少于本次改动前的 269 个。
- [x] 3.3 重新打包：`python build.py`。验证：`dist/SongAlbumSorter-2.3.0.exe` 生成成功，在该 exe 上点「执行移动」能看到对话框，点「取消」后磁盘无改动。

## Workflow follow-up

- 归档变更前确认 `CHANGELOG.md` 是否需要一条修复条目（对话框不可见属于用户可感知的修复），并决定是否随版本号调整一起发布。
- 归档 `dialog-card-visible`，把 delta 合并进 `openspec/specs/desktop-ui/spec.md`。
- 与 `app-icon-v2` 的未提交改动一起整理提交。
