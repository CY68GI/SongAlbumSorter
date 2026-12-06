# Proposal

## Why

当前界面用 Tkinter/ttk，视觉能力受限：无圆角、无阴影、无动效、无涟漪，无法达到「完全遵循 Material 3」的目标。迁到 PySide6 + Qt Widgets 后，可用 QSS（圆角）、QGraphicsDropShadowEffect（阴影）、QPropertyAnimation（动效）实现 M3 的视觉规范；同时 QTableView 的模型-视图架构让千行表格性能更强，还消除了当前「手动分批渲染」的复杂度。核心逻辑层（扫描/移动/撤销/命名/CLI）已与 UI 解耦，迁移只动 UI 层。

## What Changes

- UI 渲染层从 Tkinter/ttk 迁到 PySide6 + Qt Widgets：`gui.py`、`theme.py`、`records.py` 三个文件重写。
- 新增 Material 3 视觉系统：语义色角色（primary/surface/error/outline-variant 等）、色调层级（surface-container 系列）、状态层（hover/press 叠加）、字体层级与间距。圆角/阴影/动效用 Qt 能力实现；涟漪 ripple 明确不在本次范围。
- 结果表格从 ttk Treeview 迁到 QTableView + QAbstractTableModel，用模型-视图懒加载取代当前「400 行阈值 + 每帧 100 行」的手动分批。
- 记录窗口从 Toplevel 迁到 QDialog。
- 六个区域、主题切换、选项常驻、反馈分级、高 DPI 不错位、text-only 等既有行为保持不变。
- 核心逻辑层（scanner/executor/metadata/naming/cli）不改，39 个单元测试继续通过。

## Capabilities

### New Capabilities

- `material-theme`: Material 3 视觉系统的落地——语义色角色、色调层级、状态层、字体层级与间距，使界面遵循 M3 规范（在 Qt Widgets 能力范围内）。

### Modified Capabilities

- `desktop-ui`: 「大结果分批渲染」这一条要求改变——从「手动分批插入」改为「模型-视图懒加载」，其余要求不变。

## Impact

- 代码：`gui.py`、`theme.py`、`records.py` 重写；新增 Qt 视图/模型与样式模块。
- 依赖：`requirements.txt` 新增 `PySide6`。
- 构建：PyInstaller 需打包 Qt（包体从 ~14 MB 增至约 60–90 MB）。
- 测试：`tests/gui_check.py` 重写为 Qt 断言；`tests/test_theme.py` 随新样式重写；`tests/test_core.py` 不变。
- 配置：`config.json` 格式不变（theme/structure/conflict/batch_limit 继续有效）。
