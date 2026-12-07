# Design

## Context

Component layer is `song_sorter/m3widgets.py`（约 3000 行，CRLF）：所有 M3 控件都继承 `_M3Interactive`，自绘，颜色查 `self._palette[...]`。而 `_init_interaction()` 里把 `self._palette` 初始化成 `qtheme.PALETTES[qtheme.THEME_LIGHT]`——一个写死的浅色默认值。

唯一的补刷路径在 `qgui.MainWindow.apply_theme()`：设应用样式表 → 设表格调色板 → `for widget in self.findChildren(QWidget): setter = getattr(widget, "set_palette", None)`，再单独补四个输入类控件。

由此漏掉两类控件：

1. **应用主题时还没有父控件的**。`_build_settings_panel()` 里 `M3Labeled("目录结构", M3SegmentedButton(...))`、`M3Labeled("移动歌词", M3Switch(...))` 只创建不挂接；真正 `addWidget` 发生在 `_set_density()` → `_relayout_options()`，而 `__init__` 里的顺序是 `_build_shell()` → `_apply_config()` → `apply_theme()` → `_set_density()`。主题跑完，这些控件才成为子孙。
2. **独立顶层窗口里的**。`RecordsDialog` 是 `QDialog(frameless)` 顶层窗口，`findChildren` 永远够不到；它自己建 `M3Button`（撤销/关闭）与 `M3DialogHost` 时也没把调色板传下去，而 `RecordsDialog.set_palette()` 只刷新左侧列表的委托。

实测证据（截图 `#dce2f9` 选中段填充 / `#151b2c` 选中段文字 / `#1b1b1f` 未选中段文字 / `#757780` 整组描边 = 浅色板的 `secondary_container` / `on_secondary_container` / `on_surface` / `outline`），而同一份深色板对应值是 `#404659` / `#dce2f9` / `#e4e2e6` / `#8f9099`。未选中段文字 `#1b1b1f` 落在 `#1b1b1f` 的容器上，对比度 1.0。

`addendum` 期间已排除的假设：应用样式表并没有"停留在浅色"——`m3widgets.stylesheet()` 两套主题都是 5755 字节但十六进制完全不同（浅色含 `#efedf1`，深色含 `#1d1f23`），之前那条"QSS 过期"是拿深色 `on_surface` 去查浅色样式表导致的误判。

约束：CRLF 不能破坏；`M3IconButton.__init__` 必须先设 `_icon_size` 再 `super().__init__()`；离屏环境下不能依赖 `hasFocus()`；性能红线是首帧 ≤300 ms、常驻内存 ≤ +10 MB。

## Goals / Non-Goals

**Goals:**

- 让"当前主题"成为组件层能自己查到的事实，而不是靠"父链遍历 + 调用顺序"这种隐式约定。
- 覆盖四种情形：冷启动即深色、运行中切换、切换之后才创建的控件、独立顶层窗口里的控件。
- 给对比度一个可执行的判定方式，避免"两个角色碰巧同色"再次发生。
- 不改变现有视觉、不改变持久化格式、不引入依赖。

**Non-Goals:**

- 不重做调色板，不改任何角色的色值（除非对比度断言暴露了真正不达标的组合，那另记）。
- 不改组件的自绘实现与动画预算。
- 不引入 Qt 的 `QPalette` 机制（这套 UI 是自绘的，走的是自己的 token 表）。
- 不在本次补 UI 细节（如把记录窗口做成完全新的布局）。

## Decisions

### D1 「当前主题」做成 `qtheme` 的单点状态

新增 `qtheme.set_current(theme)` / `qtheme.current()`，模块级保存，缺省浅色；`_M3Interactive._init_interaction()` 改成 `self._palette = qtheme.palette(qtheme.current())`。

替代方案：给每个控件构造函数加 `palette` 参数——要改上百处调用点，且漏一个就回到今天的问题；或者继续保持写死浅色、只把 `apply_theme` 挪到 `_set_density` 之后——只修好冷启动那一条，后建控件和记录窗口照样坏。

### D2 切换靠存活实例登记，不靠父子链

`_M3Interactive` 初始化时把自己加入模块级 `weakref.WeakSet`；`apply_theme()` 变成"设当前主题 → 遍历登记表逐个 `set_palette`"，不再调 `findChildren`。

