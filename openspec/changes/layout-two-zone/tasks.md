# Tasks

## 1. 令牌与主题

- [ ] 1.1 `qtheme.py` 增加单档密度令牌 `DENSITY = {"pad": 16, "gap": 12, "section": 24}`，标注它取代原先 24/16 与 16/12 两档；`PADDING_WIDE` / `PADDING_NARROW` 一并删除或改为指向 `DENSITY`
- [ ] 1.2 `METRICS["app_bar"]` 由 64 改为 56，并检查自绘应用栏的内容内边仍取 16dp
- [ ] 1.3 在 `PALETTES` 上方写明三级色调职责：chrome（应用栏/底栏/窗口底）= `surface_container`、面板 = `surface_container_low`、纸面 = `surface_container_lowest`；补一句方向约定（浅色越重要越亮、深色越重要越暗），避免以后在深色下把纸面调亮
- [ ] 1.4 `tests/test_theme.py` 跟着改：`app_bar == 56`、`DENSITY` 三项数值、`surface_container` 作为 chrome 的存在性

## 2. 设置面板

- [ ] 2.1 用一张设置面板替换目录卡与选项卡：路径行（56dp 标签外壳）+ 8dp + 1dp `outline_variant` 分隔 + 8dp + 选项区，面板内边 16dp、圆角 `medium`、底色 `surface_container_low`
- [ ] 2.2 路径框右侧放帮助图标（20dp `help`，48dp 触摸目标），悬停或点击用 `M3Menu` 弹出说明浮层；删掉原来常驻的说明行
- [ ] 2.3 选项按「整理规则」（目录结构、同名冲突、无专辑标签）与「批次与歌词」（每批数量、移动歌词）分两组，组内 12dp、组间 24dp；宽窗排成一行，窄于 900 时改为两行且不改变内边距
- [ ] 2.4 删除 `_fit_top_scroll` 与它依赖的 `sizeHint` 求和，面板改为按内容定高；同时清掉那条 15dp 死缝
- [ ] 2.5 改写 `tests/test_layout.py` 的选项行对齐用例（控件位置从"三张卡"改为"一张面板"），并补一条：面板高度 == 内容高度之和（无死缝）

## 3. 结果纸面

- [ ] 3.1 结果区改成纸面容器：底色 `surface_container_lowest`、1dp `outline_variant` 描边、`medium` 圆角，内部只放表头与视口
- [ ] 3.2 「结果 · N 首」改成骑在纸面上沿的 `label-medium` 胶囊（20dp 高、chrome 底色、左右各让开 12dp 描边），取消原 48dp 标题行；胶囊矩形并入装饰申报
- [ ] 3.3 主操作搬进纸面：FAB 定位到纸面右下角内 16dp，视口高度 = 纸面 − 表头 − 80dp 让位带；删除窗口级 `FAB_CLEARANCE` 空白
- [ ] 3.4 0 行空态与"结果很少"两种情况：纸面仍铺满剩余高度，空态文字居中，不出现窗口底色横带
- [ ] 3.5 测试：三级底色阶梯（chrome/面板/纸面）、纸面矩形占满剩余高度、FAB 完整落在纸面内、视口不越过让位带

## 4. 不重叠不变量

- [ ] 4.1 所有自绘控件实现 `decor_rects() -> dict[str, QRectF]`：浮动标签、描边、焦点环（命名以 `focus` 开头）、骑边标签、涟漪区域
- [ ] 4.2 `TrackTable.set_header_widget(col, widget)`：注册后该列 `DisplayRole` 返回空串、列名走 `ToolTipRole`；全选勾选框改走这条 API，删掉原先的临时处理
- [ ] 4.3 加一个测试内的几何工具：遍历控件树，断言装饰矩形与子控件可视矩形不相交、装饰之间不相交（`focus` 前缀允许包含关系），偏差容差 0.5dp
- [ ] 4.4 三条用例落地：标签外壳里的控件不被标签压住（扩展到下拉框/文本框/开关）、表头承载控件时无列名墨迹、固定高度区域无死缝；`tests/test_layout.py` 与 `tests/test_widgets.py` 分放

## 5. 窄窗、高 DPI 与键盘

- [ ] 5.1 720×560 下手动走一遍：面板完整、纸面仍见表头与至少一行、FAB 可见可点、无控件被裁切
- [ ] 5.2 150% 缩放下重拍一张，确认行高、内边、描边、骑边标签同比放大且不重叠
- [ ] 5.3 检查 Tab 顺序仍是路径框 → 帮助 → 选项 → 表格 → 主操作，焦点环在 5dp 预留带内不与相邻控件相撞

## 6. 文档

- [ ] 6.1 `tools/shots.py` 重拍 `docs/screenshot.png` 与 `docs/screenshot-dark.png`（1180×820）
- [ ] 6.2 `CHANGELOG.md` 写 `[2.2.0]` 条目：两区结构、三级色调、密度单档、纸面标签、主操作进纸面、三条不重叠约束

## 7. 集成与发版

- [ ] 7.1 全量验证：`python -m unittest discover -s tests` 全绿；`tests/gui_check.py` 通过；`tests/bench_render.py` 三条红线（首屏 ≤ 14.6ms、滚动、内存 +10MB 以内）不退化
- [ ] 7.2 版本号升到 2.2.0（`__init__.py`、窗口标题、应用栏），`python build.py` 出 `dist/SongAlbumSorter-2.2.0.exe` 与 `-cli.exe`，用真实窗口截图核对三级色调与纸面
- [ ] 7.3 一次提交：代码 + 测试 + 文档截图 + CHANGELOG

## Workflow follow-up

- 归档 `layout-two-zone`：两条 delta 规格同步进 `openspec/specs/{desktop-ui,material-theme}`，`openspec validate --specs --strict` 8 条全过
- 打 tag `v2.2.0` 并推送 `main` 与 tag
- 可选：清理 `dist/` 里 1.1.0 / 1.3.0 / 2.0.0 / 2.1.0 的旧安装包
