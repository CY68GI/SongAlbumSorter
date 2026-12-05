# Tasks

## 1. 先把数字量出来

- [ ] 1.1 用脚本生成合成曲库：`200 首`、`1000 首` 两个根层目录（只需空的 `.flac` 占位文件即可被扫描识别）。验证：两个目录能被 `scan_folder` 分别扫出 200 与 1000 条
- [ ] 1.2 量两件事：一次性插入 1000 行到 `ttk.Treeview` 的耗时、`scan_folder` 读取 1000 个文件标签的耗时。把实测值追加到 `design.md` 的 D3（分批渲染）一节。验证：`design.md` 中出现两个具体毫秒数与本机配置
- [ ] 1.3 按实测确认或调整模块级常量 `RENDER_BATCH_THRESHOLD=400`、`RENDER_CHUNK=100`。验证：1000 行场景下窗口在插入期间能响应（拖动窗口不僵硬）；若实测一次性插入超过 1.5 s，把结论写进 `design.md` 并下调 `RENDER_CHUNK`

## 2. 主题层

- [ ] 2.1 `theme.py` 两种调色板各新增 `hairline`、`primary`、`primary_hover`、`primary_fg`、`danger_fg` 五个键，取值与现有 `border`/`accent` 保持同一套明度关系。验证：`data = [set(PALETTES[t]) for t in THEME_CHOICES]; data[0] == data[1]`
- [ ] 2.2 删除 `same_fg` 键与 `tree_tags()` 中的 `"same"` 项。验证：`grep -rn "same_fg\|\"same\"" song_sorter/theme.py` 无输出
- [ ] 2.3 删除 `gui.py` 中 `STATUS_SAME` 的 import 与 `_row_tags` 分支（本 change 用它之后 GUI 不可能再产生 `same` tag）。验证：`grep -rn "STATUS_SAME\|same_fg" song_sorter/` 无输出
- [ ] 2.4 `apply_theme` 新增样式：`Header.TLabel`、`Hairline.TFrame`、`Card.TFrame`、`Ghost.TButton`、`Primary.TButton`、`Banner.TLabel`、`Footer.TLabel`；`Primary.TButton` 显式把 `lightcolor`/`darkcolor` 设为同一个值并按状态 map 出 `disabled` 与 `active`。验证：在两种主题下目视检查主色按钮四周无浅色描边、禁用态可辨
- [ ] 2.5 更新 `tests/test_theme.py`：tag 集合断言从 `{move,same,skip,conflict,warn}` 改为 `{move,skip,conflict,warn}`，新增断言五个新 token 在两个主题都存在。验证：`python -m unittest tests.test_theme` 全绿

## 3. 版面重排

- [ ] 3.1 把 `_build_ui` 重写为六个区域：header（应用名 + 版本 + 主题按钮）、hairline、toolbar（路径 + 选择/扫描）、options、table、footer；用 `design.md` D2 的容器树落地。验证：`python main.py` 打开后六个区域自上而下可见，窗口标题不再需要承担版本信息
- [ ] 3.2 深色切换从复选框改为 header 上的 `Ghost.TButton`：新增 `set_theme(name)`，`toggle_theme()` 变为它的包装且不再读任何 `tk.Variable`；按钮文字随当前主题变化。验证：点击按钮两种主题互切，`CONFIG_FILE` 中 `theme` 随之变化，重启后保持
- [ ] 3.3 options 行重排：三个下拉保持顺序，`移动歌词` 与 `每批 [____] 首` 放在同一行；删除「含子文件夹」复选框（若前置 change 已删则跳过）。验证：选项行在窗口最小尺寸下不换行、不被裁切
- [ ] 3.4 表格列宽按 1000 px 重新分配（`name` 320 / `album` 240 / `target` 220 / `note` 180），删除横向滚动条，`minsize` 改为 `1000x560`，各列 `minwidth` 设为宽度的 60%。验证：最小尺寸下所有列仍可读，无横向滚动条，纵向滚动正常
- [ ] 3.5 引入列标识常量 `COL_SELECT`/`COL_NAME`/`COL_ARTIST`/`COL_ALBUM`/`COL_TARGET`/`COL_NOTE` 与 `_column_of(x)` 反查，替换 `_on_click` 的 `"#1"` 与 `_on_double_click` 的 `"#4"`；新增 `column_value(iid, col)`。验证：`grep -n '"#1"\|"#4"' song_sorter/gui.py` 无输出，点击复选框与双击改专辑名仍然生效
- [ ] 3.6 空状态 Label（`place` 居中、默认 `place_forget`）与提示条 `show_banner(text)`/`clear_banner()`：空状态文案使用前置 change 提供的子文件夹数量，提示条 6 秒后自动 `pack_forget`。验证：扫描只有子目录的文件夹时表格中央出现说明；填错每批数量时提示条出现并自动消失
- [ ] 3.7 修正 `run_gui` 的 DPI 顺序：`tk scaling = winfo_fpixels("1i")/72` 必须在 `_setup_style()` 之前，`Treeview.rowheight` 与各 style 的 `padding` 按相对 100% 的系数缩放。验证：在 100% 缩放下界面尺寸与改动前一致；在 150%（或系统缩放模拟）下文字不被截断、无重叠
- [ ] 3.8 更新 `tests/gui_check.py` 中依赖旧版面的断言：`app.dark_var` → `app.set_theme(...)`，`values[4]` → `app.column_value(iid, gui.COL_TARGET)`，`click_row` 的默认列改为 `COL_SELECT`。验证：`python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"` 的 [1]–[5] 段全部通过

