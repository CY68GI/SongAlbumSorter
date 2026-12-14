# material-theme Specification

## Purpose

规定界面遵循 Material 3 视觉规范：颜色用语义角色、层级用色调、交互用状态层、文字与间距用预定义档位、形状在 Qt 能力范围内用圆角或边框表达。

## Requirements

### Requirement: 颜色由 Material 3 语义角色定义

界面颜色 MUST 由 M3 语义角色定义，浅色与深色各一套，MUST NOT 在布局代码里硬编码具体色值。角色 SHALL 至少覆盖：`primary`/`on-primary`/`primary-container`/`on-primary-container`、`secondary` 系列、`tertiary` 系列、`error` 系列、`surface`/`on-surface`/`on-surface-variant`/`surface-tint`/`surface-dim`/`surface-bright`、`surface-container-lowest|low|(默认)|high|highest`、`outline`/`outline-variant`、`inverse-surface`/`inverse-on-surface`/`inverse-primary`、`scrim`/`shadow`。两套角色 MUST 键名一致、逐键成对。

#### Scenario: 换主题

- **WHEN** 用户在浅色与深色之间切换
- **THEN** 所有控件颜色按同一套语义角色整体切换，没有任何控件残留旧主题色值

#### Scenario: 新增角色

- **WHEN** 界面需要一个新角色（如提示条底色）
- **THEN** 它从既有角色派生（如 `inverse-surface`），不引入布局内的字面色值

### Requirement: 层级用色调表达，不用阴影

界面层级 MUST 用 surface-container 系列色调表达，并按"离 chrome 越远越重要"分配角色：chrome（顶部应用栏、底部应用栏、窗口底色）取 `surface-container`，设置面板取 `surface-container-low`，结果纸面取 `surface-container-lowest`。浅色与深色两套 MUST 沿同一方向单调变化——纸面在最外端（浅色下最亮、深色下最暗），MUST NOT 出现某一层同时比它的父层与子层都更暗或都更亮的方向打结。结果纸面 MUST 用 1dp `outline-variant` 描边界定边界，其余容器 MUST NOT 靠边框区分层级。MUST NOT 用投影阴影表达层级，卡片、按钮、列表行、输入框、表格 MUST NOT 带阴影。允许阴影的表面只有三种：扩展 FAB（elevation 3）、应用内模态对话框（elevation 3）、应用内弹出菜单（elevation 2）。阴影 MUST 是可复用的预渲染结果或与控件同生命周期的静态效果，MUST NOT 在动画帧内重新计算模糊。

#### Scenario: 卡片与背景

- **WHEN** 窗口内同时显示应用栏、设置面板与结果纸面
- **THEN** 三者的底色按 chrome → 面板 → 纸面对应的容器档位单调变化，能指出哪一块是主体，且不靠阴影或边框区分（纸面的 1dp 描边除外）

#### Scenario: 深色主题下的层级

- **WHEN** 切换到深色主题
- **THEN** 容器档位沿同一方向单调变化（纸面最暗），层级可辨，不出现"全靠边框硬分"或某层比上下两层都暗的观感

#### Scenario: 只有浮起表面有投影

- **WHEN** 窗口同时显示主操作、结果表与一个应用内对话框
- **THEN** 只有主操作与对话框外沿有柔和投影，面板、纸面、表格与每一行都没有阴影

### Requirement: 可交互控件有状态层反馈

可交互控件 MUST 在悬停、获得焦点、按下、拖拽与禁用时呈现状态层反馈，用叠加色表达，而非换成一个无关颜色。叠加比例 SHALL 为：悬停 8%、焦点 10%、按下 10%、拖拽 16%；禁用态 SHALL 为内容 38% 不透明度、容器 12%。状态层 MUST 在绘制时按当前激活的状态逐层叠加，多个状态 MAY 同时成立（例如悬停中按下），叠加结果 MUST 等于各激活层依次合成，MUST NOT 用一个预烘焙的单色代替一个状态。按下时 SHALL 出现从落点扩散的涟漪：240 毫秒内覆盖控件可见区域，鼠标触发取落点、键盘激活取控件中心；禁用态 MUST NOT 出现涟漪，同一时刻全窗口最多存在一个涟漪。

