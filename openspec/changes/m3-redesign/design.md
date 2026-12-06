# Design

## Context

见 proposal.md 的 Why。实现现状：

- `qgui.py`（855 行）一个文件里同时有模型、窗口、QSS（第 375–520 行，约 145 行字符串）、主题切换、扫描/执行的后台任务与全部业务交互。UI 结构由 `_build_header`/`_build_toolbar`/`_build_options`/`_build_table`/`_build_footer` 五个方法拼出六条横带，边界靠 `_hairline()`（1px QFrame）。
- `qtheme.py`（94 行）只有 `THEME_LIGHT`/`THEME_DARK` 两张 30 个语义角色的字典 + `SEED` + `FONT_FAMILY`；`tests/test_theme.py` 校验两套键名一致。
- `qrecords.py`（217 行）的 `RecordsDialog` 是普通 `QDialog`，`QGraphicsDropShadowEffect` 只加在对话框本身。
- 交互确认走 `QMessageBox`；`tests/gui_check.py` 通过 monkeypatch 把 `QMessageBox.question` 固定答"是"。
- 主题切换用 `QPropertyAnimation(self, b"windowOpacity")` 做整窗淡入。

约束：不改业务逻辑（扫描、命名、执行、记录格式），只换外壳；常驻内存增幅不超过 10 MB；不能引入新的运行时依赖（PySide6 之外零新增）。

## Goals / Non-Goals

**Goals:**

- 把"界面 = 一张 QSS + 六条横带"换成"界面 = token 表 + 组件层 + 组装层"，让后续加控件不再改 QSS 字符串。
- 所有 M3 语义（字阶、形状、高度、状态层、动效）落在代码里的常量，而不是散落的魔法数。
- 视觉与 M3 参考实现可逐项对照（按钮五型、文本框、开关、菜单、提示条、对话框、数据表）。
- 逻辑层零改动：`MainWindow` 的 `scan/apply/_run_task/_set_busy/_on_applied` 等方法保持原样可复用。

**Non-Goals:**

- 不实现涟漪以外的 Material 动效（形状变形、弹簧、预测返回）。
- 不做响应式导航栏（窗口只有一屏，没有二级页面）、不做侧边抽屉。
- 不改表格列语义、不改配置字段名、不改记录文件格式。
- 不做浅色/深色以外的主题（不引入品牌换肤）。

## Decisions

### 1. 拆成四层，而不是扩充单个文件

```
qtheme.py      颜色角色 + 字阶 + 形状 + 高度 + 动效 + 状态层  <- 纯数据
qicons.py      矢量图标路径 + 着色缓存                       <- 纯绘制
m3widgets.py   AppBar / Card / Button 五型 / TextField /
               SegmentedButton / Switch / Dropdown / Chip /
               FAB / Snackbar / LinearProgress / Scrim /
               Dialog / DataTableDelegate                     <- 组件层
qgui.py        组装 + 业务交互（保留现有方法名）              <- 组装层
```

替代方案：继续在一个文件里加 QSS。问题是 QSS 无法表达状态层叠加、动画开关和自定义绘制的勾选框，越加越乱，而且 `_qss()` 已经是 145 行的字符串拼接，任何新控件都要动它。

### 2. QSS 优先，自绘只用在 QSS 表达不了的地方

QSS 负责：背景、圆角、内边距、字阶、边框、`:hover`/`:pressed`/`:focus` 的各态颜色（用 Python 预计算好叠加后的复合色写进 QSS，见下条）。

自绘负责：图标、勾选框、开关滑块、不确定态进度条、提示条淡入、对话框遮罩、表格行 hover 与列布局。

替代方案：全部 `paintEvent` 自绘。代价是重写文字排版、焦点、可访问性、文本选择，收益只是"更纯"，不划算。

### 3. 状态层用预计算复合色，不用半透明叠加

`qtheme.state(base, overlay, alpha)` 用线性插值算出复合色（8%/10%/16%），在 `apply_theme` 时一次性生成 QSS 文本。这样悬停效果与 M3 数值完全一致，又不需要每个控件都加一层透明 widget。

替代方案：给每个控件在 `paintEvent` 里叠一层 `QColor(alpha)`。控件多了就是几十次额外绘制，且在 QSS 控件上还要重写绘制。

### 4. 图标用 Material Symbols 的路径数据内联在代码里

图标以 24×24 网格的 SVG path 字符串形式写在 `qicons.py`（Apache-2.0，README 附出处），用 `QPainterPath` 解析为路径，按（名称、尺寸、DPI、颜色）缓存成 `QPixmap`。主题切换时清空缓存重绘。

需要的最小集合：`music_note`、`arrow_downward`、`folder_open`、`refresh`、`history`、`light_mode`、`dark_mode`、`more_vert`、`expand_more`、`close`、`check`、`error`、`undo`、`drive_file_move`、`chevron_right`。

替代方案：用文字符号（`▾`、`×`、`‹`）。这正是当前的做法，问题是字形随字体变化、基线对不齐、缺字就变方块，M3 里也不存在这种图标。

### 5. 结果表用委托绘制，模型接口不变

