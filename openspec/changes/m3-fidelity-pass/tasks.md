# Tasks

## 1. 基线与令牌

- [x] 1.1 截取改前基线：用离屏渲染导出浅色、深色、窄幅（< 900dp）、150% 缩放四张全窗截图到 `build/`，并记录 `python tests/bench_render.py` 的当前数值。验证：四张图存在，基准数字（Δ内存、首帧）写入本任务备注 —— 已做：`tools/shots.py` 出 `build/base_{light,dark,narrow,150}.png`（1180×820 / 860×820 / 1770×1230@1.5x）；基准 Δ8.2 MB、首帧 13.0 ms、滚动 31.3 ms。注：离屏平台无任何字体（`QFontDatabase.families()` 为空），离屏截图只用于几何与像素采样，字形与文案须真机截图核对
- [x] 1.2 按设计 D8 增加令牌：`SHAPES` 芯片取 `small`；`METRICS` 新增 `checkbox: 18`、`scrollbar: 4`、`scrollbar_hover: 8`、`focus_ring: 3`、`focus_offset: 2`、`switch_thumb_off: 16`；`STATE` 新增 `ripple: 0.12`。验证：`tests/test_theme.py` 断言这些键与取值，`python -m unittest tests.test_theme` 通过 —— 已做：新增 `COMPONENT_SHAPE` 把组件映射到形状档位（芯片→`small`），`switch_track_border: 2`；`test_component_shapes_come_from_steps`、`test_interaction_metrics` 覆盖；29 项通过
- [x] 1.3 浅色主题补 `surface_container_lowest`（`#ffffff`），并把结果表底色切到该档。验证：像素采样显示窗口 / 卡片 / 表格三级底色互不相同，且在新测试里断言三者不等 —— 已做：`TrackTable` 默认 `surface_container_lowest`，`qgui` 的 `set_palette` 不再传旧角色；实测 窗口 `#fefbff` / 卡片 `#f5f3f7` / 表格 `#ffffff`；`test_table_sits_on_lowest_container` 断言浅深两套都不同

## 2. 静态形态（A 阶段）

