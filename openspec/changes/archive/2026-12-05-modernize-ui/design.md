# Design

## Context

`gui.py` 现在是一个 `ttk.Frame`，`pack` 两条横排（目录行、选项行）+ 一张 `ttk.Treeview` + 一条底栏，全部用 `padding=(14,12,14,10)` 顶住窗口边缘。没有标题区，版本号只在窗口标题里，深色切换是选项行最右侧的一个 `ttk.Checkbutton`。

`_render()` 的写法是 `tree.delete(*get_children())` 之后一次性 `insert` 全部行。`_update_footer()` 每次刷新都会调 `latest_journal(self.current_root)` —— 一次磁盘 `glob`。

`theme.py` 的 `PALETTES` 两种主题各有 23 个键，`apply_theme` 把颜色铺到 clam 主题的 TFrame/TLabel/TButton/TEntry/TCombobox/TCheckbutton/Treeview/Treeview.Heading/Scrollbar 上；`tree_tags` 返回五个 tag。

`executor.undo_journal` 在撤销成功且无错误时 `journal_path.unlink()`，失败时保留。所以现在"记录文件存在"就等于"还能撤销"，没有第三态。

`tests/gui_check.py` 的断言依赖三处内部契约：`app.dark_var` + `app.toggle_theme()`、`identify_column` 返回 `"#1"`、`app.undo()` 直接撤最近一次。`tests/test_theme.py` 锁死 tag 集合恰为 `{move,same,skip,conflict,warn}`、所有颜色为 6 位 hex。

动机见 `proposal.md - Why`；行为契约见 `specs/desktop-ui`、`specs/batch-workflow`、`specs/move-history`；扫描语义由前置 change `classify-by-location` 提供（`specs/library-scope`）。

## Goals / Non-Goals

**Goals:**

- 用纯 ttk 拿到"有层级、有留白、主次分明"的观感，内存增量接近零。
- 让任意规模曲库都能在单批内保持响应：插入分批、扫描分批、执行分批。
- 让"撤销第 N 次"和"某首歌去哪了"由同一个按需窗口承担，主界面不多常驻任何东西。
- 保持所有既有测试的意图不变，只改它们依赖的形态。

**Non-Goals:**

- 不引入 customtkinter、ttk-bootstrap、PyQt、WebView 或任何图片/图标资源（`desktop-ui` 的字体缺失场景已把它写成约束）。
- 不做表格虚拟化（自绘 Canvas 那张路线）。它能把 10 万行做顺，但需要自己重建选择、滚动、编辑、主题，与"不要花哨"和"少内存"两条约束都冲突。
- 不改 CLI 的批次行为：CLI 一次跑完，没有上限、没有记录窗口。
- 不改 journal 的 JSON 结构以外的兼容逻辑，不迁移旧记录文件。
- 不为记录窗口做常驻缓存。

## Decisions

### D1: 只重排结构，不换工具链

| 方案 | 观感 | 内存 | 可行性 |
| --- | --- | --- | --- |
| customtkinter | 高 | 每控件一个 Canvas + 图片资源，数百 KB 起 | 需要一个新依赖与打包改动 |
| WebView / Electron | 最高 | 几十 MB 起 | 与"不能占内存"直接冲突 |
| **纯 ttk 重排 + 新配色 + 排版节奏** | 中上 | ~0 | 只改 `gui.py` 与 `theme.py` |

选第三种。现代感的主要来源是**信息层级与留白**，不是圆角和阴影：现在的问题是"标题、路径、选项、按钮四种东西长一个样"。

### D2: 六个横区的落地方式

```
root
└ outer (ttk.Frame, padding=(16,14,16,12))          <- 唯一的 pack 容器
   ├ header  (ttk.Frame)  pack(fill=x)
   │   ├ 标题 TLabel(style="Header.TLabel")
   │   ├ 版本 TLabel(style="Hint.TLabel")
   │   └ 主题按钮 TButton(style="Ghost.TButton")    pack(side=right)
   ├ hairline (ttk.Frame, height=1, style="Hairline.TFrame")  pack(fill=x, pady=(10,12))
   ├ toolbar (ttk.Frame)  pack(fill=x)
   │   ├ Entry(folder) fill=x expand  + 选择…  + 扫描
   ├ options (ttk.Frame)  pack(fill=x, pady=(10,10))
   │   └ 结构 / 冲突 / 无标签 / 每批 [entry] 首 / 移动歌词
   ├ table   (ttk.Frame)  pack(fill=both, expand=True)
   │   ├ Treeview + 竖向 Scrollbar（去掉横向滚动条）
   │   └ 空状态 Label（place 居中，平时 place_forget）
   ├ banner  (ttk.Label, style="Banner.TLabel")      默认不 pack
   └ footer  (ttk.Frame)  pack(fill=x, pady=(10,0))
       ├ 统计 TLabel(side=left)
       └ 记录… / 打开 / 执行移动                       pack(side=right)
```