`TrackTableModel` 保持现有 `flags/data/setData/_display` 与 `albumEdited = Signal(int)`；新增 `TrackDelegate(QStyledItemDelegate)` 画勾选框、省略文本、专辑列的主色下划线、说明列的错误色，并用视图的 `hovered` 索引画行状态层。行高 48，`setWordWrap(False)`、`ElideRight`，`resizeColumnsToContents` 只在扫描完成时按固定比例算一次，之后固定。

这样 `gui_check.py` 里"改专辑 → 目标文件夹列变化"这类断言仍然成立，只是取控件的方式改了。

### 6. 确认对话框做成窗口内浮层，记录仍是独立窗口

- 确认类（执行移动、撤销、结束进程提示）：在 `MainWindow` 内放一个 `Scrim` 覆盖层 + 居中卡片（`extra-large` 28dp 圆角），遮罩用 `scrim` 角色 32%。没有独立窗口，就没有标题栏、阴影和无边框拖拽问题，也天然跟随主窗口大小。
- 记录：保持独立 `QDialog`，改成无边框 + 圆角卡片 + 外沿阴影 + 双栏，`show()` 非模态，与现在的"不阻塞主界面"一致。

替代方案：两者都用独立 QDialog。确认框用独立窗口会多一个任务栏项、闪烁、焦点抢占；两者都用浮层则记录窗口会挡住主界面，看记录时无法操作。分开处理是刻意的。

### 7. 原生窗口边框 + DWM 深色标题栏

保留 `Qt.Window`（不 `FramelessWindowHint`），在 `showEvent` 后通过 `ctypes` 调 `DwmSetWindowAttribute(hwnd, 20, 1)`（Win10 20H1 之前用属性 19），让标题栏跟随深色。调用失败静默忽略。

替代方案：无边框自绘标题栏。视觉最纯，但要自己实现拖动、八向缩放、贴边、双屏行为，任何一处做差都是明显退步；M3 客户端区已经能表达全部设计语言。

### 8. 记录用双栏，批次列表窄、明细宽

左侧 240dp 固定宽批次列表（时间 + "N 个文件 · 体积"，已撤销则整行降透明度并标灰），右侧明细两列（文件 / 去向）。选择切换时只重建右侧模型，不重建左侧。

### 9. 布局按窗口宽度给两档，不做像素级响应式

内容区宽度 ≥ 900 时卡片内边距 24、卡片间距 16；< 900 时内边距 16、间距 12。只在 `resizeEvent` 里切这两档，不引入栅格系统。最小窗口 720×560。

### 10. 现有的三处行为必须原样保留

- 主题持久化（`config.json` 的 `theme` 字段）与 `QPropertyAnimation` 淡入（时长从 150 提到 200，仍在 token 内）。
- 空态提示（`_show_empty`/`_hide_empty`）改成卡片内的居中说明，逻辑不变。
- `_run_task` 的后台线程 + 信号回调模式不变，进度指示改由 `LinearProgress` 的 `setBusy(bool)` 驱动。

## Risks / Trade-offs

- **组件层膨胀成半个框架** → 限定清单为 material-theme 规格里列的 14 类，超出的一律用组合而不是新增组件；组件只在本项目内用，不追求通用 API。
- **QSS 复合色在暗色下偏灰** → 叠加比例写死为 M3 数值，生成后用离屏截图对比参考色值，偏差超过 2/255 就调整。
- **委托绘制的可访问性弱于真实控件** → 为表格设置 `accessibleName`，勾选支持空格键与全部勾选快捷键；勾选区域命中测试在委托里实现。
- **`gui_check.py` 大面积改写可能掩盖真实回归** → 重写时逐条保留原断言的语义（扫描、勾选、改专辑、深色、执行后撤销、上限回落、空批次提示），只换定位方式；改完先跑一遍旧版界面确认能复现，再跑新版。
- **无边框记录窗口拖不动** → 记录窗口保留系统标题栏的替代方案是"工具栏式拖动区"（整块头部可拖），并在 Esc 关闭；若不顺手，退回普通带边框 QDialog（视觉让步一处）。
- **DWM 属性写在错误常量导致标题栏不跟随** → 属性 20 失败时回退 19，两者都失败就不处理，不影响功能。
- **性能回退** → 内置 1000 行基准（`tests/bench_render.py` 已存在则扩展），记录常驻内存与首屏时间，超过 10 MB 或 300 ms 视为失败。

## Migration Plan

1. 先落 `qtheme` token 与 `qicons`，此时旧界面用新 token 仍能运行（旧 QSS 从 token 取值）。
2. 再落 `m3widgets`，逐块替换 `qgui` 的六条横带为新外壳；每替换一块跑一次 `gui_check`。
3. `qrecords` 改双栏放最后，改完重跑记录相关断言。
4. 全量通过后升版本到 2.0.0、重拍截图、更新 README 与 CHANGELOG。
5. 回滚：`qgui`/`qrecords` 与旧 QSS 在同一提交里可还原；业务逻辑与数据格式未变，回滚无数据风险。

## Open Questions

- Windows 10 的老版本对深色标题栏支持不完整，标题栏可能仍是浅色。这属于系统限制，不影响验收，实现时记录在 README；若确实难看，再考虑 `FramelessWindowHint` 的备选方案（需要单独一轮）。
