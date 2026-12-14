# Spec Delta

## MODIFIED Requirements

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
