# Design

## Context

动机与范围见 proposal.md。落地前确认过的事实：

- 主题偏好只存在于 `config.json` 的 `theme`（`light|dark`），启动时在 `MainWindow.__init__` 里直接 `qtheme.set_current(...)`（`qgui.py:197-205`）；没有任何 `QStyleHints` 读取。
- `M3DialogHost._run()`（`m3widgets.py:2856-2876`）显示宿主与卡片后进入嵌套事件循环，结束时只 `hide()`；探针确认关闭后焦点停在已隐藏的确认按钮（`isVisible=False`）。
- 对话框与提示条没有进场/退场动画；主题淡入 200ms 但没有显式缓动曲线（`qgui.py:576-592`）。
- 焦点环在 `focusInEvent` 里无条件置位（`m3widgets.py:1076-1080`），鼠标点击也会留环；表格用 `FocusRingOverlay` 同样只看 `_focused`。
- 结果表无 `contextMenuEvent`、模型无 `ToolTipRole`；Qt 默认 tooltip 唤醒延迟实测 700ms。
- QSS 里圆角、标题字重与对话框阴影是字面量（`m3widgets.py:238-364`），改令牌不会同步。
- 指南要求对话框标题使用 `headline-small` 24/400；当前用 `title-large` 22/500。
- 主题切换按钮、记录窗口、`apply_palette_everywhere` 的强引用登记表都可以复用，不需要新机制。

## Goals / Non-Goals

**Goals:**

- 主题偏好有明确三态，系统配色变化时自动跟随，且旧配置仍按原样工作。
- 键盘用户关闭任何应用内确认对话框后，焦点回到触发点。
- 对话框、提示条、主题的过渡时长/缓动可被测试，且减少动画时全部跳到终态。
- 结果表的省略文本、tooltip 节奏与右键操作补齐桌面习惯。
- 改 `qtheme` 的圆角/字阶/阴影后，QSS 生成的样式同步变化。

**Non-Goals:**

- 系统字体缩放的完整适配（需要重排所有固定高度控件，另立变更）。
- 修改列表行高 48、分段按钮 32、应用栏 56、换行断点 1000（理由见 D8）。
- 导航形态（Rail/Drawer）、信息架构、图标品牌色、打包与发版流程。

## Decisions

### D1. 主题偏好 = `system | light | dark`，默认 system

- `config.json` 的 `theme` 缺省或未知 → `system`；已有 `light`/`dark` 原样保留，不迁移文件。
- 解析集中在 `qgui.resolve_theme(pref) -> (effective, pref)`：`system` 时读 `QGuiApplication.styleHints().colorScheme()`，`Dark → dark`，其余（含 `Unknown`）→ `light`。把解析做成纯函数并接受 `scheme` 参数，便于测试注入，不依赖真实系统设置。
- 启动时先解析再 `qtheme.set_current(effective)`；构造完窗口后连接 `styleHints().colorSchemeChanged`，仅在 `pref == system` 时重新解析并 `apply_theme`（不写配置）。
- 主题按钮沿用现有单按钮：显示当前生效主题的反向目标；点击时把 `pref` 写成相反值（退出跟随）。「更多」菜单加一个 checkable 的「跟随系统主题」，选中即 `pref=system`，并按当前系统配色刷新。
- 兼容：旧版本读到 `"system"` 会按未知值回落浅色，可接受；这是只向前扩展。

替代方案：三态循环按钮。更省菜单，但"下一次点击会到哪一态"无法用单图标表达，违反现有"状态可辨"要求，故不采用。

### D2. 焦点可见性按来源判断，对话框关闭时归还

