# Tasks

## 1. 地基：PySide6 依赖与主窗口骨架

- [ ] 1.1 `requirements.txt` 新增 `PySide6`，并安装。验证：`python -c "from PySide6.QtWidgets import QApplication"` 成功
- [ ] 1.2 新增 `qtheme.py`：M3 语义色角色常量（primary/on-primary/surface/surface-container 系列/error/outline-variant 等），浅深两套。验证：两套键集合完全一致，`python -c "import song_sorter.qtheme"` 成功
- [ ] 1.3 新增开发脚本 `tools/gen_palette.py`：用 `material_color_utilities` 从 seed 色生成浅深两套色值，覆盖写入 `qtheme.py` 的 `PALETTES`。验证：运行脚本后 `qtheme.py` 的色值刷新且导入无误
- [ ] 1.4 新增 `qgui.py`：`MainWindow(QMainWindow)` 六区域空壳（标识/目录/选项/表格/提示条/底栏）+ 标题栏带版本号。验证：`python main.py` 启动出六区域空窗口，无异常

## 2. 表格与批次泵

- [ ] 2.1 新增 `TrackTableModel(QAbstractTableModel)`：六列（移动/文件名/歌手/专辑/目标文件夹/说明），`data()` 只读可见单元格。验证：喂入 1000 行数据，窗口不冻结、滚动流畅
- [ ] 2.2 扫描接入：后台线程调 `scan_folder`，完成后 `beginResetModel` 喂入结果，底栏统计更新（本批 N / 根层共 M、待移动、跳过、专辑数、歌词数）。验证：扫描 `Lx_Songs` 后表格与统计正确
- [ ] 2.3 选项行（目录结构/同名冲突/无专辑标签/移动歌词/每批数量）复用现有解析与配置逻辑，改选项立即重算目标列。验证：改目录结构后「目标文件夹」列立即变化，无需重扫
- [ ] 2.4 主题切换：浅深即时切换并写入 `config.json`，重启保持。验证：切换后全部控件变色，`config.json` 的 `theme` 更新，重启保持

## 3. 执行、确认与反馈

- [ ] 3.1 执行移动：模态确认（含首数、约体积、冲突策略），确认后走现有 `execute_plan`。验证：确认后文件移动、记录写入；取消则磁盘无改动、无新记录
- [ ] 3.2 内联提示条（banner）：非法上限回落 200 时显示并几秒后自动消失。验证：填 `0`/`abc`/`5000` 回落 200 且提示条出现后自动消失
- [ ] 3.3 批次泵：确认一批后自动取下一批，连续三次无可行动候选提示「本层没有未分类的音乐了」。验证：`Lx_Songs` 每批 2 首走完三批并出现完成提示

## 4. 记录窗口与撤销

- [ ] 4.1 新增 `RecordsDialog(QDialog)`：批次列表（时间/文件数/体积/状态）+ 选中后懒加载明细，空历史显示说明。验证：打开记录看到批次与明细，空目录显示说明文字
- [ ] 4.2 撤销选中批次：模态确认 → `undo_journal` → 刷新列表与主表格。验证：撤销后批次标「已撤销」、文件回原位、按钮置灰

## 5. 视觉打磨

- [ ] 5.1 QSS 圆角与状态层：按钮/卡片/输入框 `border-radius`，`:hover`/`:pressed` 叠加色。验证：按钮圆角 + 悬停变色，符合 M3 状态层
- [ ] 5.2 阴影与动效：对话框加 `QGraphicsDropShadowEffect`，主题切换加 `QPropertyAnimation` 过渡。验证：对话框有阴影，切主题有过渡动画
- [ ] 5.3 高 DPI 与截图：150% 缩放下不错位，重拍 `docs/screenshot.png` 与 `docs/screenshot-dark.png`。验证：两张截图六区域完整、圆角与层级可见

## 6. 收尾与切换

- [ ] 6.1 重写 `tests/gui_check.py` 为 Qt 断言（扫描/移动/撤销/深色/上限回落/记录窗口）。验证：`python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"` 全过
- [ ] 6.2 重写 `tests/test_theme.py` 覆盖 M3 色角色键完整性与状态层。验证：`python -m unittest discover -s tests` 全绿（含未动的 `test_core.py` 39 条）
- [ ] 6.3 `main.py` 入口切到 Qt 版本，删除 `gui.py`/`theme.py`/`records.py` 的 ttk 实现。验证：`python main.py` 启动 Qt 界面，逻辑层测试仍全绿
- [ ] 6.4 用 `build.py`（依赖 versioned-builds）打包出 `SongAlbumSorter-<版本>.exe` 与 `SongAlbumSorter-<版本>-cli.exe`。验证：双击 exe 能启动 GUI，CLI exe 预演正常，包体记录进发布说明

## Workflow follow-up

- 本 change 归档后，主规格 `material-theme` 落地、`desktop-ui` 的懒加载要求生效。
- 归档后按 `versioned-builds` 命名规则发布新版本的 release。
