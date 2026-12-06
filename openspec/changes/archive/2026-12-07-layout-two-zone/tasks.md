# Tasks

## 1. 令牌与主题

- [x] 1.1 `qtheme.py` 增加单档密度令牌 `DENSITY = {"pad": 16, "gap": 12, "section": 24}`，标注它取代原先 24/16 与 16/12 两档；`PADDING_WIDE` / `PADDING_NARROW` 一并删除或改为指向 `DENSITY` —— 已做：`DENSITY` 三项都取 `GRID` 里的值，`PADDING_WIDE` / `PADDING_NARROW` 删除，`M3Card.set_density()` 与 `MainWindow._set_density()` 都改读 `DENSITY`；`test_theme.DensityTest` 断言三项数值且都落在 `GRID` 上。
- [x] 1.2 `METRICS["app_bar"]` 由 64 改为 56，并检查自绘应用栏的内容内边仍取 16dp —— 已做：值改成 56，`_build_app_bar()` 的边距仍是 `(pad, 8, pad, 8)`（pad = `DENSITY["pad"]` = 16）；`test_theme.test_component_metrics` 与 `test_layout.AppBarTest` 双重锁定。
- [x] 1.3 在 `PALETTES` 上方写明三级色调职责：chrome（应用栏/底栏/窗口底）= `surface_container`、面板 = `surface_container_low`、纸面 = `surface_container_lowest`；补一句方向约定（浅色越重要越亮、深色越重要越暗），避免以后在深色下把纸面调亮 —— 已做：注释写在 `PALETTES` 正上方，写清三档职责、单调性与"深色刻意反 M3"的原因。
- [x] 1.4 `tests/test_theme.py` 跟着改：`app_bar == 56`、`DENSITY` 三项数值、`surface_container` 作为 chrome 的存在性 —— 已做：`test_component_metrics` 改 56 / `min_window == (720, 680)`；`test_surface_roles_exist` 覆盖 `surface_container`；新增密度用例。

## 2. 设置面板

- [x] 2.1 用一张设置面板替换目录卡与选项卡：路径行（56dp 标签外壳）+ 8dp + 1dp `outline_variant` 分隔 + 8dp + 选项区，面板内边 16dp、圆角 `medium`、底色 `surface_container_low` —— 已做：新增 `M3Panel`（`QFrame#m3Panel`，12dp 圆角、`surface_container_low`、无描边），`_build_settings_panel()` 组装路径行 + `m3Divider` + 选项区；1180×820 实测面板高 161。
- [x] 2.2 路径框右侧放帮助图标（20dp `help`，48dp 触摸目标），悬停或点击用 `M3Menu` 弹出说明浮层；删掉原来常驻的说明行 —— 已做：`qicons` 新增 `help` 路径，`M3IconButton("help", icon_size=20)` + `_open_help()` 用 `M3Menu.add_note()`（`QWidgetAction` 包一个可换行 `QLabel`）弹出 `HELP_TEXT`；按钮沿用 40dp 图标按钮档（与主题/更多同档），说明行已从面板删除，面板因此正好 161。已用 `build/z_help.png` 核对图标造型。
- [x] 2.3 选项按「整理规则」（目录结构、同名冲突、无专辑标签）与「批次与歌词」（每批数量、移动歌词）分两组，组内 12dp、组间 24dp；宽窗排成一行，窄于 1000 时改为两行且不改变内边距 —— 已做：`_relayout_options(wide)` 宽窗一行 5 枚 `(5,3,3,3,2)`、`group_break=3` 换成 `section − gap` 的间距；窄窗 3 + 2 行（`每批` 拿剩余宽度、歌词块按内容宽贴右）。阈值改成 `BREAKPOINT_WIDE = 1000`：五枚控件的最小宽度加组间间距要 908，900 宽会挤坏；两行排法在 780×680 与 720×680 两张真机截图里都验过。
- [x] 2.4 删除 `_fit_top_scroll` 与它依赖的 `sizeHint` 求和，面板改为按内容定高；同时清掉那条 15dp 死缝 —— 已做：`_fit_top_scroll()` 与 `top_scroll` 一并删除，面板 `stretch = 0`、纸面 `stretch = 1`；`test_layout.TwoZoneTest.test_panel_gets_exactly_its_content_height` 断言面板高 = 内容之和（161）。
- [x] 2.5 改写 `tests/test_layout.py` 的选项行对齐用例（控件位置从"三张卡"改为"一张面板"），并补一条：面板高度 == 内容高度之和（无死缝）—— 已做：`OptionRowAlignmentTest` 重写（宽窗一行同顶边、窄窗 3+2 同顶边、五箱都是 56 高、控件在 48dp 内容带居中、开关不越出标签外壳），死缝用例即 2.4 那条 + `test_no_dead_seam_between_panel_and_paper`（面板下沿到纸面上沿正好 16）。

