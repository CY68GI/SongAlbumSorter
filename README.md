# 专辑整理器 · SongAlbumSorter

按歌曲内嵌的 **专辑（ALBUM）标签**，把音乐文件和配套歌词一起收进「专辑名」文件夹。
FLAC / MP3 / M4A / OGG / WAV 都支持，纯本地运行，不联网也准确。界面有浅色和深色两种模式。

![浅色界面](docs/screenshot.png)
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

1. 「选择…」挑一个放歌的文件夹（子文件夹里乱放也可以，勾上「含子文件夹」）
2. 「扫描」→ 看目标文件夹那一列对不对
3. 不想搬的取消勾选，专辑名不对的双击那一格改掉
4. 「执行移动」；后悔就「撤销上次」
5. 右上角「深色模式」勾一下，整套界面（含 Windows 标题栏）变成深色，选择会自动记住

命令行（`python main.py` 或 `dist/SongAlbumSorter-cli.exe`）：

```bat
main.py "D:\Music"                       :: 预演，只打印计划
main.py "D:\Music" --apply               :: 真正移动
main.py "D:\Music" --undo                :: 撤销最近一次
main.py "D:\Music" --recursive           :: 连同子文件夹一起扫
main.py "D:\Music" --structure artist_album   :: 分成「歌手\专辑」
main.py "D:\Music" --conflict rename     :: 重名时自动加 (2)
main.py "D:\Music" --unknown skip        :: 没专辑标签的保持原地
main.py "D:\Music" --no-lyrics           :: 歌词不跟着走
main.py "D:\Music" --json                :: 输出 JSON，给脚本用
```

## 整理规则

- **专辑名**：取标签 `ALBUM`；读不到标签时解析文件名 `歌名 - 歌手`，专辑名留空 → 进「未知专辑」。
- **文件夹名**：Windows 非法字符换成全角（`/` → `／`，`:` → `：`，`?` → `？` …），去掉结尾的点和空格，避开 `CON/PRN/AUX` 等保留名，超长自动截断。
- **歌词跟随**：同目录下同名 `.lrc` 一定带走；同名 `.txt`（常见于转换出的歌词）也带走；没有同名的，只有一个同前缀歌词文件时才跟随。
- **已就位**：文件已经在正确文件夹里就标记「=」，不会重复搬。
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
└─ .song_sorter\undo-20261205-145624-464452.json    ← 撤销记录
```

## 开发

```bat
pip install -r requirements.txt
python -m unittest discover -s tests     :: 24 个单元测试
python tests/gui_check.py "D:\测试曲库"   :: 图形界面自检（会真的移动再撤销）
python -m PyInstaller --onefile --windowed --name SongAlbumSorter main.py
python -m PyInstaller --onefile --console --name SongAlbumSorter-cli main.py
```

改动用 Git 管理（本仓库已 `git init`，`dist/`、`build/`、`__pycache__` 不入库）：

```bat
git status
git add -A
git commit -m "说明这次改了什么"
git log --oneline --graph
```

发版时：先改 `song_sorter/__init__.py` 里的 `__version__`，在 `CHANGELOG.md` 记一条，
重新打包 exe，再 `git tag v1.x.x`。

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

## 已知限制

- 标签里写的是合辑（如「名侦探柯南 BEST」）时，多首单曲会进同一个合辑文件夹——这是标签的真实信息，想按单曲分就在界面里双击改专辑名。
- 只读本地标签，不做联网声纹识别；没有标签的文件需要手动命名或自行改标签。
- 目标文件夹和源文件夹建议在同一个盘，跨盘移动会慢（但能撤销）。
