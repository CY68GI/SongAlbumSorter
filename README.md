# 专辑整理器 · SongAlbumSorter

按歌曲内嵌的 **专辑（ALBUM）标签**，把音乐文件和配套歌词一起收进「专辑名」文件夹。
FLAC / MP3 / M4A / OGG / WAV 都支持，纯本地运行，不联网也准确。当前版本 **1.1.0**，界面有浅色和深色两种模式。

**浅色**（默认）
![浅色界面](docs/screenshot.png)

**深色**
![深色界面](docs/screenshot-dark.png)

## 安全设计

| 机制 | 说明 |
| --- | --- |
| 默认只预演 | 扫描后先列计划，磁盘一个字节都不动 |
| 逐首可控 | 复选框取消不想搬的，双击「专辑」列直接改名 |
| 可撤销 | 每次执行都写 `.song_sorter/undo-时间.json`，「撤销上次」一键还原 |
| 不覆盖 | 目标重名默认跳过，也可选自动加 ` (2)` |
| 不改名 | 只移动，不重命名音乐文件 |

## 直接使用

双击 `dist/SongAlbumSorter.exe`（单文件，免安装）：

1. 「选择…」挑一个放着散装歌曲的文件夹 —— 只看这一层，已经进子文件夹的专辑不会再被扫一次
2. 「扫描」→ 看目标文件夹那一列对不对
3. 不想搬的取消勾选，专辑名不对的双击那一格改掉
4. 「执行移动」；后悔就「撤销上次」
5. 想换配色，勾右上角「深色模式」

命令行（`python main.py` 或 `dist/SongAlbumSorter-cli.exe`）：

```bat
main.py "D:\Music"                       :: 预演，只打印计划
main.py "D:\Music" --apply               :: 真正移动
main.py "D:\Music" --undo                :: 撤销最近一次
main.py "D:\Music" --structure artist_album   :: 分成「歌手\专辑」
main.py "D:\Music" --conflict rename     :: 重名时自动加 (2)
main.py "D:\Music" --unknown skip        :: 没专辑标签的保持原地
main.py "D:\Music" --no-lyrics           :: 歌词不跟着走
main.py "D:\Music" --json                :: 输出 JSON，给脚本用
```

## 深色模式

- **怎么开**：界面右上角勾「深色模式」，整个窗口立刻换色，再点一下回到浅色。不用改 Windows 系统主题，两种模式随时切。
- **会记住**：选择写进 `%APPDATA%\SongAlbumSorter\config.json` 的 `theme` 字段（`light` / `dark`），下次打开还是上次的样子。想恢复默认，把这一项删掉或改成 `light`。
- **深色覆盖到哪**：窗口底色、表格与表头、输入的文件夹框、下拉框、复选框、滚动条、底部统计与按钮，还有 Windows 标题栏（Win10 1809+ / Win11 生效）。
- **表格状态的区分色也跟着变**：待移动（正常底色）、跳过（更深一档的底）、冲突（红调）、缺专辑名（黄调），四种状态在深色下也不会糊成一片。
- **一点小瑕疵**：Win10 只在窗口隐藏时接受标题栏深色设置，所以切换主题时标题栏会闪一下；「确认移动」「选择文件夹」这类系统对话框由 Windows 决定外观，不跟随本软件的深色模式。
- **配色代码**：两套调色板都在 `song_sorter/theme.py`，改 `PALETTES` 里的色值即可，不用碰界面逻辑。

## 整理规则

- **只看这一层**：扫描只处理所选文件夹根层的音乐文件。进了子文件夹的歌被视为已经分好类，不扫描、不显示、不参与统计——这也是后面所有流程的基础。根层扫不到东西时，界面会告诉你下面有几个子文件夹，而不是只说一句「没找到音频」。
- **专辑名**：取标签 `ALBUM`；读不到标签时解析文件名 `歌名 - 歌手`，专辑名留空 → 进「未知专辑」。不借用文件夹名当专辑名。
- **文件夹名**：Windows 非法字符换成全角（`/` → `／`，`:` → `：`，`?` → `？` …），去掉结尾的点和空格，避开 `CON/PRN/AUX` 等保留名，超长自动截断。
- **歌词跟随**：同目录下同名 `.lrc` 一定带走；同名 `.txt`（常见于转换出的歌词）也带走；没有同名的，只有一个同前缀歌词文件时才跟随。
- **同名冲突**：默认跳过并在「说明」列写原因；选「自动改名」会变成 `歌名 (2).flac`，歌词跟着改成同样的名字。

整理后大概长这样：

```
D:\Music\
├─ Time\
│   ├─ My Soul - July.flac
│   └─ My Soul - July.lrc
├─ 君の名は。\
│   ├─ なんでもないや (没什么大不了)(Movie ver.) - RADWIMPS.flac
│   └─ なんでもないや (没什么大不了)(Movie ver.) - RADWIMPS.lrc
└─ .song_sorter\undo-20261205-154433-405480.json    ← 撤销记录
```

