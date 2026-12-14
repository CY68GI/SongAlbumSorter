# Tasks

## 1. 主题跟随系统

- [x] 1.1 在 `qgui` 增加纯函数主题解析：偏好 `system|light|dark`，`system` 时按传入的 `scheme` 选 `light`/`dark`，`Unknown` 回落 `light`；`_load_config` 把缺失或非法值按 `system` 处理，`_save_config` 写回原值。验证：新增单测覆盖 `system+Dark`、`system+Light`、`system+Unknown`、显式 `dark`，以及旧配置无 `theme` 字段时得到 `system`。
- [x] 1.2 接入启动与运行时：`MainWindow` 启动用解析结果设主题；创建窗口后连接 `QGuiApplication.styleHints().colorSchemeChanged`，仅在 `system` 时重新解析并 `apply_theme`。主题按钮在 `system` 下按生效主题显示，点击写入明确相反值；「更多」菜单新增可勾选的「跟随系统主题」，选中后立即对齐系统配色。验证：离屏探针注入假 scheme，模拟启动深色、切换、系统变化、再回菜单跟随，配置字段与图标提示逐一正确。
- [x] 1.3 兼容与回归：旧版本读取 `"system"` 时回落浅色不崩溃；`test_theme` 增补主题解析与持久化断言。验证：`python -m unittest tests.test_theme tests.test_widgets -v` 通过。

## 2. 焦点来源与归还

- [x] 2.1 自绘控件与表格的焦点环只在键盘来源显示：`focusInEvent` 记录 reason，`MouseFocusReason`、`ActiveWindowFocusReason`、`PopupFocusReason` 不画环；Tab/Backtab/Shortcut/Other 照常。验证：离屏探针鼠标点击按钮后 `focus_ring_visible()` 为 False，按 Tab 后下一个控件为 True。
- [x] 2.2 `M3DialogHost._run()` 在显示前保存触发控件与键盘焦点状态，`finally` 在退场与隐藏后归还焦点；目标不可用时回落到父窗口。验证：离屏探针从按钮打开对话框并按 Esc 关闭，`QApplication.focusWidget()` 回到原按钮而非已隐藏的对话框按钮。
- [x] 2.3 更新受影响的组件测试，并补一条"关闭对话框后焦点归还"的回归用例。验证：`python -m unittest tests.test_widgets -v` 全绿，新用例在去掉归还逻辑时变红。

## 3. 动效与减少动画

- [x] 3.1 `qtheme.DURATION` 增加 `dialog: 250`；主题淡入补强调曲线缓动。验证：`test_theme` 断言 token 存在，切换主题动画的 `easingCurve().type()` 不再是 Linear。
- [x] 3.2 对话框进出场：宿主挂透明度效果，打开 0→1 250ms，关闭 1→0 200ms 后再隐藏并归还焦点；`_closing` 防止重复结束；减少动画时直接显示/隐藏。验证：离屏计时断言打开耗时在 200–450ms 之间、关闭不是瞬时的；关闭后 `is_open()` 为 False 且焦点已归还。
- [x] 3.3 提示条进出：`show_message` 200ms 淡入，`dismiss` 200ms 淡出后隐藏，新提示打断旧动画；减少动画时直接切换。验证：`tests/gui_check.py` 的提示条用例通过，新增单测断言动画对象在超时前结束、文本替换不叠加。
- [x] 3.4 减少动画覆盖涟漪与开关：新增 `motion_enabled()`，涟漪在关闭时不启动，开关直接置位。验证：单测在 `UI_AnimateCombo` 关闭时断言无动画对象、开关位置立即到终点。
- [x] 3.5 全量动效回归：主题淡入期间按钮涟漪、滚动 1000 行、对话框连开两次均不崩溃、不叠加。验证：`python -m unittest tests.test_widgets tests.test_layout -v` 通过。

## 4. 桌面提示与右键

- [x] 4.1 新增 `QProxyStyle` 子类，重写 `SH_ToolTip_WakeUpDelay` 为 400ms，其余委托基类；`run_gui` 与 GUI 自检启动时安装。验证：单测断言 `styleHint` 返回 400；真实窗口悬停约 0.4 秒出现提示。
- [x] 4.2 `TrackModel.data` 支持 `Qt.ToolTipRole`：文件名、歌手、专辑、目标路径、说明返回完整文本，首列与空值返回 `None`。验证：单测构造长文件名，断言 ToolTipRole 为全文而 DisplayRole 不变。
- [x] 4.3 结果表右键菜单：`contextMenuEvent` 与 `Shift+F10`/菜单键打开 `M3Menu`，先选中该行；菜单含勾选切换、复制文件名、复制源路径、打开源文件夹、复制目标路径，无目标时目标项禁用；动作通过信号交给 `qgui` 执行。验证：离屏探针逐项触发，断言勾选翻转、剪贴板内容正确、无目标时动作禁用、键盘可打开并执行首项。
- [x] 4.4 `tests/gui_check.py` 增加右键菜单与省略文本提示的检查项（不触碰真实剪贴板可绕过，验证菜单项集合与禁用状态即可）。验证：`python tests/gui_check.py <合成曲库>` 输出新检查项且通过。

## 5. 字阶与令牌收口

- [x] 5.1 对话框标题改用 `headline-small` 24/32/400：加入 `INTERFACE_TYPE`，QSS 生成 `headlineSmall` 类（字号与字重都取自 token），`M3DialogHost.title_label` 切换 objectName。验证：单测断言对话框标题字号 24、字重 400；截图与现有对话框外观对比无布局溢出。
- [x] 5.2 QSS 数值令牌化：圆角从 `COMPONENT_SHAPE` 生成（卡片/菜单 12、菜单项 8、对话框 28、提示条与 tooltip 4），标题字重从 `TYPE_SCALE` 取，对话框阴影色改用 `palette["shadow"]`。验证：临时改 `qtheme.SHAPES["card"] = 16` 后 `stylesheet()` 出现 16px 且不含旧 12px 卡片规则。
- [x] 5.3 更新 `test_theme`/`test_layout` 中依赖字面量或旧字阶的断言。验证：`python -m unittest tests.test_theme tests.test_layout -v` 通过。

## 6. 验证与文档

- [x] 6.1 跑 `python tools/verify.py --full`；界面自检、单测与合成曲库场景全绿。验证：退出码 0。
- [x] 6.2 生成浅色、深色与 860 宽截图，确认主题对比、对话框标题、右键菜单与提示条无重叠或截断。验证：截图人工复核，无布局回归。
- [x] 6.3 用旧配置（无 `theme`、`theme: light`、`theme: dark`）各启动一次，确认默认跟随、显式保留、系统变化时不串主题。验证：三种配置的启动画面与配置回写正确。
- [x] 6.4 在 `CHANGELOG.md` 2.3.0 下补一条「桌面规范收口」，说明系统主题、焦点归还、对话框/提示条动效、右键与提示、标题字阶。验证：条目可读，版本号仍为 2.3.0。