## 4. 表格渲染与刷新成本

- [ ] 4.1 `_render()` 改为分批：超过 `RENDER_BATCH_THRESHOLD` 行时按 `RENDER_CHUNK` 逐帧插入，完成后才 `_update_footer()`；加 `self._rendering` 标记，重入时中断旧链并从新数据重来。验证：1000 行扫描后填充过程中窗口可拖动、可关闭，填完行数与统计一致
- [ ] 4.2 删除 `_update_footer()` 里的 `latest_journal()` 调用（撤销入口搬进记录窗口后不再需要每次刷新读磁盘）。验证：用 `procmon` 或临时打点确认点复选框时不再产生 `.song_sorter/` 的目录读取；`grep -n "latest_journal" song_sorter/gui.py` 无输出
- [ ] 4.3 `gui_check.py` 增加一条重入用例：扫描 1000 行后立刻点击第一行复选框，断言行数不重复、勾选状态正确。验证：该用例在分批填充途中执行也通过

## 5. 每批上限与自动续批

- [ ] 5.1 `scanner.scan_folder` 新增可选参数 `limit: int | None = None`，在 `read_metadata` 之前对排序后的路径列表截断；新增只数目录项不读标签的根层音频计数函数。验证：`scan_folder(dir, limit=200)` 返回 200 条且耗时不随根层文件数线性增长（对比 1.2 的实测）
- [ ] 5.2 `gui.py` 增加 `batch_limit()`：读 entry、校验 1–1000、非法回落 200 并 `show_banner`；`config.json` 新增 `batch_limit`，缺键即 200。验证：填 `0`/`abc`/`5000` 均按 200 处理且出现提示条；填 `50` 重启后仍是 50
- [ ] 5.3 统计区显示"本批 N / 根层共 M"，扫描时把 `batch_limit()` 传给 `scan_folder`。验证：根层 450 首、上限 200 时显示"本批 200 / 根层共 450"
- [ ] 5.4 实现批次泵：`apply` 成功 → `next_batch()` 自动取下一批；无可行动候选时 `self._empty_batches += 1`，连续 3 次后 `show_banner("本层没有未分类的音乐了")` 并停止；取到可用批次归零；手动扫描或换文件夹时归零。验证：根层 450 首、上限 200 时确认一批后自动加载下一批，200+200+50 三批走完；最后再点扫描时出现整理完毕提示
- [ ] 5.5 修改上限不截断当前结果：只在"取下一批"时读 `batch_limit()`，扫描时不重新触发。验证：表格已有 200 行时把上限改为 50，行数不变；下一批按 50 加载
- [ ] 5.6 为 `batch_limit()` 的四个回落分支与 `scan_folder(limit=)` 补充单元测试（可放在 `tests/test_core.py` 的 `ScanTest` 与新的 `BatchLimitTest`）。验证：`python -m unittest discover -s tests` 全绿

## 6. 记录窗口与按批次撤销