## 从 1.1 升级到 1.2

**扫描范围变了**。1.1 可以用命令行 `--recursive` 或界面上的「含子文件夹」把子文件夹一起扫进来，1.2 只看所选文件夹的**根层**：进去一个子文件夹，就等于已经分好类，不会再被当成待办事项刷出来。两个开关都删掉了，不是默认关掉，是不存在了。

如果你以前靠递归整理深层散歌，升级后它们不会自动出现在列表里。做法是先把它们移回根层，再扫描：

```bat
move "D:\Music\杂项\*.flac" "D:\Music\"
move "D:\Music\杂项\*.lrc"  "D:\Music\"
```

脚本里还在用 `--recursive` 的，现在会在第一步报参数错误并退出（不会动任何文件），把那个参数删掉即可。旧配置里残留的 `recursive` 字段会被忽略，不用改。

撤销记录（`.song_sorter/undo-*.json`）格式没变，1.1 留下的记录照样能撤销。

## 版本控制（Git）

仓库就在项目目录里（`C:\Data\Cindy_Projects\SongAlbumSorter`），当前提交 `v1.1.0`。

- **入库的内容**：`song_sorter/` 源码、`main.py`、`tests/`、`docs/` 截图、`README.md`、`CHANGELOG.md`、`requirements.txt`、`.gitignore`、`.gitattributes`。
- **不入库**：`dist/`（exe 可随时重新打包）、`build/`、`*.spec`、`__pycache__/`、`.song_sorter/`（撤销日志属于个人曲库数据）。
- **`.gitattributes`**：源码和文档统一 LF 换行，`.bat` 用 CRLF，`png` / `exe` 按二进制处理，避免 Windows 上出现整文件「被修改」的假 diff。

常用命令：

```bat
git status                          :: 看改了什么
git diff                            :: 看具体改动
git add -A && git commit -m "说明"   :: 提交
git log --oneline --graph --decorate :: 看历史（v1.1.0 标签在这一条上）
git show v1.1.0:README.md           :: 看某个历史版本的文件
git tag                             :: 列出所有版本标签
```

想退回某个版本的代码看一眼（不会丢当前改动）：

```bat
git switch --detach v1.1.0   :: 切到 1.1.0 的代码
git switch main              :: 回到最新
```

发一个新版本：

1. 改 `song_sorter/__init__.py` 的 `__version__`；
2. 在 `CHANGELOG.md` 顶部加一条（新增 / 变更 / 修复）；
3. `python -m unittest discover -s tests` 与 `python tests/gui_check.py` 跑一遍；
4. 按下面的命令重新打包 exe；
5. `git add -A && git commit -m "1.x.x ..."`，再 `git tag -a v1.x.x -m "..."`。

## 开发

```bat
pip install -r requirements.txt
python -m unittest discover -s tests     :: 30 个单元测试
python tests/gui_check.py "D:\测试曲库"   :: 图形界面自检（会真的移动再撤销，含深色切换）
python -m PyInstaller --onefile --windowed --name SongAlbumSorter main.py
python -m PyInstaller --onefile --console --name SongAlbumSorter-cli main.py
```

代码结构：

| 文件 | 职责 |
| --- | --- |
| `song_sorter/metadata.py` | 读标签、识别音频/歌词、文件名兜底解析 |
| `song_sorter/naming.py` | 文件夹名清洗、目录层级、去重命名 |
| `song_sorter/scanner.py` | 扫描目录、配对歌词、算出每首歌的目标与状态 |
| `song_sorter/executor.py` | 执行移动、写/读撤销日志 |
| `song_sorter/cli.py` | 命令行预演/执行/撤销 |
| `song_sorter/gui.py` | Tkinter 界面 |
| `song_sorter/theme.py` | 浅色/深色配色、ttk 样式、标题栏深色 |
| `tests/test_core.py` | 命名、扫描、计划、执行/撤销、CLI 的单元测试 |
| `tests/test_theme.py` | 配色键完整性、状态标签、主题回退 |
| `tests/gui_check.py` | 手动运行的界面自检（需要桌面） |

## 已知限制

- 标签里写的是合辑（如「名侦探柯南 BEST」）时，多首单曲会进同一个合辑文件夹——这是标签的真实信息，想按单曲分就在界面里双击改专辑名。
- 只读本地标签，不做联网声纹识别；没有标签的文件需要手动命名或自行改标签。
- 目标文件夹和源文件夹建议在同一个盘，跨盘移动会慢（但能撤销）。
- 深色模式在 Windows 10 上切换时标题栏会短暂闪烁；系统确认框不跟随深色。
