# Design

## Context

动机见 `proposal.md`。这里只记录决定实现方式的事实。

**现有四层**：`qtheme.py`（令牌）→ `qicons.py`（矢量图标）→ `m3widgets.py`（组件）→ `qgui.py`（外壳），另有 `qrecords.py` 复用组件画记录窗。

**三个决定形态的现状**：

1. **状态层是预烘焙的。** `_derived()`（`m3widgets.py` 70–105）在生成 QSS 前把 hover / pressed / focus 各自混成**一个颜色**写进模板（如 `$hover_container`、`$primary_press`），模板里 `QPushButton:hover { background: $hover_container }`。一个控件在任一时刻只能取其中一个值，所以"悬停中按下"在数据上无法表达，也无法叠在有圆角的路径上裁切。
2. **交互控件分两类。** 开关、勾选框、文本框、进度条、对话框卡片是 `paintEvent` 自绘；五型按钮、图标按钮、FAB、分段按钮、标签芯片、表格委托是纯 QSS（`m3widgets.py` 的 6 个 `paintEvent` 都不在按钮族里）。
3. **焦点靠改边框实现。** `QPushButton[variant="text"]:focus { border: 2px solid; min-height: 36px }` —— 获得焦点时按钮内容高度从 40 变 36，几何尺寸跟着变；表格用 `border: 2px solid transparent` 占位后 `:focus` 换色。开关与勾选框则用 `hasFocus()` 画环，离屏与窗口未激活时拿不到。

**阴影已经在用，但只在两处**：`M3DialogHost`（`m3widgets.py` 1512）与 `RecordDialog`（`qrecords.py` 152）用 `QGraphicsDropShadowEffect`。FAB 与下拉菜单没有。

**必须维持的性能上限**：1000 行结果常驻内存增幅 ≤ 10 MB（现测 8.4 MB）、首帧 ≤ 13.3 ms ± 10%、行绘制由委托完成、不得逐行建控件。

## Goals / Non-Goals

**Goals:**

- 让按钮族的"背景 → 状态层 → 涟漪 → 描边 → 内容 → 焦点指示"按可组合顺序绘制，多个状态可同时成立。
- 把静态形态的错位与 M2 残留（混排标签、芯片药丸、焦点改高、细滚动条）一次修到 M3 参数。
- 保持 1000 行与首帧的既有性能上限不倒退。
- 核心逻辑与 CLI 一行不改。

**Non-Goals:**

- 不做 Material You 动态取色（用户壁纸取色），令牌仍为两套手写色板。
- 不引入新的第三方绘图库或 Qt 之外的渲染层。
- 不改数据流、不新增配置项、不改 CLI 输出。
- 不做页面间转场动画（共享轴、容器变换）：单个窗口内没有页面切换，收益为零。

## Decisions

### D1 交互型按钮族改为自绘，QSS 只保留静态容器

**决定**：`M3Button` / `M3IconButton` / `M3Fab` / 分段按钮的每一段 / `M3Switch` / `M3CheckBox` 全部由 `paintEvent` 自绘；QSS 里针对这些类的规则退役，样式表的职责收缩到卡片、表格、菜单、提示条、文本框内嵌 `QLineEdit` 等**没有交互叠层**的部分。各按钮变体的"底色 / 内容色 / 描边"从 QSS 规则搬进 `m3widgets.py` 的一张 `_BUTTON_SPECS` 表，键是 variant 名。

**理由（上一轮的推荐被否掉，记录原因）**：原本设想"保留 QSS 静态外观，在 `paintEvent` 里叠一层状态层"（混合方案）。实际排不下去，因为 `QStyle` 对 QSS 按钮是**一次调用画完背景与文字**（`PE_PanelButtonCommand` + 内容），叠层只能画在这次调用之后，于是 8% 的叠色会把文字和图标一起染上色；如果改在之前叠，则被 style 画的背景完全盖住。要拿到 M3 的"只染容器、不染内容"，必须自己掌控绘制顺序 —— 也就是自绘。

自绘的绘制顺序固定为：

