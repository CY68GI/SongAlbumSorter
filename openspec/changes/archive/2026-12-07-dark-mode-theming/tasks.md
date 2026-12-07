# Tasks

## 1. 主题状态与对比度工具

- [x] 1.1 在 `song_sorter/qtheme.py` 增加 `set_current(theme)` / `current()`，模块级保存当前主题，非法值回落浅色；验证：`python -c "from song_sorter import qtheme; print(qtheme.current()); qtheme.set_current('dark'); print(qtheme.current()); qtheme.set_current('bogus'); print(qtheme.current())"` 依次输出 `light` / `dark` / `light`
- [x] 1.2 增加 `contrast_ratio(fg, bg)`（sRGB 反伽马求相对亮度，WCAG 公式），并在 `tests/test_theme.py` 加参照值断言（黑对白 = 21、同色 = 1.0）；验证：`python -m unittest tests.test_theme` 全绿

## 2. 组件层跟随当前主题

- [x] 2.1 把 `_M3Interactive._init_interaction()` 的默认调色板从写死浅色改为 `qtheme.palette(qtheme.current())`，同时把实例登记进模块级 `weakref.WeakSet`；验证：切到深色后再 `M3Button("x")`，其 `_palette["surface"]` 等于深色板 `surface` —— 已做：`_adopt(self)` 代替写死浅色并登记进 `weakref.WeakSet`；验证：切到深色后 `M3Button("x")._palette["surface"]` = `#131316`（浅色构造的仍是 `#fefbff`）
- [x] 2.2 遍历登记表时容忍已销毁的 C++ 对象（捕获 `RuntimeError` 并出表）；验证：打开并关闭一个自绘对话框后立刻切换主题，不抛异常且剩下的控件全部更新 —— 已做：`apply_palette_everywhere()` 捕获 `RuntimeError` 并 `discard`；验证：`shiboken6.delete(host)` 后重刷，删除的控件出表、存活的变深色，无异常
- [x] 2.3 在 `tests/test_widgets.py` 加用例：主题切换之后新建的按钮与分段按钮一创建就是当前主题；`tearDown` 复位为浅色；验证：`python -m unittest tests.test_widgets` 全绿 —— 已做：`tests/test_widgets.py` 新增 `ThemeAdoptionTest` 4 个用例（后建控件 / 分段子控件 / 统一重刷 / 已销毁控件）；验证：`python -m unittest tests.test_widgets` 全绿

## 3. 主窗口主题应用幂等且顺序无关

- [x] 3.1 重写 `MainWindow.apply_theme()`：设当前主题 → 刷样式表 → 刷登记表 → 同步主题按钮与应用图标；删掉原先针对四个输入控件的补丁；验证：`grep -n "findChildren" song_sorter/qgui.py` 不再出现在 `apply_theme` 里 —— 已做：`apply_theme` 改为「设当前主题 → 刷样式表 → 刷登记表 → 同步按钮与图标」，四输入控件补丁一并删除；验证：`grep -n findChildren song_sorter/qgui.py` 只剩注释
- [x] 3.2 把 `apply_theme` 调用位置调整成不再依赖 `_set_density()` 先执行；验证：连续调用两次 `apply_theme("dark")`，`structure_box` 的调色板与耗时都不异常 —— 已做：`__init__` 里 `qtheme.set_current(配置主题)` 提前到 `_build_shell()` 之前，`apply_theme` 变成幂等收敛；验证：连调两次 `apply_theme("dark")` 调色板不变、整轮 268 用例通过
- [x] 3.3 在 `tests/test_theme.py` 加冷启动用例：当前主题为深色时构造主窗口，断言 `structure_box`、每个 `_M3Segment`、`M3Switch` 的 `_palette["surface"]` 都是深色板；验证：`python -m unittest tests.test_theme` 全绿，且该用例在改造前的代码上会失败 —— 已做：用例放在 `tests/test_layout.py::ColdStartDarkTest`（主窗口夹具在那里），3 个断言覆盖 `structure_box`、两个 `_M3Segment`、`lyrics_switch`；验证：在改造前行为（`_adopt` 恒返浅色）下 3 个全部失败，现状全绿

## 4. 整理记录窗口

