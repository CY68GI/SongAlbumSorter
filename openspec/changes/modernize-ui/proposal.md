# Proposal

## Why

界面是十几年前的样子：所有控件挤在两条横排里，标题、选项、操作按钮没有视觉层级；深色模式藏在一个选项行末尾的复选框里，标签还写着"深色模式"却不说明它改了什么。同时它还有两个会随库变大而暴露的问题：一次扫描会把全部结果一次性插进表格，几千首就是一次秒级假死；一次执行没有上限，用户无从控制"先处理多少、看看效果再说"。

约束是明确的：**要现代，但不能花哨，不能增加内存**。所以不引入 customtkinter、不用 WebView、不用 Electron —— 结构重排、排版节奏、分组、留白就能拿到大部分观感收益，代价为零。

另外还有一个被现状挡住的需求：移动之后想知道"某首歌去哪了"，以及"撤销的不是最新那一次，而是第 N 次"。现在只有一个"撤销上次"按钮，记录文件里明明逐首写了源与目标，却没有地方看。

## What Changes

- 界面结构重排为六个横区：header（标题、版本、主题切换按钮）→ 目录行（输入框 + 选择/扫描）→ 常驻选项行（三个下拉 + 每批数量 + 移动歌词）→ 表格 → 提示条 → footer（统计 + 记录/打开/执行移动）。选项行常驻不折叠。
- 深色模式：从复选框改为 header 上的单按钮，标签随状态切换。仍读写同一个 `theme` 配置键。
- 表格分批渲染：结果超过 400 行时按每帧 100 行插入，期间界面保持可响应；行数不设上限。
- 高 DPI 缩放：按 `fpixels("1i")/72` 设置 tk scaling，行高与内边距按比例缩放；100% 屏下等于不生效。
- **每批上限**：默认 200 首，用户可填，硬上限 1000；落 `config.json` 的 `batch_limit`。非法输入静默回落到 200 并在提示条说明。上限在扫描阶段生效 —— 只读前 N 个文件的标签，其余留到下一批，因此 5000 首的根层不会被一次性解析。执行完自动续扫下一批；连续 3 批没有可行动项才提示本层整理完。
- **记录窗口**：一个按需创建、关闭即销毁的窗口，上半列出该文件夹的历史批次（时间 / 首数 / 大小 / 是否已撤销），下半显示选中批次的逐首去向，并提供"撤销这一批"。撤销任意批次，不限于最新；撤销后写回 `undone_at` 标记并在列表中置灰。
- **BREAKING（界面）** 删除「撤销上次」按钮，撤销入口统一到记录窗口。
- 配色与样式收敛：新增 `hairline` / `primary` / `primary_hover` / `primary_fg` / `danger_fg` 五个 token，删除 `same_fg` 与 `same` 表格 tag（四状态之后它不可达）；两种主题必须同时具备全部键。
- 执行确认改为模态对话框，内容加上"这批约 X 首 / 约 Y"。
- 空状态与"提示条"承担轻量反馈（例如"每批上限已回落为 200"），不再为这类小事弹窗。
- 版本提升到 1.2.0，重拍 `docs/screenshot.png` 与 `docs/screenshot-dark.png`，CHANGELOG 记录本次界面重构。

## Capabilities

### New Capabilities

- `desktop-ui`: 桌面窗口的版面结构、视觉层级、主题切换、表格渲染节奏与高 DPI 适配 —— 即"看起来与勉强算得上什么样子"。
- `batch-workflow`: 一次处理多少、执行后如何继续、什么时候该告诉用户已经整理完 —— 大库不卡死的流程约束。
- `move-history`: 每次移动留下可查看的逐首记录，并能按批次选择撤销其中任意一次。

### Modified Capabilities

无。`library-scope`（见 `classify-by-location`）是本 change 的前置依赖，其行为不变；本 change 只消费它已经定义的"四状态"与"只扫根层"。

## Impact

受影响的代码：

- `song_sorter/gui.py` —— 主战场：版面重排、分批渲染、批次泵、记录窗口、上限输入、DPI、空状态与提示条。
- `song_sorter/scanner.py` —— 只加一个可选的 `limit` 参数，让扫描在读标签之前截断到本批上限；扫描范围与状态判定不动。
- `song_sorter/theme.py` —— 新增五个 token、删除 `same_fg`、`tree_tags` 去掉 `same`、为 header/hairline/primary 等加样式。
- `song_sorter/executor.py` —— journal 写回 `undone_at`；撤销成功后不再删除记录文件；`latest_journal` 改为"最近一次未撤销"。
- `tests/test_theme.py` —— tag 集合断言从 5 个改为 4 个，token 集合断言随新键更新。
- `tests/gui_check.py` —— 深色切换断言改为按钮路径；撤销改为从记录窗口选批次；空状态与摘要断言调整。
- `%APPDATA%\SongAlbumSorter\config.json` —— 新增 `batch_limit`。

不受影响的代码：`naming.py`、`metadata.py`、`cli.py`（CLI 不做批次上限与记录窗口，保持一次跑完，因此不传 `limit`）。

受影响的文档：`README.md`（界面说明与批次语义）、`docs/screenshot*.png`、`CHANGELOG.md`、`song_sorter/__init__.py` 版本号。

遗留数据：`.song_sorter/undo-*.json` 里已有的旧记录没有 `undone_at` 字段，记录窗口须按"存在即未撤销"处理，不迁移文件。