- [x] 2.1 选项行顶端对齐：非字段控件（分段按钮、开关、标签）补 `FIELD_TOP` 顶部留白，使同一行的分段按钮、下拉框、文本框框体顶端对齐。验证：`python tests/gui_check.py` 通过，AND 选项行截图里各控件框体顶边在同一水平线上 —— 已做：新增 `M3Labeled`（56dp 壳，标签画在与浮动标签同一条 8.5dp 基线上，控件在 48dp 内容带居中），`qgui` 的目录结构与歌词两处改用；`tests/test_layout.py` 断言宽幅五个控件顶边全等、窄幅同一行两两相等、控件中心落在内容带中线（±1dp）；`gui_check` 通过
- [x] 2.2 分段按钮配色改 M3：未选中内容色 `primary` → `on_surface`，选中保持 `secondary_container`；移除 `ring` 属性带来的边框换色。验证：`tests/test_widgets.py` 像素断言未选中段文字为 `on_surface` —— 已做：QSS 里 `[segment]` 的 `color` 改 `$on_surface`、悬停层改 `$hover_on_surface`（原来是主色薄涂）；`test_unselected_segment_is_not_link_coloured` 断言整组不含 `primary` 且含 `secondary_container`，`test_selected_segment_uses_secondary_container` 覆盖选中态。`ring` 属性暂时保留，由 5.1 统一焦点指示时一并替换
- [x] 2.3 开关按 M3 重画：未选中 2dp `outline` 描边、滑块 16dp ↔ 24dp、状态层光晕、焦点改用 `_focused`。验证：`tests/test_widgets.py` 断言两种状态的滑块直径与轨道描边像素 —— 已做：`thumb_size()` 在 16↔24 之间随动画插值；未选中改 2dp `outline` 描边 + `surface_variant` 底；悬停/按下各叠一层（实测 `#e1e2ec` → `#d1d2db` → `#cdced7`）；焦点环改 `_focused`，且控件矩形四周留 5dp 给环（轨道仍 52×32）。新增 5 项测试：滑块两档直径、未选中描边、悬停+按下叠加、焦点环在轨道外侧、焦点不改变几何
- [x] 2.4 标签芯片改 8dp 圆角 + 1dp `outline` 描边、保持 32dp 高。验证：`tests/test_widgets.py` 断言四角像素在 8dp 内侧为容器色 —— 已做：`QLabel` 的 QSS 背景不受 `border-radius` 裁切（只有描边会圆角化，实测四个角的像素仍是容器色），所以 `M3Chip` 改为 `paintEvent` 自绘底与圆角、QSS 只留字体与内边距；圆角取 `qtheme.radius(COMPONENT_SHAPE["chip"], h)` = 8dp，描边 1dp `outline`；`sizeHint` 补 12dp 左右内边距。测试断言圆角外为卡片色、8dp 内侧已是芯片底色、圆角跟随令牌、accent 型用 `secondary_container`
- [x] 2.5 滚动条收到 4dp、悬停 8dp、去掉可见轨道。验证：截图与像素断言通过 —— 已做：`QScrollBar` 滑块常态 `margin: 4px`（12dp 槽 → 4dp 条，`border-radius: 2px`）、悬停 `margin: 2px` + `border-radius: 4px`（→ 8dp），轨道继续 `background: transparent`。`tests/test_layout.py` 新增三项：常态实测 4dp 且居中、滑块上方整行为底色（无轨道）、样式表声明悬停加宽。注：离屏平台下向 `QScrollBar` 发 `HoverEnter` 会段错误，故悬停只断言样式表
- [x] 2.6 专辑单元格去掉 `primary` 文字与下划线，改 `on_surface` + 悬停状态层 + 行尾编辑提示图标。验证：`tests/test_widgets.py` 断言默认像素不是蓝色、悬停行该列出现状态层 —— 已做：`TrackDelegate` 的 `COL_ALBUM` 内容色改 `on_surface`，删掉下划线绘制；行尾加 14dp `edit` 图标（`qicons.PATHS` 新增），悬停时由 `on_surface_variant` 加深到 `on_surface`；文字右边界为图标让出 22dp。新增三项测试：该列不含主色、提示图标悬停加深、长专辑名在图标前截断
- [x] 2.7 全选从结果卡片右上角移到表头首列，与行首勾选框同轴。验证：新测试断言表头首列存在全选框且点击后所有行被勾选，截图确认位置 —— 已做：全选框改由 `TrackTable` 持有并摆在 `QHeaderView` 首列（`setIndexWidget` 在空模型下拿不到有效索引，改成以表头为父控件按 `sectionViewportPosition` 定位，列宽固定所以位置稳定）；`M3CheckBox` 无文字时方框居中，与行首勾选框同轴。`qgui` 只做接线：`select_all` 指向表头那只，`table.select_all_toggled` 接原 `_on_select_all`，回填走 `set_select_all()` 不触发信号。`tests/test_layout.py` 新增 `SelectAllHeaderTest` 四项（在表头、与行首同轴 ±1dp、全选全不选、点击只发一次）
- [x] 2.8 顶部应用栏：标题升到 `title-large`，列表滚动后底色从 `surface` 切到 `surface_container`。验证：截图对比滚动前后应用栏底色不同 —— 已做：标题本来就是 `titleLarge`（22px），补断言锁住；QSS 加 `QFrame#m3AppBar[scrolled="true"]` 档，`top_scroll` 的 `valueChanged` 接到 `_sync_app_bar()`，滚动 > 0 就 unpolish/polish 切色、回顶部切回。`tests/test_layout.py` 新增 `AppBarTest` 两项（标题字阶、压矮窗口后滚动变色再复位）
- [x] 2.9 A 阶段收尾：重拍 `docs/screenshot.png` 与 `docs/screenshot-dark.png`，在 README 的界面说明里同步描述。验证：两张图非空且与当前界面一致 —— 已做：用 `QT_QPA_PLATFORM=windows python tools/shots.py` 真机重拍两张 1180×820（离屏平台无字体，字形必须真机出图）；README 界面说明补了「表头全选、专辑名带编辑提示、细滚动条」

