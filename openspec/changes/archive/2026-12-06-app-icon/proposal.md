# Proposal

## Why

当前程序没有任何应用图标：任务栏、Alt-Tab、窗口标题栏和 `dist/*.exe` 都显示 PyInstaller 的默认图标。用户无法在任务栏里一眼认出它，它也还不像一个可以分发的桌面软件。界面已经朝 Material 3 走，图标是这套视觉里唯一还缺的一环。

## What Changes

- 新增由代码几何绘制的应用图标：圆角矩形底板（主色）+ 音符与向下箭头合成的白色图案，不使用图片文件或图标字体。
- 图案按尺寸自动简化：16–24 px 只画音符；32–64 px 加上收成箭头的符干；96 px 以上再加一层专辑卡暗纹。
- 程序把七档尺寸注册为窗口图标，标题栏、任务栏与 Alt-Tab 保持一致。
- 构建时从同一份绘制代码生成多尺寸 `.ico`，并嵌入图形版与命令行版两个可执行文件。
- 生成脚本可重复执行、结果稳定，不引入新的运行时依赖。

## Capabilities

### New Capabilities

- `app-icon`: 规定应用图标的底板形状、图案构成、尺寸简化规则，以及它在窗口、任务栏与可执行文件上的呈现方式。

### Modified Capabilities

无。构建产物命名规则不变，图标只是给现有产物加内容。

## Impact

- 新增 `song_sorter/appicon.py`（唯一绘制来源）与 `tools/gen_icon.py`（生成 `.ico`）。
- `build.py` 增加图标生成步骤与 `--icon` 参数，两个可执行文件都带图标。
- 新增 `tests/test_icon.py`；`tests/gui_check.py` 增加一条窗口图标断言。
- `README.md` 补图标与产物说明；`dist/` 需要重新构建，`docs/` 增加一张图标预览图。