关键细节：

- `hairline` 用 `ttk.Frame(height=1)` + `pack_propagate(False)`，是 ttk 唯一便宜的分隔手段。
- 去掉横向滚动条，`minsize` 从 `880x520` 提到 `1000x560`，列宽总和按 1000 重算（`name` 320 / `album` 240 / `target` 220 / `note` 180）。省一条滚动条的纵向空间，也让"表格是主角"这件事成立。
- 主题切换按钮用 `Ghost.TButton`（无边框、透明底、hover 才显底色），避免和"执行移动"抢注意力。
- `执行移动` 用 `Primary.TButton`（accent 底 + accent_fg 字），是界面上唯一的高饱和色块。

### D3: 分批插入，不做虚拟化

```
_render():
    tree.delete(*children); row_items.clear()
    if len(items) > 400:  self._render_chunk(0)      # 每帧 100 行
    else:                 一次性插入

_render_chunk(start):
    插入 items[start:start+100]
    if start+100 < len:  root.after(1, _render_chunk, start+100)
    else:                _update_footer()
```

- 阈值 400：低于它，一次性插入在 50–120 ms 内完成，用户看不到分级；高于它，一次性插入开始能被感知。
- 每帧 100 行：`root.after(1, ...)` 让出主线程，窗口能重绘、能响应关闭按钮。总量不变（1000 行仍要约 0.6–1 s 填完），但不再是"白屏"。
- 必须有 `self._rendering` 标记：插入期间用户点了复选框或改了选项会再次调用 `refresh()` → `_render()`；不清空重入会得到重复行。重入时直接中断当前 chunk 链，从新数据重新开始。

为什么不用 Canvas 虚拟化：它要自己重建选择、键盘导航、就地编辑、主题随动，代码量翻倍，而且第一屏之后的行大部分用户根本不会滚到。分批插入把"卡死"降级成"渐进出现"，这对一次性整理工具已经足够。

#### 实测（2026-12-05，`tests/bench_render.py`）

本机：AMD Ryzen 7 5700U（8 核）/ 15.3 GB / SK hynix BC711 SSD / Windows 10 专业版 / Python 3.15.0 / Tk 9.0。曲库用 114 字节的合成 FLAC（带真实 `ALBUM` 标签，mutagen 能正常解析），Treeview 6 列、951×534 px，均取 3 次中位数。

| 扫描 | 首次 | 热态 | 读标签 |
| --- | --- | --- | --- |
| 200 首 | 424 ms | 66 ms | 45 ms（0.23 ms/首） |
| 1000 首 | 2500 ms | 285 ms | 201 ms（0.20 ms/首） |

| 插表（1000 行） | 总耗时 | 单次最长停顿 |
| --- | --- | --- |
| 一次性插入 | **46 ms** | 46 ms |
| 每帧 200 行 × 5 | 200 ms | 41 ms |
| 每帧 100 行 × 10 | 382 ms | 41 ms |
| 每帧 50 行 × 20 | 761 ms | 41 ms |

一次性插入的纯 `insert` 成本：200 行 4 ms、400 行 6 ms、1000 行 16 ms、2000 行 32 ms（线性）。含首帧重绘：1000 行 46–61 ms、2000 行 62 ms、5000 行 176 ms。**单次重绘的固定成本约 37–76 ms，与总行数无明显关系**（满 1000 行时再插 1 行、`update()` 要 76 ms；5000 行时 74 ms）；稳定后空转 `update()` 为 0 ms。

实测推翻了本节上文的两个假设：

1. **「1000 行一次性插入约 0.6–1 s」高估了一个量级** —— 实际 46–61 ms，其中 `insert` 只占 16 ms。
2. **分批不降低停顿，只拉长总时长** —— 重绘是每次 `update()` 的固定成本（约 40 ms），分批把 1 次重绘变成 N 次：1000 行按每帧 100 跑完要 382 ms，比一次性插入慢 8 倍，单帧仍有 41 ms 停顿（就是那一次重绘），把每帧行数从 100 提到 200 也降不下来。

只要单批行数受 `batch_limit`（≤ 1000）约束，最坏情况就是一次性插入 1000 行 ≈ 46–61 ms，已经落在两三帧的量级，分批在它之上只会倒扣。