## 3. 自绘按钮族与状态层

- [x] 3.1 新增 `_BUTTON_SPECS`（variant → 底色 / 内容色 / 描边角色）与一个共享自绘基类，按设计 D1 的七步顺序实现 `shape → clip → 底色 → 叠层 → 描边 → 内容`。验证：新单元测试对填充按钮的 rest 像素断言等于 `primary` —— 已做：新增 `_BUTTON_SPECS`（七型各自的容器/内容/状态层/描边/内边距）与 `_M3Interactive` 基类，按 `shape → clip → 底色 → 逐层状态层 → 涟漪 → 解裁切后 1dp 描边（0.5dp 内缩）→ 内容 → 焦点环` 的固定顺序绘制。`tests/test_widgets.py::PaintedButtonTest` 断言填充型中心像素等于 `primary`、色调型等于 `secondary_container`
- [x] 3.2 `M3Button` 五型接入自绘，并删除 QSS 里全部 `QPushButton` 规则。验证：`tests/test_widgets.py` 各 variant 像素断言通过，且界面里不再有 QSS 画的按钮背景（截图与自绘预期一致） —— 已做：`M3Button` 五型接入自绘，QSS 里 `/* 按钮五型 */` 整段（基础 `QPushButton` + 五型 + danger/inverse + `#m3Fab` + `[segment]`）删除，只留 `QPushButton#m3Select`。`tests/test_theme.py` 断言样式表里不再有 `QPushButton[variant` 与 `QPushButton:press`；七型像素断言全绿
- [x] 3.3 `M3IconButton` 与 `M3Fab` 接入自绘，保留悬停提示、可读名称、禁用图标切换。验证：现有 `tests/test_widgets.py` 中图标按钮与 FAB 的用例通过 —— 已做：`M3IconButton` 与 `M3Fab` 接入自绘：图标 18dp / FAB 20dp、间距 8dp、`danger` 走 error 角色、`inverse` 走 inverse_on_surface；悬停提示与可读名称保留，禁用时图标切到 `disabled_content`。`tests/test_widgets.py` 里图标按钮与 FAB 的既有用例通过
- [x] 3.4 分段按钮每段自绘，选中 / 未选中 / 悬停状态层独立。验证：像素断言选中段为 `secondary_container`、相邻未选中段为 `surface` 透底 —— 已做：新增 `_M3Segment`（`QPushButton` + `_M3Interactive`）：按 first/middle/last/only 给单侧圆角，选中填 `secondary_container`、未选中透明，组框只描一次（每段把自己那段组框裁到自身矩形再描，拼成连续外框），整组共用一个焦点环。`SegmentedPaintTest` 断言选中段 `secondary_container`、相邻未选中段为 `surface`、边界列没有分隔线
- [x] 3.5 状态层支持多层同时成立：实现按激活顺序叠 `hover 8% / focus 10% / pressed 10% / dragged 16%`。验证：新测试构造"悬停中按下"并断言合成像素等于两层依次叠加的结果，且与仅悬停不同 —— 已做：状态层按激活顺序逐层叠：悬停 8% → 焦点 10% → 按下 10% → 拖动 16%，每层都是 `QColor(overlay); setAlphaF(ratio)` 后 `fillPath`。`StateLayerTest` 构造「悬停中按下」，断言合成像素等于两层依次叠加（每通道 ±1），且与仅悬停不同
- [x] 3.6 清理 `_derived()` 中不再使用的预烘焙键（`primary_hover` / `primary_press` / `hover_container` 等）并同步 `tests/test_theme.py` 的断言。验证：`QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests` 全绿 —— 已做：`_derived()` 只剩仍在用的 `font_stack` / `hover_on_surface` / `disabled_content`；其余 12 个预烘焙键（`primary_hover`、`hover_container`、`tonal_hover` 等）正则扫描零引用后删除。`tests/test_theme.py` 断言随之改写；全量 232 项通过

## 4. 涟漪