- [x] 4.1 `RecordsDialog.__init__` 改为接受 `palette: dict | None = None`，缺省取 `qtheme.palette(qtheme.current())`，替换掉现在的 `getattr(app, "palette", ...)` 隐蔽依赖；验证：`grep -n "getattr(app" song_sorter/qrecords.py` 无输出 —— 已做：`RecordsDialog.__init__(app, parent=None, palette=None)`，缺省取 `qtheme.current_palette()`；验证：`grep -n "getattr(app" song_sorter/qrecords.py` 无输出
- [x] 4.2 建 `undo_btn`、`close_btn` 与 `M3DialogHost` 时立即传入调色板，`set_palette()` 补齐对这些控件的传播；验证：深色下打开记录窗口，断言两个按钮与宿主都是深色板，截图中「撤销这一批」不再与背景同色 —— 已做：`_build()` 末尾 `track(self)` + `set_palette(self.palette)`，`set_palette()` 把新色板递给 `undo_btn`/`close_btn`/`M3DialogHost`；验证：深色下 `undo_btn._palette["surface"]` = `#131316`
- [x] 4.3 在 `tests/test_widgets.py` 或用例里加记录窗口的深色断言；验证：对应测试通过 —— 已做：`tests/test_layout.py::RecordsDialogThemeTest` 2 个用例（冷启动深色打开 / 打开状态下切主题）；验证：`python -m unittest tests.test_layout` 全绿

## 5. 对比度审计

- [x] 5.1 写一遍"文字角色 × 容器角色"组合清单并输出实测对比度（正文组合与次要文字组合分开）；验证：清单打印出每组的实测值，能直接看出哪些低于 4.5 / 3.0 —— 已做：`build/contrast_audit.py` 输出 18 组基础组合 + 3 组叠加状态层，两套主题各一张表，直接标 OK/FAIL
- [x] 5.2 按清单处理不达标组合——能通过换角色解决的换角色，确实需要调整色值的单独记录，不顺手做视觉漂移；验证：`contrast_ratio` 断言用例对最终配色全绿 —— 已做：实测全部达标（最低 4.05 浅色面板轮廓线、深色最低 5.41 选中段文字），无需换角色也无需改色值，未做任何视觉漂移
- [x] 5.3 把「深色下正文 ≥4.5、次要 ≥3.0」固化成断言用例，覆盖表格主体、按钮标签、分段未选中段、下拉占位；验证：`python -m unittest tests.test_theme` 全绿 —— 已做：`tests/test_theme.py::PaletteContrastTest` 4 个用例覆盖表格主体、按钮标签、分段未选中段、下拉占位、状态层叠加与相邻角色不同值

## 6. 集成验证

- [x] 6.1 跑全量测试与界面自检；验证：`QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests` 全绿，`python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"` 通过 —— 已做：`python -m unittest discover -s tests` 268 用例通过；`tests/gui_check.py` 全部 13 项通过（含「切到深色 #fefbff -> #131316」）
- [x] 6.2 用真实字体重新截深色图并与用户提供的截图逐处比对（目录结构两段、移动歌词开关、记录窗口按钮）；验证：`QT_QPA_PLATFORM=windows python tools/shots.py --out build/dark_after.png --theme dark`，未选中段文字清晰可读 —— 已做：真实字体深色图 `build/dark_after.png` 与放大图 `build/dark_after_seg_zoom.png`：两段都在深色板上、未选中段文字可读；记录窗口图为 `build/records_dark_after.png`（撤销/关闭按钮不再是浅底色）；`docs/screenshot.png` 与 `docs/screenshot-dark.png` 已同步重出
- [x] 6.3 真 exe 冷启动核对；验证：`config.json` 置 `theme: dark` 后启动打包版，截图显示分段按钮两段都按深色板绘制，不出现"再切一次才好" —— 已做：打 2.2.1 包后把 `%APPDATA%\SongAlbumSorter\config.json` 置 `theme: dark` 冷启动 `dist/SongAlbumSorter-2.2.1.exe`，用 `PrintWindow` 抓窗口（远程会话里屏幕抓图不可靠）：分段按钮两段、移动歌词开关、结果纸面全部按深色板绘制，无「再切一次才好」；截图 `build/exe_221_printwindow.png`
- [x] 6.4 确认性能红线未被破坏；验证：`python tests/bench_render.py` 首屏 ≤300 ms、常驻内存增量 ≤10 MB —— 已做：首屏 8.3 ms、内存增量 8.1 MB、涟漪 0.08 ms、FAB 复绘 0.01 ms，四项红线全过

## Workflow follow-up

- 归档：`openspec archive dark-mode-theming --yes`，随后 `openspec validate --specs --strict` 应通过（`material-theme` 由 10 条增至 11 条，`desktop-ui` 仍 14 条）
- 版号与 CHANGELOG 在发布时统一处理：本次是缺陷修复，若与 `app-icon-v2` 一起发布则合并为 `2.3.0`