```
1  shape = 圆角矩形路径（full → 高度一半，large → 16dp，small → 8dp）
2  clip 到 shape，fill 容器底色（来自 _BUTTON_SPECS）
3  逐层叠状态层（hover / focus / pressed / dragged，各自独立 alpha）
4  涟漪圆（见 D3），仍在 clip 内
5  解除 clip，描边变体在 0.5dp 内缩处画 1dp 边框
6  内容：图标 18dp + 8dp 间距 + 文字（label_large 500），整体居中
7  焦点指示（见 D5）画在最上，位于控件外侧
```

**备选**：全手绘每一类控件（含表格与卡片）—— 收益是参数完全统一，代价是要重写 600 多行 QSS 覆盖的静态外观，与本变更的目标无关，放弃。

### D2 状态层用 alpha 叠色，不做混色预计算

**决定**：叠层用 `QColor(overlay); color.setAlphaF(alpha)` 后 `fillPath`，按激活顺序 SourceOver 叠加。`qtheme.state()` 保留给**表格委托**与需要混色的静态派生色（见 D6）。

**理由**：混色预计算要求事先知道底色，而自绘时底色由 variant 决定、还可能被主题切换改掉；alpha 叠色与底色无关，且天然支持"多层同时成立"和圆角裁切。比例仍取 `STATE`：悬停 8%、焦点 10%、按下 10%、拖拽 16%。

### D3 涟漪由一个全局控制器统一调度

**决定**：新增 `RippleController`（单例，`QObject`），接口 `start(widget, origin)` / `cancel()`。内部一个 `QVariantAnimation` 0→1、240ms（`DURATION["extra_long"]`）、`OutCubic` 缓动；每帧只调 `widget.update()`（不刷新父级），半径从 0 插值到"落点至控件最远角"的距离，alpha 从 `STATE["ripple"] = 0.12` 线性降到 0。鼠标取落点、键盘激活取矩形中心、禁用态直接忽略；新涟漪替换旧的不排队。暴露 `set_progress(v)` 供离屏测试直接置值。

**理由**：单例保证"全窗口最多一个涟漪"，也让动效额度可数（见 D4）。每帧只重绘被按下的那个控件（按钮典型 140×40），与列表无关。

### D4 动效额度拆成两条

**决定**：`_structural`（主题淡入、对话框、提示条）与 `ripple` 分开调度：前者同时最多一个，新来的取消旧的；后者独立，互不取消。两者都不触发布局。

**理由**：原规则"任何时刻最多一个动画"会让主题淡入期间的点击无反馈，这在 M3 里是硬错误（反馈必须即时）。涟漪是有界的（≤240ms、单控件重绘），不会与结构过渡叠加成负载。

### D5 焦点指示画在控件外侧，不再改几何

**决定**：焦点指示 = 3dp 外环、与控件边缘相距 2dp，用 `QPainter` 画在控件矩形**外**（控件 `rect` 外扩 5dp 的区域）。需要在布局里预留：按钮行间距 ≥ 8dp 时天然够用。分段按钮组按**组级外框**画一个焦点指示，段内加 10% 焦点状态层，避免相邻段各自出环。

**理由**：规格要求"获得焦点不改变尺寸"，而现实现靠改 `min-height` 实现。表格的 `border: 2px solid transparent` 通融做法同样替换为外环绘制（`QTableView` 用 2dp 透明边框占位会与新指示重叠，改为 margin 内绘制外环）。

### D6 表格行保持预烘焙混色

**决定**：`TrackDelegate` 继续用 `_state(base, overlay, alpha)` 一次算出整行底色，不改 alpha 叠层。

**理由**：委托每帧只画可见的十几行，混色已经足够；改成多层 fill 会让 1000 行滚动时每帧多做几十次 rgba 运算，而肉眼无法分辨差值。这是**有意为之**，不是遗漏。

### D7 阴影走预渲染位图

**决定**：FAB 的 elevation 3 与下拉菜单的 elevation 2 用 `QGraphicsDropShadowEffect` 先渲染到 `QPixmap`（键 = 尺寸 × 圆角 × 层级 × 主题，带 `devicePixelRatio`），之后每次绘制只做一次 blit，主题切换时清缓存。对话框与记录窗保持现有的静态 effect（它们不逐帧重绘）。