#### Scenario: 悬停按钮

- **WHEN** 鼠标悬停在一个按钮上
- **THEN** 按钮底色按状态层比例变化，移开后恢复

#### Scenario: 悬停中按下

- **WHEN** 在已悬停的按钮上按住鼠标
- **THEN** 悬停层与按下层同时生效，底色比仅悬停时更深，松手后回到仅悬停的深浅

#### Scenario: 涟漪的起点与时长

- **WHEN** 用户按下填充按钮的左侧
- **THEN** 涟漪从落点向外扩散并在 240 毫秒内结束，圆心不显示在控件中心

#### Scenario: 键盘激活

- **WHEN** 用户用空格键激活一个已获得焦点的按钮
- **THEN** 涟漪从控件中心扩散，不出现落点偏心的观感

#### Scenario: 禁用态

- **WHEN** 扫描进行中主操作被禁用
- **THEN** 文字与图标降到 38% 不透明度，容器降到 12%，按下不产生涟漪

### Requirement: 文字使用预定义字体层级

界面文字 SHALL 使用 M3 字体层级的 token，MUST NOT 在布局代码或样式表里随意指定字号与粗细。token 表 SHALL 覆盖 M3 的 15 档（display / headline / title / body / label 各三档），界面实际使用其中 9 档：`headline-small` 24/32、`title-large` 22/28、`title-medium` 16/24 中等、`body-large` 16/24、`body-medium` 14/20、`body-small` 12/16、`label-large` 14/20 中等、`label-medium` 12/16 中等、`label-small` 11/16 中等。字体族 MUST 以系统中文界面字体优先，并在缺失时按顺序回退。

#### Scenario: 标题与正文

- **WHEN** 界面显示应用名、对话框标题、卡片标题、表头与正文
- **THEN** 它们分别使用 `title-large`、`headline-small`、`title-medium`、`label-medium`、`body-medium`，互不混用

#### Scenario: 对话框标题

- **WHEN** 执行确认或撤销确认对话框出现
- **THEN** 标题为 24px、行高 32px、字重 400，与 M3 对话框标题一致，且粗细取自 token 而不是样式表里写死的数值

#### Scenario: 字号回退

- **WHEN** 系统缺少首选中文字体
- **THEN** 文字按回退链选择下一款可用字体，字阶比例与行高保持不变

### Requirement: 布局间距遵循 8dp 网格

布局内边距、卡片间距、控件间距 SHALL 取自 8dp 网格档位（4/8/12/16/24/32/48），MUST NOT 使用任意值；图标与文字之间的细微间距 MAY 取 4dp 子网格。内容区密度 SHALL 只有一档：容器内边 16dp、同级控件间距 12dp、分组之间 24dp；MUST NOT 为宽、窄两种窗口宽度分别维护两套内边距，MUST NOT 用不同的内外边距组合表达层级。

#### Scenario: 统一间距

- **WHEN** 界面渲染各区域的间距
- **THEN** 所有主间距均为 8dp 网格档位之一，且宽窗与窄窗使用同一组内边距数值

#### Scenario: 分组

- **WHEN** 同一张设置面板里既有路径输入又有两组处理选项
- **THEN** 组内各项相距 12dp，两组之间相距 24dp，路径行与选项区之间以 1dp 分隔线衔接而不是再加一段空白

### Requirement: 形状在 Qt 能力范围内用圆角或边框表达

