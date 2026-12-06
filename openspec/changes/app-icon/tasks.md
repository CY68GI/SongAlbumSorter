# Tasks

## 1. 绘制层

- [x] 1.1 新建 `song_sorter/appicon.py`：比例常量（圆角边长 22.5%、图案框 62%／小尺寸 70%、符干 13%、箭头半宽 28%）+ `paint(painter, size)`，按 16–24 / 32–64 / 96+ 三档切细节
- [x] 1.2 同文件加 `icon()`：把 16/24/32/48/64/128/256 七档渲染成 `QPixmap` 并注册进 `QIcon`，结果缓存，重复调用不再重绘
- [x] 1.3 新建 `tests/test_icon.py`：断言 16 px 下符头与符干都有像素、图案区外仍是底板色、256 px 圆角半径落在 56–59、七档尺寸齐全

## 2. 运行时接入

- [x] 2.1 `qgui.run_gui()` 启动时调用 `app.setWindowIcon(appicon.icon())`；记录对话框不单独设图标，靠继承
- [x] 2.2 `tests/gui_check.py` 增加一条断言：窗口图标非空且包含 16 与 256 两档
- [x] 2.3 离屏渲染 16 / 32 / 256 三张拼成 `docs/icon-preview.png`，供 README 使用

## 3. 构建与打包

- [x] 3.1 新建 `tools/gen_icon.py`：调用同一 `paint` 渲染各尺寸 PNG，按 ICO 容器格式（ICONDIR + 每尺寸 ICONDIRENTRY + PNG 载荷）写多尺寸 `.ico`，只用标准库
- [x] 3.2 `build.py` 打包前生成 `build/app-icon.ico`，两个 PyInstaller 调用都加 `--icon`
- [x] 3.3 `tests/test_icon.py` 增加 ICO 解析断言：产出的文件含 16/32/48/256 四个入口，且每个入口的 PNG 全解码成功
- [x] 3.4 最终 2.0.0 构建时核对两个 exe 在资源管理器大图标/详细信息视图下都是设计图标；固定到任务栏并重启资源管理器后仍保持（本轮按决定跳过构建，与 m3-redesign 一起出包）

## 4. 文档

- [x] 4.1 `README.md` 增补图标说明（形状、配色、尺寸档位）并引用 `docs/icon-preview.png`
- [x] 4.2 `CHANGELOG.md` 在未发布段记录"新增应用图标，窗口/任务栏/exe 一致"（该段随后随 m3-redesign 改名为 2.0.0）