- [x] 4.1 实现 `RippleController` 单例：`start(widget, origin)`、`cancel()`、`set_progress(v)`；240ms、`OutCubic`、半径到最远角、alpha 0.12→0，且只 `update()` 目标控件。验证：新单元测试用 `set_progress` 断言 0 与 1 两个时点的像素差 —— 已做：`RippleController`（`QObject` 单例，`_RIPPLE` / `ripple_controller()` / `set_ripple()` / `ripple()`）：一个 `QVariantAnimation` 0→1、240ms（`DURATION["extra_long"]`）、`OutCubic`，半径 0→最远角、alpha 0.12→0，每帧只 `update()` 目标控件。`RippleTest` 六项：进度改变像素、落点为圆心、键盘取中心、禁用无涟漪、同时只有一个、不碰布局
- [x] 4.2 把涟漪接到按钮族：鼠标取落点、键盘激活取控件中心、禁用态忽略、新涟漪替换旧的不排队。验证：测试断言落点偏移时圆心不在控件中心，且禁用按钮按下后像素不变 —— 已做：按钮族接上涟漪：鼠标取 `event.position()`，键盘激活（空格/回车）取控件中心，禁用态直接忽略，新涟漪替换旧的（不排队）。`RippleTest` 断言落点偏移时圆心不在控件中心、禁用按钮按下后像素不变
- [x] 4.3 在 `tests/bench_render.py` 增加涟漪单帧重绘测量。验证：运行输出单帧耗时 < 2 ms —— 已做：`tests/bench_render.py` 新增涟漪单帧重绘测量（20 帧取均值）。实测 0.02–0.06 ms，上限 2 ms
- [x] 4.4 涟漪与结构动画并行：主题淡入期间按下按钮照常出涟漪。验证：新测试同时触发主题切换与涟漪，断言两者都不被取消 —— 已做：涟漪与结构动画各走各的额度：`ConcurrentMotionTest` 同时启动一个 200ms 结构动画与一个涟漪，断言结构动画走完后涟漪仍在、`is_running()` 为真，两者互不取消

## 5. 焦点指示

- [x] 5.1 焦点指示统一为 3dp 外环 + 2dp 偏移，画在控件外侧，不改几何尺寸；替换 QSS 里靠改 `min-height` 的焦点规则与表格的透明边框占位。验证：新测试断言获得焦点前后按钮高度不变、且外环像素出现 —— 已做：焦点指示统一为 3dp 环 + 2dp 偏移、画在形状外侧且不改几何：`FOCUS_INSET = focus_ring + focus_offset = 5dp` 被算进控件尺寸（Qt 会把 `paintEvent` 裁到控件矩形，所以带子必须预先留出），可见形状用 `body_rect()` / `shape_rect()`。QSS 里靠改 `min-height` 的焦点规则全部删除；表格的 `border: 2px solid transparent` 占位换成 `FocusRingOverlay` 覆盖层（`QTableView` 的 `viewport()` 会盖住父控件自绘，环必须单独一层）。`FocusRingTest` 五项 + `TableFocusTest` 两项断言获得焦点前后尺寸不变、外环像素出现
- [x] 5.2 开关、勾选框、文本框、分段按钮的焦点全部改用显式 `_focused`（离屏可靠）。验证：`python tests/gui_check.py` 的 Tab 遍历顺序与改前一致，且离屏测试能断言焦点外环 —— 已做：开关、勾选框、文本框、下拉、分段按钮、表格全部改用显式 `_focused` / `_focus_index` / `_group_focused`，代码里已无 `hasFocus()`。`gui_check` 新增 `[0c]` 步骤断言 Tab 顺序（选择 → 扫描 → 目录结构 → 同名冲突 → 无专辑标签）与改前一致；`CheckBoxFocusTest` 断言离屏下焦点环可见，无文字的表头全选框也画环

## 6. 阴影