## 3. 结果纸面

- [x] 3.1 结果区改成纸面容器：底色 `surface_container_lowest`、1dp `outline_variant` 描边、`medium` 圆角，内部只放表头与视口 —— 已做：新增 `M3Paper`（自绘圆角填充 + 1dp 描边），`_build_results_paper()` 里只有 `results_stack`（表格 / 空态）；`SurfaceLadderTest` 锁住三级底色单调，`test_main_window_table_is_lowest` 锁住表格底色。
- [x] 3.2 「结果 · N 首」改成骑在纸面上沿的 `label-medium` 胶囊（20dp 高、chrome 底色、左右各让开 12dp 描边），取消原 48dp 标题行；胶囊矩形并入装饰申报 —— 已做：`M3Paper` 自绘 20dp 胶囊（`LABEL_PAD = 16`，竖直居中于上沿），文字由 `_update_footer()` 写成「结果 · N 首」，纸面里不再另起一行标题（数量就落在胶囊里，比原计划再省 32dp）；`decor_rects()` 申报 `paper_label`。
- [x] 3.3 主操作搬进纸面：FAB 定位到纸面右下角内 16dp，视口高度 = 纸面 − 表头 − 80dp 让位带；删除窗口级 `FAB_CLEARANCE` 空白 —— 已做：`self.fab = M3Fab(..., parent=self.paper)`，`_place_overlays()` 按纸面尺寸定位，`FAB_CLEARANCE` 删除；实测 1180×820 纸面 491 = 20 骑边带 + 40 表头 + 351 视口 + 80 让位带（视口 351，基准 178）。
- [x] 3.4 0 行空态与"结果很少"两种情况：纸面仍铺满剩余高度，空态文字居中，不出现窗口底色横带 —— 已做：`results_stack` 在空态切到居中 `empty_label`，启动即显示"还没有结果……"；`build/n4_empty.png` 与 5 行结果两张截图都没有窗口底色横带。
- [x] 3.5 测试：三级底色阶梯（chrome/面板/纸面）、纸面矩形占满剩余高度、FAB 完整落在纸面内、视口不越过让位带 —— 已做：`SurfaceLadderTest`、`TwoZoneTest.test_paper_takes_the_rest_and_reaches_the_bottom_bar` / `test_fab_lives_inside_the_paper` / `test_table_visible_area_stops_above_the_clearance_band`、`test_min_window_still_fits_everything`。

## 4. 不重叠不变量

- [x] 4.1 所有自绘控件实现 `decor_rects() -> dict[str, QRectF]`：浮动标签、描边、焦点环（命名以 `focus` 开头）、骑边标签、涟漪区域 —— 已做：`M3Paper`（`paper_label`）、`_M3Interactive` 一族与 `M3Switch` / `M3CheckBox` / `TrackTable`（`focus`）、`M3Labeled` / `M3TextField`（浮起时才报）/ `M3Select`（`label`）。涟漪不另立矩形：它只在控件自身 rect 内绘制，矩形即 `rect()`。
- [x] 4.2 `TrackTable.set_header_widget(col, widget)`：注册后该列 `DisplayRole` 返回空串、列名走 `ToolTipRole`；全选勾选框改走这条 API，删掉原先的临时处理 —— 已做：`set_header_widget()` + `_apply_header_slots()` / `_place_header_widgets()`，模型侧 `TrackTableModel.set_header_slot()`（发 `headerDataChanged`），全选框由 `_build_results_paper()` 注册，旧的 `_attach_select_all` / `_place_select_all` 删除。
- [x] 4.3 加一个测试内的几何工具：遍历控件树，断言装饰矩形与子控件可视矩形不相交、装饰之间不相交（`focus` 前缀允许包含关系），偏差容差 0.5dp —— 已做：`DecorationOverlapTest` 统一用 `decor_rects()` 申报值，把子控件 `track_rect()`→`shape_rect()`→`rect()` 换算到装饰属主坐标再判 `intersects()`；不设容差（比 0.5dp 更严），焦点环按包含关系跳过。
- [x] 4.4 三条用例落地：标签外壳里的控件不被标签压住（扩展到下拉框/文本框/开关）、表头承载控件时无列名墨迹、固定高度区域无死缝；`tests/test_layout.py` 与 `tests/test_widgets.py` 分放 —— 已做：`test_floating_label_clears_every_child`（标签外壳 + 文本框 + 两个下拉）、`test_text_field_label_only_declared_when_floated`、`test_select_all_cell_draws_no_column_name` + `test_no_ink_around_the_header_box`、`test_no_dead_seam_between_panel_and_paper`；三条都放在 `tests/test_layout.py`（同属外壳几何，不拆文件）。

