# Design

## Context

现状：`gui.py`（860 行）用 Tkinter + ttk，`theme.py`（316 行）是 25 键调色板 + ttk 样式，`records.py`（255 行）是 Toplevel 记录窗口。逻辑层（scanner/executor/metadata/naming/cli）通过函数与回调跟 UI 解耦，迁移不动。约束：单文件 PyInstaller、千行表格、text-only、`config.json` 格式不变。目标框架 PySide6 + Qt Widgets。动机见 proposal.md。

## Goals / Non-Goals

**Goals:**
- 三个 UI 文件用 PySide6 重写，保持六个区域、主题切换、分批、反馈分级等既有行为。
- 落地 M3：语义色角色 + tonal elevation + state layers + 字体层级 + 8dp 间距 + 圆角/阴影/动效。
- QTableView + QAbstractTableModel 懒加载千行，消除手动分批渲染。

**Non-Goals:**
- 不改逻辑层，不引入 QML/Quick，不做涟漪 ripple，不引入图标字体或位图（保持 text-only）。
- 不改 `config.json` 的字段与格式。

## Decisions

1. **框架用 PySide6 + Qt Widgets**
   理由：QTableView 的 Model/View 对千行表格性能最强；PyInstaller 打包最成熟；与现有命令式逻辑风格接近。
   备选：Qt Quick/QML（官方 Material 偏 M2，QML 调试/打包更复杂，否决）；Flet（DataTable 千行性能差、打包依赖 Flutter SDK，否决）。

2. **样式以 QSS 为主，辅以 QGraphicsEffect 与 QPropertyAnimation**
   - 圆角：QSS `border-radius`（按钮、卡片、输入框）。
   - 阴影：`QGraphicsDropShadowEffect`，仅在对话框等少数浮层使用，避免每行表格叠加导致卡顿。
   - 动效：`QPropertyAnimation`，用于主题切换与按钮反馈的少量过渡。
   - 状态层：预先算好 hover/press 的叠加色，写入 QSS 的 `:hover`/`:pressed` 伪状态。

3. **M3 色板在开发期用 `material_color_utilities` 生成，运行时仍是静态常量**
   开发脚本从 seed 色生成浅深两套语义角色色值，写入 `qtheme.py` 的 `PALETTES` 常量；运行时零额外依赖、零计算。保证对比度符合 M3 规则。
   备选：运行时动态取色（无壁纸概念、增复杂度，否决）；纯手写色值（对比度无保证，否决）。

4. **表格用 QTableView + QAbstractTableModel，删除手动分批**
   后台线程读标签完成后，一次性 `beginResetModel` 喂入全部行；QTableView 只绘制可见行，天然不冻结。删除现在的 `RENDER_BATCH_THRESHOLD`/`RENDER_CHUNK` 与 `_render_chunk` 链。
   备选：继续手动分批（Qt 下多余，否决）。

5. **主窗口按区域拆组件，信号-槽通信**
   六个区域各成一个部件或方法；逻辑层调用不变，扫描/移动仍在后台线程（`threading` + Qt 信号回主线程）。

6. **分 phase 迁移，每 phase 保持可运行**
   P1 地基（依赖 + 主窗口骨架 + M3 色板）→ P2 表格与批次泵 → P3 执行/确认/反馈 → P4 记录窗口 → P5 视觉打磨 → P6 收尾（删除 ttk + 打包）。每个 phase 用对应验证收口。

## Risks / Trade-offs

- [包体 14 MB → 60–90 MB，运行内存上升] → 路线 B 的既定代价；用 `--onefile` 打包，`--exclude-module` 去掉不用的 Qt 模块控制体积。
- [阴影效果大量使用会卡] → 阴影只上浮层，不上表格行。
- [重写期间 GUI 回归] → 分 phase + 每 phase 验证；逻辑层 39 测试持续绿。
- [M3 精确度受 Qt Widgets 限制（无涟漪、动效为近似）] → ripple 列为 Non-Goal，动效用 QPropertyAnimation 近似，写在发布说明。
- [PySide6 打包 hook 问题] → 用 PyInstaller 官方 PySide6 hook；每个 phase 后跑一次打包冒烟。
- [config.json 兼容] → 复用现有 `_load_config`/`_save_config` 逻辑，字段不变。

## Migration Plan

1. 在保留 Tkinter 版本可运行的前提下，逐个 phase 落地 Qt 版本（新文件，不删旧文件）。
2. P6 把 `main.py` 入口切到 Qt 版本，跑全量回归与打包冒烟后，删除 ttk 旧代码。
3. 回滚：`git revert`；`config.json` 与 `.song_sorter/` 记录不受影响，旧版本程序仍可读。