M3 形状 SHALL 以固定档位实现：`extra-small` 4dp（文本框、提示条）、`small` 8dp（标签芯片、小卡片）、`medium` 12dp（内容卡片、弹出菜单）、`large` 16dp（FAB、列表容器）、`extra-large` 28dp（对话框）、`full`（按钮、图标按钮、分段按钮，等于高度的一半）。控件 MUST 只能取这些档位，MUST NOT 出现任意半径。标签芯片 MUST 取 `small`，MUST NOT 取 `full`；弹出菜单 MUST 取 `medium`，以便与芯片在层级上区分开。

#### Scenario: 按钮与表格

- **WHEN** 界面同时显示按钮、卡片与对话框
- **THEN** 按钮为全圆、卡片为 12dp、对话框为 28dp，三者层级关系一眼可辨

#### Scenario: 标签芯片

- **WHEN** 结果卡片标题旁显示计数芯片
- **THEN** 芯片为 8dp 圆角、32dp 高、带 1dp 描边，不是全圆药丸

#### Scenario: 表格边界

- **WHEN** 结果表与所在卡片同时出现
- **THEN** 表格不使用单元格边框，由卡片圆角与分隔线界定边界

### Requirement: 组件使用 Material 3 形态而非系统默认控件

界面 SHALL 使用 M3 形态的组件，MUST NOT 直接暴露操作系统默认外观的按钮、勾选框、下拉框、消息框或滚动条。组件清单 SHALL 至少包括：顶部应用栏、卡片、填充/色调/描边/文字/图标五类按钮、轮廓文本框（浮动标签）、分段按钮、开关、下拉菜单、标签芯片、扩展 FAB、提示条、线性进度条、基本对话框、数据表。

#### Scenario: 下拉选择

- **WHEN** 用户打开"同名冲突"下拉
- **THEN** 弹出的是应用内绘制的菜单（12dp 圆角、8dp 间距、悬停状态层），而不是系统下拉列表

#### Scenario: 勾选框

- **WHEN** 结果表某行可被勾选
- **THEN** 勾选框为 M3 样式（2dp 描边、选中时填充主色并显示勾），未选中与悬停可辨

### Requirement: 组件尺寸遵循 Material 3 的度量

组件 SHALL 使用固定高度：按钮 40dp、图标按钮 40dp（触摸目标 48dp）、文本框 56dp、分段按钮 32dp、开关轨道 52×32dp（滑块未选中 16dp、选中 24dp）、勾选框 18dp、标签芯片 32dp、滚动条 4dp（悬停 8dp）、焦点指示为 3dp 外环且与控件边缘相距 2dp、顶部应用栏 56dp（桌面密度）、底部应用栏 80dp、扩展 FAB 56dp、列表行 48dp（两行 56dp）、提示条 48dp、对话框内边距 24dp。任何可点击区域的触摸目标 MUST 不小于 48dp。

#### Scenario: 表单单行

- **WHEN** 设置面板里同时有路径框、两个按钮与一行选项
- **THEN** 各控件高度与间距按上述度量排布，行间不出现挤压或过大留白

#### Scenario: 选项行混排

- **WHEN** 同一行里出现分段按钮、轮廓下拉框、文本框与开关
- **THEN** 各控件的可视框体顶端对齐，不出现 32dp 与 56dp 控件居中错位的台阶

#### Scenario: 开关

- **WHEN** 结果显示一个"移动歌词"开关
- **THEN** 轨道为 52×32dp、未选中时带 2dp 描边、滑块在两种状态间平滑移动且尺寸随之变化

### Requirement: 动效使用固定时长与缓动

界面过渡 SHALL 使用固定 token：`short` 100ms、`medium` 150ms、`long` 200ms、`extra-long` 240ms、`dialog` 250ms；缓动 SHALL 使用强调曲线 `cubic-bezier(0.2, 0, 0, 1)` 或其减速变体，MUST NOT 使用线性缓动承担结构过渡。MUST NOT 出现超过 300ms 的界面动画；同一时刻 MUST NOT 运行两个以上结构过渡。用户要求减少动画时，全部 transition SHALL 直接跳到终态。

#### Scenario: 打开对话框