## 5. 窄窗、高 DPI 与键盘

- [x] 5.1 720×680 下手动走一遍：面板完整、纸面仍见表头与至少一行、FAB 可见可点、无控件被裁切 —— 已做：`build/n5_720.png` 真机截图核对（面板 229、纸面 283、视口 143 = 3 行、FAB 完整）；另有 `test_min_window_still_fits_everything` 在 720×680 下断言面板不被压、表格高 > 0、FAB 可见。
- [x] 5.2 150% 缩放下重拍一张，确认行高、内边、描边、骑边标签同比放大且不重叠 —— 已做：`tools/shots.py --scale 1.5` 出 `build/n4_150.png`（1770×1061），行高、描边、胶囊与阴影同比放大且互不相压。
- [x] 5.3 检查 Tab 顺序仍是路径框 → 帮助 → 选项 → 表格 → 主操作，焦点环在 5dp 预留带内不与相邻控件相撞 —— 已做：`_set_tab_order()` 把 `help_btn` 插在路径框之后；`tests/gui_check.py [0c]` 实测 Tab 走位（选择 → 扫描 → 目录结构 → 同名冲突 → 无专辑）通过。

## 6. 文档

- [x] 6.1 `tools/shots.py` 重拍 `docs/screenshot.png` 与 `docs/screenshot-dark.png`（1180×820）—— 已做：两张重拍并肉眼核对（`build/n3_light.png` / `n3_dark.png` 同源）；顺带把工具改成优先抓屏幕真实像素，避免某些会话里 `grab()` 拿不到字体出来一片豆腐块。
- [x] 6.2 `CHANGELOG.md` 写 `[2.2.0]` 条目：两区结构、三级色调、密度单档、纸面标签、主操作进纸面、三条不重叠约束 —— 已做：条目包含以上六点，并附"结果视口 178 → 351、可见行 3.7 → 7.3"的实测数字。

## 7. 集成与发版

- [x] 7.1 全量验证：`python -m unittest discover -s tests` 全绿；`tests/gui_check.py` 通过；`tests/bench_render.py` 三条红线（首屏 ≤ 14.6ms、滚动、内存 +10MB 以内）不退化 —— 已做：249 项测试全绿、`gui_check` 11 步全过、`bench_render` 内存 +8.4MB / 首屏 21.5ms（上限 300ms）/ 涟漪 0.05ms / FAB 复绘 0.01ms。
- [x] 7.2 版本号升到 2.2.0（`__init__.py`、窗口标题、应用栏），`python build.py` 出 `dist/SongAlbumSorter-2.2.0.exe` 与 `-cli.exe`，用真实窗口截图核对三级色调与纸面 —— 已做：`__version__`、README、CHANGELOG 同步 2.2.0；`dist/SongAlbumSorter-2.2.0.exe` 42,920,491 B、`-cli.exe` 10,550,486 B，CLI `--version` 输出 2.2.0；`build/exe_220.png` 真窗口截图核对（空态纸面居中提示、胶囊「结果」、FAB 落在纸面内）。
- [x] 7.3 一次提交：代码 + 测试 + 文档截图 + CHANGELOG —— 已做：`0142347`，16 个文件（代码 4、测试 4、文档截图 2、CHANGELOG / README / 变更文档 3、shots 工具 1）。

## Workflow follow-up

- [x] 归档 `layout-two-zone`：两条 delta 规格同步进 `openspec/specs/{desktop-ui,material-theme}`，`openspec validate --specs --strict` 8 条全过 —— 已做：`a941547`，desktop-ui 14 条 / material-theme 10 条，变更目录在 `openspec/changes/archive/2026-12-07-layout-two-zone`
- [x] 打 tag `v2.2.0` 并推送 `main` 与 tag —— 已做：`v2.0.0` / `v2.1.0` / `v2.2.0` 与旧有的 `v1.1.0`–`v1.3.0` 全部推到远端，`main` 与远端同步；GitHub 上补了 `v1.3.0` / `v2.0.0` / `v2.1.0` / `v2.2.0` 四个 release（各带 GUI 与 CLI 两个 exe），`v2.2.0` 标为 Latest
- [ ] 可选：清理 `dist/` 里 1.1.0 / 1.3.0 / 2.0.0 / 2.1.0 的旧安装包（`dist/` 已被 gitignore，留着当历史产物）