### D4: 每批数量用 `ttk.Entry` + 失焦校验，不用 `ttk.Spinbox`

`ttk.Spinbox` 的增减箭头在 clam 主题下由 `arrowcolor`/`lightcolor`/`darkcolor` 三个键拼出来，深色模式里几乎不可能调到与其余控件一致，是一个显眼的破口。而 `Entry` 的颜色 `apply_theme` 已经调好了。

校验时机：`<FocusOut>`、`<Return>`、以及"取下一批之前"各一次 —— 三个入口都收敛到同一个 `batch_limit()` 方法：

```
raw = entry.get().strip()
if raw.isdigit() and 1 <= int(raw) <= 1000: return int(raw)
banner("每批数量超出范围，已按 200 处理"); entry.set("200"); return 200
```

`isdigit()` 顺带排除了 `-5`、`1.5`、`abc`、空串与全角数字（全角会走回落分支，与 spec 一致）。

### D5: 记录窗口：一个 Toplevel、两个 Treeview、每次只读一条 journal

```
Toplevel(transient=root, title="移动记录")
├ 批次表 Treeview   (时间 / 文件数 / 体积 / 状态)   <- list_journals() + 读每条的头部
├ 明细表 Treeview   (文件 / 去向)                  <- 选中时按需 json.load 一条
└ [撤销这一批] TButton                              <- 仅当选中批次未撤销且非 busy
```

- 打开时只读每条 journal 的 `time`、`moves` 长度与 `undone_at`。为了少读磁盘，先 `json.load` 全量：一条 1000 文件的 journal 约 150 KB，解一次不到 10 ms，没必要再抽头部索引。
- 明细在选中时才填充，且只保留当前一条的解析结果（`self._detail_moves`），关窗即弃。内存是 O(1 批)，不是 O(全部历史)。
- 窗口关闭 `destroy()`，不复用、不缓存。**主题切换时若记录窗口开着，直接关掉它** —— 让一个按需窗口跟着重刷 `tree_tags` 和 12 个 style 是纯负担，而用户重启一次窗口的成本只有一次点击。
- 撤销按钮复用现有的 `_run_task` + `undo_journal`，走同一条模态确认。

选这个形态而不是下拉菜单：`move-history` 的"查看逐首去向"和"选批次撤销"是同一份数据的两个视图，拆成两个入口就会有两条通往同一操作的路径。

### D6: journal 从"存在即可撤销"变成"记录 + 撤销标记"

`executor.py` 三处改动，都很小：

| 位置 | 现在 | 改成 |
| --- | --- | --- |
| `undo_journal` 成功分支 | `journal_path.unlink()` + 尝试删空目录 | 写入 `undone_at`，保留文件 |
| `latest_journal` | 返回最新一条（不论状态） | 返回最新一条**未撤销**的 |
| 新增 | — | `journal_summary(path)`：读一条的 time/文件数/总体积/undone_at |

旧记录没有 `undone_at` 键，`data.get("undone_at")` 为 `None` 即"未撤销"，不需要迁移（`specs/move-history` 的最后一个需求）。

**为什么保留而不是删除**：用户要求"根据记录选择撤销第几次"，记录删掉就没了选择依据，也看不到"这首歌去了哪"。代价是 `.song_sorter/` 会一直增长 —— 1000 文件一批约 150 KB，100 批约 15 MB。这个量对一个音乐库可以忽略，且记录窗口显示条数与总占用可以让用户自己判断要不要清。不做自动清理：任何"悄悄删掉历史"的策略都会在某一天删掉用户想撤销的那一批。

`--undo`（CLI）保持"最近一次未撤销"的语义，与 `latest_journal` 改法自然一致。

### D7: `gui_check.py` 的四处硬编码改为接口

| 现在 | 改成 | 原因 |
| --- | --- | --- |
| `app.dark_var.set(True); app.toggle_theme()` | `app.set_theme(theme.THEME_DARK)` | 复选框被按钮取代，`dark_var` 不再存在；`set_theme(name)` 是幂等的明确接口 |
| `identify_column(x) == "#1"` | 模块级 `COL_SELECT = "sel"` + `_column_of(event.x)` 转成列标识 | `#n` 是列顺序的隐式编码，一改版面就错位 |
| `values[4]` 取目标文件夹 | `app.column_value(iid, COL_TARGET)` | 同上 |
| `app.undo()` | 记录窗口里选批次 + 撤销 | 撤销入口搬进窗口 |

`toggle_theme()` 保留为 `set_theme` 的便捷包装（键盘快捷键与将来可能的双击标题区可用），但它内部不再读任何 `tk.Variable`。