- `_M3Interactive` 记录 `_focus_reason`；`focusInEvent` 在 reason 为 `MouseFocusReason`、`ActiveWindowFocusReason`、`PopupFocusReason` 时不显示环，其余（Tab / Backtab / Shortcut / Other）显示。表格的 `FocusRingOverlay` 用同样的规则。
- 程序化 `setFocus()` 的默认 reason 是 `Other`，现有依赖"设焦点即出环"的测试不受影响；只有鼠标点击路径会改变。
- `M3DialogHost._run()` 在 `show()` 前保存 `trigger = QApplication.focusWidget()` 与 `keyboard = getattr(trigger, "_focus_ring_visible", False)`；`finally` 在退场动画与 `hide()` 之后恢复：控件仍存活且可见 → `setFocus(TabFocusReason if keyboard else MouseFocusReason)`；否则 `parent.setFocus()`。
- 记录窗口是独立顶层窗口，关闭时由系统把焦点交回主窗口，本轮不改它。

替代方案：在 `_finish()` 恢复焦点。会让焦点在退场动画期间落回被遮罩的控件，视觉上环先出现又被遮住，故放在 `finally`。

### D3. 动效：对话框/提示条补进出，统一受"减少动画"控制

- 新增 token `DURATION["dialog"] = 250`；结构过渡上限 300ms，其余不动（ripple 240ms）。
- 对话框：给宿主挂 `QGraphicsOpacityEffect`，打开时 0 → 1（250ms，强调曲线），`finally` 里 1 → 0（200ms）后用局部 `QEventLoop` 等待动画结束，再隐藏、恢复焦点、返回结果。`_closing` 标志防止退出期间重复 `_finish`；退出期间遮罩仍拦截输入。
- 提示条：同样的 opacity effect，`show_message` 200ms 淡入；`dismiss` 200ms 淡出后再 `hide()`；新提示替换时先停掉旧动画。
- 主题淡入：保留窗口透明度 200ms，补 `setEasingCurve` 的强调曲线。
- 新增 `m3widgets.motion_enabled()`：读 `QApplication.instance().isEffectEnabled(Qt.UI_AnimateCombo)`（现有主题切换用的同一判断）；为 False 时对话框/提示条直接显示或隐藏，涟漪不启动，开关直接置位。
- 结构过渡互斥不引入调度器：对话框是模态的，主题按钮在对话框打开时不可点；提示条与主题淡入仅可能短暂重叠，两者分别作用于局部与整窗透明度，不共享属性。

风险：`QGraphicsOpacityEffect` 会把子树先渲染到离屏位图，卡片自带的 `QGraphicsDropShadowEffect` 会一起被合成，视觉上仍是同一张图；测试需覆盖"动画期间不崩溃、退出后 `is_open()` 为 False"。

### D4. tooltip 延迟用 QProxyStyle，单元格全文用 ToolTipRole

- 新 `M3Style(QProxyStyle)`，只覆写 `styleHint`：`SH_ToolTip_WakeUpDelay → 400`，其余交给基类。`run_gui` 在创建窗口前 `QApplication.setStyle(M3Style("Fusion"))`，避免影响已有 Fusion 外观。
- 表格模型在 `data(..., Qt.ToolTipRole)` 返回该列完整可见文本（文件名/歌手/专辑/目标/说明）；首列勾选框与空值返回 `None`。目标列返回相对路径全文，与显示一致。
- 表头列名的 tooltip 已有，不重复处理。

替代方案：全局事件过滤 + `QToolTip.showText`。要自己处理进入/离开、重复 tooltip 与屏幕边界，代码量更大且易与原生 tooltip 打架，QProxyStyle 是 Qt 提供的正路。

### D5. 右键菜单在表格内组装，动作交给主窗口执行

- `TrackTable` 新增 `context_action = Signal(str, int)`；`contextMenuEvent` 与 `Shift+F10`/菜单键都走 `_open_row_menu(index)`：先 `setCurrentIndex` 选中该行，再用 `M3Menu` 在行旁弹出。
- 菜单项：`toggle`（勾选/取消）、`copy_name`、`copy_path`、`open_folder`、`copy_target`（目标为空时禁用）。
- 剪贴板、`os.startfile`、失败提示留在 `qgui` 的槽里（复用 `_reveal` 与 `show_banner`），组件层不碰文件系统。
- 键盘触发时菜单锚在当前单元格 `visualRect` 的中心；没有当前行则用第一行或忽略。
- 菜单用现有 `M3Menu`（QMenu + M3 样式），不是系统原生菜单。