替代方案：`QApplication.allWidgets()` 过滤——同样会漏掉未挂接的控件，还会顺带刷到工具提示、系统菜单这类不该统一着色的对象。父子链遍历就是现在这个实现，问题已经证明了。

遍历时必须容忍已销毁的 C++ 对象：PySide6 里对已释放的包装对象调用方法会抛 `RuntimeError`，遍历时捕获并 `discard`，避免主题切换踩到"已关闭的对话框残骸"。

登记表只用于主题切换，不影响绘制；`n` 在两百量级，一次 `set_palette` 循环无感。

### D3 记录窗口：显式传参 + 自己内部传播

`RecordsDialog.__init__` 现在靠 `getattr(app, "palette", qtheme.palette(THEME_LIGHT))` 取色——这里的 `app` 其实是 `MainWindow` 实例，是个很隐蔽的依赖。改为 `palette: dict | None = None`，缺省 `qtheme.palette(qtheme.current())`；建 `undo_btn` / `close_btn` / `M3DialogHost` 时立即传入；`set_palette()` 补齐对自身按钮与宿主的传播。

注意它同时被 D2 覆盖（内部按钮都在登记表里），两条路都通，互为兜底。

### D4 `apply_theme` 变成幂等且顺序无关

改造后 `apply_theme(name)` 只做四件事：设当前主题 → 刷样式表 → 刷登记表 → 同步主题按钮与应用图标。它可以在 `__init__` 的任何位置调用，重复调用也不产生副作用。这顺便让"点一下主题按钮就好了"这个用户行为不再必要。

### D5 对比度用 WCAG 相对亮度算，写成可断言的函数

新增 `qtheme.contrast_ratio(fg_hex, bg_hex)`，标准公式：先按 sRGB 反伽马求相对亮度，再 `(L1+0.05)/(L2+0.05)`。测试里对常用"文字角色 × 容器角色"组合跑一遍，正文 ≥4.5、次要 ≥3.0。

这样 spec 里那条要求就有了可执行判定，而不是"看着挺清楚"。

### D6 测试怎么锁住这次的两个回归

- `tests/test_theme.py`：把当前主题设成深色后再构造窗口（或用真实 config 的深色路径），断言 `structure_box._palette["surface"]` 等于深色板 `surface`，以及每个 `_M3Segment`、`M3Switch` 都是深色板。这是复现用户截图的最直接断言。
- `tests/test_widgets.py`：切到深色之后再新建一个 `M3Button`/`M3SegmentedButton`，断言它一创建就是深色板。
- 每条用例的 `tearDown` 把 `qtheme` 的当前主题复位成浅色，避免用例间互相污染。

## Risks / Trade-offs

- **[全局状态在测试间泄漏]** → 每个相关用例 `tearDown` 复位；`set_current` 里做一次 `PALETTES` 合法性校验，非法值回落浅色。
- **[遍历到已销毁对象抛 `RuntimeError`]** → 捕获并 `discard`；关闭记录窗口后立刻切换主题这条路径要专门验证一次。
- **[登记表让控件永生]** → 用 `weakref.WeakSet`，Qt 对象销毁后自动出表；不做强引用登记。
- **[对比度断言暴露既有不达标组合]** → 先把组合清单跑一遍输出实测值，不达标的列成任务单独处理，不在本变更里顺手改配色，避免视觉漂移。
- **[CRLF 文件被改写]** → `m3widgets.py` 保持 CRLF，编辑后用 `file` / 字节检查确认换行符未变。

## Migration Plan

1. `qtheme`：加 `current()` / `set_current()` / `contrast_ratio()`。
2. `m3widgets`：`_init_interaction()` 读当前主题 + 登记表；`apply_theme` 侧的遍历搬到 `qgui`。
3. `qgui`：`apply_theme` 改写；顺手删掉那条针对四个输入控件的补丁（登记表已覆盖）。
4. `qrecords`：显式 `palette` 参数 + 内部传播。
5. 测试与回归：冷启动即深色、切换、后建控件、关闭记录窗口后再切换。
6. 回滚策略：单个提交，`git revert` 即可；没有数据迁移，也没有产物格式变化。