`test_theme.py` 三处跟着改：tag 集合断言去掉 `same`；颜色必须 6 位 hex 的规则不变（新 token 也用 hex）；`tree_tags` 每一项仍有 `background` 与 `foreground`。

### D8: 空状态与提示条都做成"默认不存在"

两者都用 `pack_forget()` / `place_forget()` 起步，有内容才显示：

- 空状态：一个 `ttk.Label` 作为表格容器的子控件，`place(relx=0.5, rely=0.45, anchor="center")`；有结果时 `place_forget()`。文案内容由 `library-scope` 规定（"本层没有未分类的音乐"+"子文件夹里有 N 个"）。
- 提示条：`ttk.Label(style="Banner.TLabel")`，`show_banner(text)` 时 `pack(fill=x)`，`clear_banner()` 时 `pack_forget()`。首次显示后 `root.after(6000, clear)` 自动消失 —— 一条只关于"某个输入回落了"的信息不值得永久占一行。

这条决定了 `desktop-ui` 里"轻量提示不打断操作"的实现方式：弹窗只剩两处（执行确认、撤销确认）。

### D9: DPI 缩放在 `_setup_style` 之前执行，尺寸显式乘系数

```
scale = root.winfo_fpixels("1i") / 72.0      # 100% 时 ≈ 1.33，与 tk 默认一致
root.tk.call("tk", "scaling", scale)
rowheight = int(round(26 * scale / 1.3333))  # 相对 100% 基准
```

字体本身由 tk scaling 带动，但 `Treeview` 的 `rowheight` 与各 style 的 `padding` 是像素值，不乘就会在 150% 下把 10 号字压进 26 px 里截断。`winfo_fpixels("1i")` 在 100% 屏上等于 96，96/72 → tk 自己也会算出同样的 scaling，所以 100% 下这个改动是空操作。

### D10: 主题 token 与新增样式

新增 5 个键（两种主题都要有，否则 `test_theme` 的"键集合相同"断言会挂）：

```
hairline / primary / primary_hover / primary_fg / danger_fg
```

删除 1 个键与 1 个 tag：`same_fg`、`tree_tags["same"]`（四状态之后不可达，见 `classify-by-location` 的 D2）。

新增 style 名：`Header.TLabel`、`Card.TFrame`（表格外框）、`Hairline.TFrame`、`Ghost.TButton`、`Primary.TButton`、`Banner.TLabel`、`Footer.TLabel`、`Status.TLabel`（disabled 态用 muted）。

`Primary.TButton` 需要 `map` 出 `disabled` 时的去饱和底与 `active` 时的 `primary_hover`；clam 的 `TButton` 有 `lightcolor`/`darkcolor` 两个参与绘制边框的键，必须显式设成同一个值，否则主色按钮四周会出现一圈浅色描边。

### D11: 批次泵的时序与防重入

```
apply() -> 确认 -> _run_task(execute_plan) -> _on_applied
_on_applied: 写 journal -> banner("已移动 N 首，继续下一批…") -> next_batch()
next_batch():  busy guard; _run_task(scan_folder) -> _on_scanned
_on_scanned:  items = make_items(...); refresh()
              if 无可行动: self._empty_batches += 1
                           if >= 3: banner("本层没有未分类的音乐了"); stop
              else:        self._empty_batches = 0
```

`_empty_batches` 在用户手动点「扫描」或换文件夹时归零 —— 手动操作意味着用户重新开始，不该沿用自动续批的计数。

`_run_task` 已经存在，两条线程链路不新增线程模型，只是把一个后台任务接在另一个的后台任务回调后面。

### D12: 版本与截图

版本号在 `song_sorter/__init__.py`（当前 `1.1.0`）→ `1.2.0`。两张截图必须在界面改造完成后重拍，旧图会与新版面矛盾，而 README 正文引用了它们。

### D13: 批次上限落在扫描层，只读前 N 个文件的标签

上限如果做在界面层（扫全部、再截取前 N 个），就会让 5000 首的根层在每一次取批时把 5000 个文件的标签全读一遍 —— 读标签（mutagen 打开文件）是整条链路里最贵的一步，上万首要几十秒。

所以 `scan_folder` 加一个可选参数：

```
paths = sorted(_iter_files(folder), key=lambda p: p.name.lower())   # 只取路径，很便宜
if limit: paths = paths[:limit]                                      # 在 read_metadata 之前截断
for media in paths: ... read_metadata(media) ...
```