### D6. 对话框标题改用 headline-small

- 把 `headline_small`（24/32/400）加入 `INTERFACE_TYPE`，QSS 生成 `QLabel#headlineSmall`，字号与字重都来自 `TYPE_SCALE`，不再在 QSS 里写 500。
- `M3DialogHost.title_label` 的 objectName 从 `titleLarge` 改为 `headlineSmall`；现有标题相关测试同步更新。
- 应用栏标题仍是 `title-large` 22，不受影响。

### D7. QSS 数值从令牌生成

- `_QSS_NUMBERS` 增加由 `COMPONENT_SHAPE`/`TYPE_SCALE` 计算出的圆角与字重：卡片/菜单 12、菜单项 8、对话框 28、提示条/tooltip 4；标题字重取 `title_large` 的 400、对话框取 `headline_small` 的 400。`full` 形状在 QSS 里用 9999px。
- 对话框阴影颜色改取 `palette["shadow"]` 再设 alpha，不再写 `QColor(0,0,0,96)`。
- 新增单测：临时改 `qtheme.SHAPES["card"] = 16` 后调用 `stylesheet()`，断言生成串里出现 16px 且不再有旧的 12px 卡片规则；改 `TYPE_SCALE` 的字重同理。
- 布局里 `8/16` 的边距本来就是网格值，是否换成 `GRID[i]` 只影响可读性，不在本轮扩大。

### D8. 与指南保留的差异（本次不改）

| 项 | 现状 | 理由 |
|---|---|---|
| 列表行高 | 48dp | M3 数据表一行 48–52dp；指南的 32–40 是通用列表建议，本项目是数据表且已通过布局测试 |
| 分段按钮 | 32dp | 56dp 标签外壳里留给控件只有 32dp，加到 35/40 会压住浮动标签；现有 `material-theme` 规格已固定 32 |
| 应用栏 | 56dp | 64 × 0.875，符合指南 1.3 的桌面密度区间 |
| 换行断点 | 1000dp | 这是选项行换行点，不是导航尺寸类；本应用没有导航，改成 840 会在一行放不下，改成 1200 会让默认 1180 窗口变两行 |
| 系统字体缩放 | 未支持 | 需要把所有固定高度改成随字号增长，属于布局重构；另立变更 |
| 图标品牌色 | `ICON_*` hex | 品牌资产，不是界面语义色 |

## Risks / Trade-offs

- **系统配色信号不可用**（部分平台返回 `Unknown`）→ 解析回落浅色；测试注入 scheme，不依赖运行环境。
- **透明效果 + 阴影合成**可能带来一帧闪烁 → 只在打开/关闭期间挂 effect，结束后移除；截图与 gui_check 复核。
- **退出动画延长 `ask()` 返回时间** 200ms → 只影响关闭路径；减少动画时立即返回。
- **QProxyStyle 全局替换**可能改变平台细节 → 继承当前样式（Fusion），只改 tooltip 延迟；无该样式时回退 `QProxyStyle()`。
- **右键菜单动作与行状态竞争**（菜单打开期间重新扫描）→ 菜单构建时解析当前行；执行时若索引越界则忽略并给提示。
- **焦点归还目标已销毁** → 归还失败时回落到父窗口，不抛异常。
- **QSS 令牌化触碰像素断言** → 先改生成逻辑，再更新 `test_theme`/`test_layout` 的期望值，最后跑完整门禁。

## Migration Plan

1. 先落 `qtheme` 的 token/主题解析纯函数与 QSS 生成（可单测，不动 UI）；
2. 接 `MainWindow` 的系统监听、菜单项与按钮语义；
3. 落焦点来源与对话框归还；
4. 落对话框/提示条动画与减少动画；
5. 落 tooltip、单元格提示与右键菜单；
6. 更新测试、`gui_check`、CHANGELOG，跑 `tools/verify.py --full`；
7. 回滚：各项相互独立，可单独 revert；`theme: "system"` 在旧版本会回落浅色，不会崩溃。