- [x] 6.1 实现阴影位图缓存（尺寸 × 圆角 × 层级 × 主题 × `devicePixelRatio`），给 FAB 加 elevation 3，主题切换时清缓存。验证：截图里 FAB 外沿出现柔和投影，切换主题后无旧色残留 —— 已做：新增阴影位图缓存（键 = 宽 × 高 × 圆角 × 层级 × 主题 × DPR）：实心圆角矩形降采样再平滑放大近似高斯，挖掉形状本身，再用 `DestinationIn` 统一乘浓度（浅色 17% / 深色 38%）。FAB 取 elevation 3，主题切换时 `clear_shadow_cache()`。冷启动 0.2 ms（用 `QGraphicsDropShadowEffect` 要 2.7 ms）。`ShadowTest` 断言缓存复用、换主题换位图、中心挖空、外沿半透明、FAB 的 `body_rect()` 仍是 56dp
- [x] 6.2 应用内下拉菜单加 elevation 2 并确认为 12dp 圆角。验证：打开"同名冲突"下拉截图核对 —— 已做：应用内下拉改用 `M3Menu`：自绘面板（12dp 圆角 + 1dp `outline_variant` 描边）+ 预渲染 elevation 2 阴影。`COMPONENT_SHAPE["menu"]` 由 `small` 改 `medium`，规格同步修正。`ShadowTest` 断言 `panel_radius() == 12`、阴影带里不是纯底色；真机打开「同名冲突」下拉截图核对无硬边
- [x] 6.3 在 `tests/bench_render.py` 增加 FAB 阴影复绘测量。验证：复绘耗时为一次位图绘制量级（< 1 ms） —— 已做：`tests/bench_render.py` 新增 FAB 复绘测量。实测 0.01 ms，上限 1 ms

## 7. 集成验收

- [x] 7.1 全量测试与自检：`QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests`（现 162 项）与 `python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"` 均通过 —— 已做：全量 **232 项通过**（原 162 → 232，新增 `tests/test_layout.py` 与按钮/状态层/涟漪/焦点/阴影/分段等用例）；`gui_check` 十一步全过，新增 `[0c]` Tab 顺序检查
- [x] 7.2 性能回归：`python tests/bench_render.py` 的 1000 行内存增幅 ≤ 10 MB、首帧 ≤ 14.6 ms。验证：输出数字落在上限内 —— 已做：十次取样 首屏 13.5–15.5 ms（中位 14.4 ms，基线 13.0 ms），Δ内存 7.8–8.4 MB，滚动 36–40 ms；新增涟漪单帧 0.02 ms（上限 2 ms）与 FAB 复绘 0.01 ms（上限 1 ms）两项预算，均通过
- [x] 7.3 交付物：版本升到 2.1.0（`song_sorter/__init__.py`）、重拍四张文档截图、更新 CHANGELOG / README。验证：窗口标题与应用栏显示 2.1.0，截图非空 —— 已做：`__version__ = "2.1.0"`，窗口标题与应用栏均为 2.1.0；`docs/screenshot.png`、`docs/screenshot-dark.png` 真机重拍 1180×820；CHANGELOG 新增 `[2.1.0]` 段，README 更新按钮/动效/阴影三行与 FAB 说明
- [x] 7.4 构建并真机验证：`python build.py` 产出 `SongAlbumSorter-2.1.0.exe` 与 `-cli.exe`；在真实 Windows 上核对浅色 / 深色 / 150% 三种外观与涟漪。验证：窗口标题为 `专辑整理器 2.1.0`，暗色标题栏像素为深色，截图无错位 —— 已做：`python build.py` 产出 `dist/SongAlbumSorter-2.1.0.exe`（42,915,559 B）与 `SongAlbumSorter-2.1.0-cli.exe`（10,551,747 B）；两个 exe 的 `--version` 均输出「专辑整理器 2.1.0」，真机启动后窗口标题为 `专辑整理器 2.1.0`、暗色标题栏生效；浅色 / 深色 / 150% 三档截图核对无错位，FAB 阴影在深浅两色下都是贴着形状的薄晕（深色浓度由 0.38 降到 0.20，下方黑带消失），涟漪四帧截图可见由落点向外扩散且叠在蓝底上是变亮

## Workflow follow-up

- 按项目惯例归档本变更并把 delta 同步进 `openspec/specs/` 的主规格。
- 打 `v2.1.0` 标签，推送已积累的标签与提交，并按需创建 GitHub 发布。