- [ ] 6.1 `executor.undo_journal` 成功后不再删除记录文件，改为写回 `undone_at`（时间戳）；写标记失败只记一条错误，不影响"已还原 N 个文件"的结果。验证：撤销后 `undo-*.json` 仍存在且含 `undone_at`
- [ ] 6.2 `executor.latest_journal` 改为返回最新一条未撤销的记录；新增读取单条记录摘要的函数（时间、文件数、总体积、是否已撤销）。验证：两条记录中撤销较新的一条后，`latest_journal` 返回较旧的那条
- [ ] 6.3 更新 `tests/test_core.py` 中依赖旧行为的断言：`test_undo_restores_everything` 的 `assertFalse(result.journal.exists())` 改为"记录仍存在且已标记撤销"；`test_latest_journal` 增加"撤销后不再返回该条"。验证：这两个用例通过
- [ ] 6.4 实现记录窗口：一个按需 `Toplevel`，上半批次表（时间/文件数/体积/状态），下半明细表（文件/去向）只在选中时加载一条记录，关闭即 `destroy()`；空历史时显示说明文字。主题切换时若窗口开着直接关闭它。验证：对一个执行过两次整理的目录打开记录，看到两批、选中任一批看到逐首去向、关窗后内存中的解析结果被丢弃
- [ ] 6.5 记录窗口的「撤销这一批」：仅当选中批次未撤销且非 busy 可用，走模态确认 + `_run_task(undo_journal)`；撤销完成后刷新批次表并重新扫描主表格。验证：撤销较早那一批后，较新那批的文件位置不变，列表状态与撤销时间正确
- [ ] 6.6 删除主界面的「撤销上次」按钮，footer 改为 `记录…` / `打开` / `执行移动`（执行为 `Primary.TButton`）。验证：`grep -n "撤销上次" song_sorter/gui.py` 无输出；三个按钮在最小尺寸下不换行
- [ ] 6.7 执行确认对话框补充"这批约 X 首 / 约 Y"与冲突策略，仍是模态、仍可取消。验证：点取消后磁盘无任何改动，`.song_sorter/` 不新增文件
- [ ] 6.8 改写 `tests/gui_check.py` 的撤销段：从 `app.undo()` 改为打开记录窗口、选批次、撤销，断言仍覆盖"文件回到原位 + 专辑文件夹被移除"。验证：`python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"` 全段通过

## 7. 文档、版本与截图

- [ ] 7.1 更新 `README.md` 的界面说明：六个区域的读法、主题按钮位置（不再说"勾右上角深色模式"）、每批数量与自动续批的含义、记录窗口的用法、撤销改为按批次。验证：README 中不再出现"撤销上次""含子文件夹""勾右上角"等旧说法
- [ ] 7.2 README 增加一段"记录文件"说明：位于 `.song_sorter/`、逐首记源与目标、可手动清理、清理后无法再撤销对应批次。验证：该段能被"记录"关键词搜到
- [ ] 7.3 版本号 `song_sorter/__init__.py` 改到 `1.2.0`，`CHANGELOG.md` 顶部新增 `1.2.0` 段落，单列 **BREAKING** 说明界面与撤销入口的变化（扫描范围的 BREAKING 由前置 change 记录）。验证：`python main.py --version` 输出 1.2.0
- [ ] 7.4 界面定稿后重拍 `docs/screenshot.png` 与 `docs/screenshot-dark.png`（浅色/深色各一张，窗口不小于 1000×560）。验证：两张图中六个区域完整、无旧版残留控件，README 的图片引用能正常显示

## 8. 集成验证

- [ ] 8.1 用 `C:\Data\Cindy_Projects\Lx_Songs` 走一遍端到端：设每批 2 首 → 扫描（应显示"本批 2 / 根层共 5"）→ 执行 → 自动续批 3 次走完 → 打开记录看到 3 批 → 撤销第 2 批 → 再次扫描确认剩下的是第 1、3 批移走的文件已被当作已分类。验证：每一步的界面文本与文件系统实际状态一致
- [ ] 8.2 全量回归：`python -m unittest discover -s tests`、`python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"`、`openspec validate modernize-ui --strict` 三者全过。验证：三条命令退出码均为 0

## Workflow follow-up

- 本 change 与 `classify-by-location` 同属 1.2.0：先合并前者，再合并本 change，最后一起归档。
- 归档前确认 `theme.py` 已无 `same_fg`、`tree_tags` 已无 `same`（前置 change 在本 change 里留下的死 tag）。
- 归档后把 `design.md` 中记录的实测耗时保留为历史基线，供下次调整常量时对比。
