# Tasks

## 1. 音符字形与文件夹几何

- [x] 1.1 在 `song_sorter/appicon.py` 顶部新增品牌色常量（`ICON_PLATE`、`ICON_FOLDER_BACK`、`ICON_FOLDER_FRONT`、`ICON_NOTE`）；验证：`python -c "from song_sorter import appicon; print(appicon.ICON_PLATE)"` 打印 `#16233a`
- [x] 1.2 在 24×24 网格上手写八分音符字形（圆符头 r=4 @(10,17) + 符杆 x12.7–14.1 + 月牙符尾），三个子路径分开填充、不调用 `united()`；验证：把字形单独渲染成 256 px PNG，符头内不出现被挖空的楔形
- [x] 1.3 实现文件夹外壳（主体圆角矩形 ∪ 左上 tab）与前挡板路径，按 design.md D4 的常量取值；验证：渲染 256 px，量出外接框 66.0% × 63.6% 左右、四周边距 ≥ 12%
- [x] 1.4 按「底板 → 外壳（深内壁 + 1 px 描边）→ 音符（−16°，符头圆心 (0.470, 0.640)）→ 前挡板（接缝 y=0.673，带 24% 白色高光）」的顺序串起 `paint()`；验证：`python tools/gen_icon.py` 产出的 256 px 图案与 build/icon_q.png 里的 T2 一致（并排比对无肉眼差异）

## 2. 分档与接口兼容

- [x] 2.1 实现三档尺寸策略（16–24 简化 / 32–48 去描边 / ≥64 完整），阈值与各档删减项按 design.md D6；验证：渲染 16、24、32、48、64 五档，16 与 24 不含 tab 与描边像素、32 与 48 含 tab 但不含描边、64 及以上两者都有
- [x] 2.2 保证 `paint` / `image` / `pixmap` / `icon` / `clear_cache` / `SIZES` 对外签名不变，`theme` 参数保留但被忽略；验证：`python -m unittest tests.test_icon` 不因签名报错，且 `appicon.image(64, "light")` 与 `appicon.image(64, "dark")` 逐像素相同
- [x] 2.3 小档位符杆宽度兜底（≥1.5 px / ≥1.4 px），必要时小档位把渐变降级为纯色；验证：16 px 图标放大 6 倍后符杆占据完整像素列、无明显色带

## 3. 派生文件

- [x] 3.1 重跑 `python tools/gen_icon.py`，刷新 `build/app-icon.ico` 与 `docs/icon-preview.png`；验证：`.ico` 仍含 16/32/48/256 四个尺寸且每段载荷是 PNG，`docs/icon-preview.png` 里四档图案都是新图
- [x] 3.2 在 README 的图标预览处确认没有旧图案残留（`docs/icon-preview.png` 是唯一引用点）；验证：`grep -rn "icon-preview" README.md docs/` 只命中一处，且该图已是新版

## 4. 测试

- [x] 4.1 把 `tests/test_icon.py` 的 `ink_pixels()` 换成三层判定（底板色精确匹配、文件夹蓝色相 195°–225°、音符暖色相 15°–50°）；验证：`python -m unittest tests.test_icon` 全绿
- [x] 4.2 重写 `test_small_size_keeps_note_shape`（16 px 同时有文件夹色与音符色）、`test_plate_visible_outside_glyph`（对比 `appicon.ICON_PLATE`）、`test_dark_theme_uses_dark_primary`（改为两版完全相同）、新增外接框与边距断言（≤68%、≥12%）；验证：`python -m unittest tests.test_icon -v` 列出全部通过项
- [x] 4.3 跑全量测试与界面自检；验证：`QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests` 全绿，`python tests/gui_check.py "C:/Data/Cindy_Projects/Lx_Songs"` 通过

## 5. 版号与文档

- [x] 5.1 把 `song_sorter/__init__.py` 的 `__version__` 升到 `2.3.0`；验证：`python -m song_sorter --version` 输出 `专辑整理器 2.3.0`
- [x] 5.2 在 `CHANGELOG.md` 加 `2.3.0` 条目，说明图标换成"音符落进 macOS 风格文件夹"的彩色方案；验证：`head -30 CHANGELOG.md` 能看到该条目，日期与当天提交一致

## 6. 集成验证

- [x] 6.1 重新打包并核对 exe 图标；验证：`python build.py` 产出 `dist/SongAlbumSorter-2.3.0.exe`，用脚本抓取其 256 px 图标与运行期 `appicon.image(256)` 逐像素比对一致
- [x] 6.2 在真实任务栏与 Alt-Tab 里看一遍；验证：截图任务栏按钮与 Alt-Tab 缩略图，均为新图案，16 px 档不糊成色块

## Workflow follow-up

- 归档：`openspec archive app-icon-v2 --yes`，随后 `openspec validate --specs --strict` 应为 11 条需求全过（`app-icon` 仍为 6 条）
- 归档后打 tag `v2.3.0` 并推送到 GitHub 与 Gitee 两个远端