路径列表本身就是 5000 个 `Path`，瞬时占用约 0.5 MB，排序成本可忽。真正的成本在 `read_metadata`，而它只对本批那 N 个文件执行。

- 参数默认为 `None`（不限），所以 `cli.py` 与现有测试不需改动。
- 截断发生在读取标签之前，因此“每批 200”同时也限制了单次扫描的耗时，不只是行数。
- 排序后截取意味着“取前 200 个”是按文件名顺序稳定的，同一批重复扫描得到同一集合，不会来回振荡。
- 分母（根层音频总数）用同一个 `_iter_files` 再数一遍得到 —— 只列目录项、按扩展名过滤，不读任何标签，上万文件也在几十毫秒内。

## Risks / Trade-offs

- **[1000 行总插入时长不变]** 分批只解决"卡死"，不解决"慢"。→ 阈值与每帧行数写成模块级常量，实测后可直接调；若实测 1000 行超过 1.5 s，优先减少每帧行数而不是改阈值。
- **[上限只在扫描层截断]** 被截掉的文件不会出现在表格里，用户可能以为它们被漏掉了。→ 统计区显式区分"本批"与"根层总数"：扫描后一次性 `iterdir()` 数出根层音频总数并显示"本批 200 / 根层共 1200"，下一批的提示也带这个分母。
- **[分批与刷新重入]** 插入途中用户点复选框会触发 `refresh()`，若不加标记会出现重复行或空白表格。→ `_rendering` 标记 + 中断旧链；`gui_check` 增加一条"扫描后立刻点复选框"的用例。
- **[记录文件无限增长]** 100 批约 15 MB。→ 记录窗口显示条数与占用；README 说明 `.song_sorter/` 可手动清理；不做自动删除（会删掉用户还想撤销的历史）。
- **[撤销标记写失败]** 撤销已经把文件搬回去了，但写 `undone_at` 时磁盘出错。→ 标记写失败只记一条错误、不改变"已还原 N 个文件"的事实，下次打开该批次仍显示可撤销（再次撤销会全部命中"落点不存在"而被跳过，不会破坏数据）。
- **[记录窗口与主题切换]** 开着记录窗口时切主题。→ 直接关闭该窗口，不做跨窗口重刷。
- **[`test_theme` 与 `gui_check` 的形态耦合]** 两者都断言内部细节。→ 只改它们依赖的形态（tag 集合、列标识、主题接口），断言意图全部保留；不为通过测试而放宽断言。
- **[去掉横向滚动条后极端窄窗口]** `minsize` 提到 1000 已覆盖；但用户若把系统字体调到很大，列可能仍溢出。→ 列宽 `stretch` 保持开启，`minwidth` 设为各自宽度的 60%，让窗口能靠压缩列宽硬撑。

## Migration Plan

无序数据迁移。发布顺序：`classify-by-location` 先合并（提供四状态与 `count_subfolders`），再合并 `modernize-ui`，两者一起以 1.2.0 发布。

用户侧：`.song_sorter/undo-*.json` 照常可用；旧记录的撤销方式从"点撤销上次"变成"打开记录 → 选批次 → 撤销"，行为等价且更强。`config.json` 新增 `batch_limit`（缺键即 200），`recursive` 键由前置 change 忽略。

回滚：`git revert`。旧版代码读新版 journal 时只取 `root`/`moves`，未知的 `undone_at` 字段被忽略，撤销后照旧删除记录文件 —— 回滚不会因为新字段而坏掉。

## Open Questions

**1. 分批渲染还要不要做（1.3 / 4.1 的实测结论）—— 待定**

按 `specs/desktop-ui` 原样实现，得到的是一段更慢的代码。实测（数据见 D3）：一次性插入 1000 行 46–61 ms；每帧 100 行分批合计 382 ms，单帧停顿仍有 41 ms。重绘是每次 `update()` 的固定成本（约 40 ms），分批只是把 1 次重绘变成 N 次；而 `batch_limit` 硬上限 1000 已经把单次渲染钉在 ≤1000 行。

2026-12-05 决定：**本次按 spec 原样实现**（`RENDER_BATCH_THRESHOLD=400`、`RENDER_CHUNK=100`），不改需求，先把界面跑起来再看观感。若后续决定改，需要同步改 `specs/desktop-ui` 的「大结果分批渲染」需求、D3 的结论，以及任务 4.1 / 4.3（重入用例届时失去意义）。

其余都可实现时定：新增 5 个 token 的具体色值（要求与现有 `accent`/`border` 同一套明度关系）、字号与间距的最终取值、`banner` 自动消失的秒数。这些只影响观感细节，不改变 spec、方案或任务拆分。
