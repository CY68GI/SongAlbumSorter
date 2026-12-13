# Design

## Context

动机见 `proposal.md`。实现现状：`song_sorter/m3widgets.py` 的 `M3DialogHost` 是一个覆盖父窗口的子控件，`__init__` 末了两句 `self._card.hide()` 与 `self.hide()`；`_run()` 里只 `self.show()`（遮罩宿主）、`raise_()`、`grabKeyboard()`，然后把控制权交给 `QEventLoop`，`finally` 里 `releaseKeyboard()`、`self._loop = None`、`self.hide()`。

Qt 的语义在这里很关键：子控件被显式 `hide()` 后会被标记为"用户显式隐藏"，父控件 `show()` 不会让它跟着出现；`isVisible()` 仍为 `False`，其子按钮同理。实测（offscreen、真实 windows 窗口、打包后的 exe）三条路径表现一致：遮罩绘制了，卡片、标题、两个按钮都在但都不可见、不可点；此时只有键盘 Enter / Esc 能推进流程。

已有防线为何没拦住：`tests/test_widgets.py::DialogHostTest` 用 `confirm_button().click()` 直接触发信号，`tests/gui_check.py` 用 `dialogs.answer()`，两者都不要求控件可见，所以测试一直全绿。

## Goals / Non-Goals

**Goals:**

- 对话框打开期间卡片与按钮真正可见、可被鼠标点击；关闭后同现在一样不残留。
- 把"可见"变成可自动断言的契约，覆盖单元测试与端到端界面自检。
- 保持现有文案、尺寸、圆角、阴影、遮罩透明度与键盘行为完全不变。

**Non-Goals:**

- 不重做对话框视觉，不改 `_layout_card` 的宽度与居中算法。
- 不改任何调用方（`qgui.py` 的执行确认/错误提示/续批询问，`qrecords.py` 记录对话框内的撤销确认）。
- 不引入系统消息框，不改变移动与撤销的磁盘语义。

## Decisions

**1. 在 `_run()` 里显示卡片，而不是删掉构造时的 `hide()`。**
`_build()` → `_layout_card()` 会在每次打开前按新的正文重新测量卡片尺寸，如果卡片在未打开时也是"可见"状态，它会以旧内容短暂出现在窗口上（父控件可见时子控件立即绘制），尤其在 `message()` 连发或主题切换时会出现闪一下的旧卡片。保留构造时隐藏、在 `_run()` 里 `self._card.show()`，`finally` 里 `self._card.hide()`，状态机与现在一致：只有"正在运行"时才可见。

**2. 卡片显隐由宿主自己管，`_finish()` 不碰可见性。**
`_finish()` 只 `quit()` 嵌套循环，收尾统一在 `_run()` 的 `finally`，这样 Esc、Enter、点按钮、`answer()` 四条退出路径不会出现"某条路径忘了收起"的分叉。

**3. 可见性断言放在对话框回调里，而不是事后检查。**
嵌套事件循环期间才能观察到真实状态；`QTimer.singleShot(0, ...)` 回调里断言 `host.card.isVisible()`、`confirm_button().isVisible()`、`cancel_button().isVisible()`，再 `answer(False)` 收尾。offscreen 平台下 `isVisible()` 语义依然有效（已实测：修复前为 `False`，补 `show()` 后为 `True`），所以单元测试不需要真实窗口。

**4. `tests/gui_check.py` 增加一条端到端断言。**
点开执行确认后断言卡片与两个按钮可见、再取消，确保"界面真的看得见"，而不只是"函数能返回"。这一步不移动任何文件，可以放在现有的执行前检查位置。

**5. 本次不加入场/退场动画。**
`desktop-ui` 的动效要求提到对话框进出属于 120–240 毫秒的结构过渡，但当前实现一直是直接显示/隐藏；先恢复可用性，避免把新增动画叠加进阻塞式嵌套循环带来的焦点与时序问题。这个缺口记录为后续独立事项，不在本变更内扩大范围。

## Risks / Trade-offs

- [卡片显示得比遮罩晚一帧] → 同一事件循环内 `show()` 宿主与卡片，Qt 会在下一次合成时一并绘制；实测无闪烁。
- [其他代码路径假设卡片一直隐藏] → 只有 `M3DialogHost` 自己读写卡片的可见性，调用方拿到的是 `card` 属性仅用于样式与几何读取。
- [回归测试在 offscreen 下误判可见] → 断言前先确认对话框已打开（`is_open()`），并同时断言按钮可见，避免只测到宿主。
- [修复后暴露其他长期隐藏的问题]（例如某个提示框一直被误以为"没弹"）→ 属于预期改善；实施时把界面自检跑一遍，逐个确认提示内容与文案正常。

## Open Questions

- `desktop-ui` 要求的 120–240 毫秒对话框进出过渡是否要补：涉及动画与模态循环的协同，单独评估。