- **WHEN** 用户点击执行移动
- **THEN** 遮罩与卡片在 250ms 内完成淡入，关闭时在 200ms 内淡出

#### Scenario: 主题切换

- **WHEN** 用户切换浅色与深色
- **THEN** 200ms 的淡入使用强调曲线，不出现线性匀速的观感

#### Scenario: 系统关闭动画

- **WHEN** 操作系统请求减少动画
- **THEN** 所有过渡改为直接切换，不出现淡入或位移

### Requirement: 焦点与键盘可见

键盘可聚焦的控件 SHALL 在焦点来自键盘时显示 M3 焦点指示：3dp 宽的外环，位于控件外侧并与其边缘相距 2dp，颜色取 `primary`，并 MUST 与悬停状态区分。焦点指示 MUST 在控件自身矩形之外绘制或预留空间，MUST NOT 改变控件的几何尺寸、内容位置或高度。焦点顺序 MUST 与视觉顺序一致。MUST NOT 通过 `outline: none` 之类方式去掉焦点可见性。鼠标点击或窗口重新激活带来的焦点 MUST NOT 显示焦点环，直到用户再次用键盘移动焦点。

#### Scenario: 键盘遍历

- **WHEN** 用户反复按 Tab 在设置面板、结果表与主操作之间移动
- **THEN** 焦点指示按视觉顺序逐一亮起，当前位置始终可辨

#### Scenario: 鼠标点击不显示焦点环

- **WHEN** 用户用鼠标点击扫描按钮
- **THEN** 按钮获得焦点但不出现 3dp 外环；随后按 Tab 移到下一个控件时，焦点环恢复显示

#### Scenario: 获得焦点不改变尺寸

- **WHEN** 用户用 Tab 把焦点移到一个填充按钮上
- **THEN** 按钮高度与文字位置保持不变，只是在框外出现 3dp 外环

### Requirement: 每个控件在创建时与切换时都取当前主题

自绘控件 MUST 在创建时取当前生效主题的调色板，MUST NOT 默认使用浅色再等外部补刷。主题切换 MUST 覆盖此刻已存在的全部控件、切换之后才创建的控件，以及独立顶层窗口里的控件；MUST NOT 依赖控件是否已经挂进主窗口的父子链，也 MUST NOT 依赖"先建界面还是先设主题"的调用顺序。

#### Scenario: 冷启动即深色

- **WHEN** 上次退出时主题为深色，用户重新打开程序
- **THEN** 启动后的界面与在运行中切到深色完全一致：目录结构分段按钮的未选中段文字、移动歌词开关的滑块、标题栏都按深色角色绘制，没有任何控件停在浅色默认值

#### Scenario: 后创建与独立窗口里的控件

- **WHEN** 主题确定之后，程序才创建出新的自绘控件，例如用户打开整理记录窗口
- **THEN** 该控件一出现就使用当前主题的颜色，用户不必再切一次主题来"修好"它

#### Scenario: 构建顺序颠倒

- **WHEN** 界面构建与主题设置在先后顺序上与常规路径相反
- **THEN** 最终画面完全相同，不存在"某一块控件还停在旧主题、切一次主题才恢复"的状态

### Requirement: 文字与容器保持最低对比度

文字与图标对其所在容器的对比度 MUST 达到：正文与按钮标签不低于 4.5:1，次要文字（占位、辅助说明、未选中项）不低于 3:1。同一主题内的相邻语义角色 MUST NOT 取到相同色值，`on_surface` 与其父容器角色不得同值。

#### Scenario: 深色下的正文

- **WHEN** 深色主题下显示表格主体文字、按钮标签与分节标题
- **THEN** 它们与各自容器的对比度都不低于 4.5:1，在 100% 与 150% 缩放下都能直接读出

#### Scenario: 深色下的次要文字

- **WHEN** 深色主题下显示分段按钮的未选中段、下拉框占位文字与表格次要列
- **THEN** 它们与所在容器的对比度不低于 3:1，未选中项仍能辨认出文字内容
