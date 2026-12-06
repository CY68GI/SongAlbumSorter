# material-theme Specification

## Purpose

规定界面遵循 Material 3 视觉规范：颜色用语义角色、层级用色调、交互用状态层、文字与间距用预定义档位、形状在 Qt 能力范围内用圆角或边框表达。

## Requirements

### Requirement: 颜色由 Material 3 语义角色定义
界面颜色 MUST 由 M3 语义角色（primary/on-primary/surface/on-surface/error/error-container/outline/outline-variant/surface-container 系列等）定义，浅色与深色各一套，MUST NOT 在布局代码里硬编码具体色值。

#### Scenario: 换主题
- **WHEN** 用户在浅色与深色之间切换
- **THEN** 所有控件颜色按同一套语义角色整体切换，没有任何控件残留旧主题色值

### Requirement: 层级用色调表达，不用阴影
界面层级 MUST 用 surface-container 系列的色调区分（背景最低、卡片与表头更高、浮层最高），MUST NOT 依赖投影阴影来表达层级。

#### Scenario: 卡片与背景
- **WHEN** 窗口内同时显示背景、卡片与表格
- **THEN** 三者的底色按 surface-container 档位由低到高可辨，且不靠阴影区分

### Requirement: 可交互控件有状态层反馈
可交互控件 MUST 在悬停、按下、获得焦点时呈现视觉反馈，用预计算的叠加色表达，而非换成一个无关颜色。

#### Scenario: 悬停按钮
- **WHEN** 鼠标悬停在一个按钮上
- **THEN** 按钮底色按状态层规则变化，移开后恢复

### Requirement: 文字使用预定义字体层级
界面文字 SHALL 使用预定义的字体层级（标题、正文、标签三档），MUST NOT 在布局代码里随意指定字号与粗细。

#### Scenario: 标题与正文
- **WHEN** 界面显示标题、表头与正文
- **THEN** 三者分别使用标题、标签、正文层级，互不混用

### Requirement: 布局间距遵循 8dp 网格
布局内边距与间距 SHALL 取自 8dp 网格的档位（如 4/8/12/16/24），MUST NOT 使用任意值。

#### Scenario: 统一间距
- **WHEN** 界面渲染各区域的间距
- **THEN** 所有间距均为 8dp 网格档位之一

### Requirement: 形状在 Qt 能力范围内用圆角或边框表达
M3 的形状（圆角）SHALL 在 Qt Widgets 能力范围内实现：能圆角的控件（按钮、卡片、输入框）用 QSS 圆角，不能圆角的（表格单元格）用边框表达组件边界，保证整体视觉一致。

#### Scenario: 按钮与表格
- **WHEN** 界面同时显示按钮与表格
- **THEN** 按钮呈圆角，表格以边框界定单元格，二者不显割裂