**理由**：FAB 会因涟漪和主题淡入反复重绘，每帧跑一次高斯模糊会明显掉帧。位图方案把代价压到 0，同时不改变"阴影只出现在浮起表面"的语义。

### D8 令牌与度量的具体增量

| 位置 | 改动 | 用途 |
|---|---|---|
| `SHAPES` | 芯片 16 → `small`（8dp） | 修掉规格本身写错的 `full` |
| `METRICS` | 新增 `checkbox: 18`、`scrollbar: 4`、`scrollbar_hover: 8`、`focus_ring: 3`、`focus_offset: 2`、`switch_thumb_off: 16` | D5 与形态收紧 |
| `STATE` | 新增 `ripple: 0.12` | D3 |
| `surface_container_lowest` | 浅色新增 `#ffffff` 档（深色已有） | 拉开卡片 / 表格 / 背景三级 |
| 分段按钮 | 未选中内容色 `primary` → `on_surface`；选中保持 `secondary_container` | 现在未选中像 web tab |

## Risks / Trade-offs

- **自绘按钮与 QSS 双重绘制**：删掉 `QPushButton` 规则后，若还有残留选择器（如 `QPushButton[variant=...]`）命中，style 会再画一层背景盖掉叠层 → 迁移时一次性删除全部按钮规则，并在 `gui_check` 里加"按钮像素等于自绘预期色"的断言。
- **文字被叠层染色**：这是 D1 的动机，实现时必须保证内容在叠层之后绘制；任何一次"图省事在 `super().paintEvent()` 之后补叠层"都会复发 → 在代码注释里写明绘制顺序不可颠倒。
- **高 DPI 下的圆角亮边**：clip 路径在 125% / 150% 会出现半像素亮边 → 路径内缩 0.5dp + `Antialiasing`，阴影位图按 `devicePixelRatio` 生成后设 `setDevicePixelRatio`。
- **`hasFocus()` 不可靠**：离屏与窗口未激活时拿不到，现有开关/勾选框靠它画环 → 统一换 `_focused`，在 `focusInEvent` / `focusOutEvent` 维护，`tests/test_widgets.py` 已有显式焦点状态的先例（分段按钮的 `_focus_index`）。
- **QSS 大改的回归面**：样式表 600+ 行里按钮相关约 60 行退役 → A 阶段先截基线图（浅色/深色/窄幅/150%），完成后逐区域比对。
- **涟漪与禁用竞态**：扫描中主按钮会被 `setEnabled(False)` → 动画结束回调里双重检查 `isEnabled()` 与 `underMouse()`。
- **分段按钮焦点环冲突**：组级外框的取舍（D5）会让"焦点在第几段"只能靠段内状态层表达 → 状态层比例提到 10%（与焦点层一致），并在规格场景里体现。
- **性能倒退**：自绘按钮比 QSS 多几次路径填充，FAB 多一次 blit → 由 `bench_render.py` 新增两项测量兜住（涟漪单帧 < 2 ms、1000 行首帧 ≤ 14.6 ms）。

## Migration Plan

1. **A 阶段单独提交**：令牌 + 静态形态。此时界面已经是"对齐、M3 参数、无链接样式"，但按钮仍是 QSS 的预烘焙状态。可独立截图、独立回滚。
2. **B 阶段提交**：自绘按钮族 + 状态层 + 涟漪 + 焦点指示 + 阴影位图。QSS 按钮规则在同一次提交内删除，避免中间态。
3. 版本升到 **2.1.0**（`song_sorter/__init__.py`），文档截图一次性重拍，`docs/` 两张旧图被覆盖。
4. **回滚**：两个提交互相独立，`git revert` 任一提交即可回到对应外观；本变更不触碰磁盘数据、配置格式与 CLI 输出，无数据迁移。

## Open Questions

- 深色主题下 FAB 阴影的 alpha（0.32 还是 0.45）实现时按截图定，不影响规格。
- 顶部应用栏"滚动后变色"的触发点（滚动 > 0 即变，还是内容离开顶部 4dp 才变）实现时取前者。
