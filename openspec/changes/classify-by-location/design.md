# Design

## Context

`scan_folder(folder, recursive=False)` 用 `folder.glob("*")` 或 `folder.rglob("*")` 取候选；`_index_lyrics` 用同一开关建歌词索引；界面把开关暴露为「含子文件夹」复选框，CLI 暴露为 `--recursive`。

`refresh_plan` 的状态判定里有这么一段：

```
if item.track.path.parent == target_dir and item.track.path.name == target_file.name:
    item.status = STATUS_SAME
```

其中 `target_dir = root / 专辑名`。`item.track.path.parent` 在非递归模式下恒等于 `root`，而 `target_dir` 至少比 `root` 深一层 —— 所以 `STATUS_SAME` 只可能在递归模式下命中（文件已经在 `root/专辑名/` 里）。扫描范围一旦固定为根层，这个状态就永久不可达。

`Track.source` 目前有四种取值：`filename` / `folder` / `none` / 元数据来源。其中 `folder` 专门用于"递归模式下借用父文件夹名当专辑名"。

动机见 `proposal.md - Why`，行为契约见 `specs/library-scope/spec.md`。

## Goals / Non-Goals

**Goals:**

- 让"什么算已经整理好"由文件位置决定，并且这条规则在代码里只有一个落点。
- 让状态集合与扫描范围保持一致：不可能出现就不该存在。
- 保持移动、撤销、命名、元数据读取四块逻辑完全不变 —— 这个 change 只动"扫什么"和"怎么标状态"。
- 为界面重构（后续的 `modernize-ui`）留一个干净的语义地基：四状态、无递归、无"已就位"。

**Non-Goals:**

- 不做任何界面布局调整。`gui.py` 在这个 change 里只做去掉复选框与 import 的最小配合改动。
- 不引入批次上限、不做分批渲染、不建记录窗口 —— 这些属于 `modernize-ui`。
- 不迁移或清理旧配置文件里的键。
- 不改 journal 格式，不改撤销行为。
- 不为"根层之外的未分类歌"提供兜底入口。这是被明确接受的损失，见 Risks。

## Decisions

### D1: 删除 `recursive` 参数，而不是保留它永远传 `False`

保留 `recursive: bool = False` 可以让调用方零改动，但它会变成一个**假选项**：没有任何调用方会传 `True`，而读到这个签名的人会以为递归还是可用能力。同理 `--recursive` 必须从 CLI 消失 —— 留着它接受一个被忽略的参数，比报参数错误更糟。

- 备选：保留参数并 `assert not recursive` 抛出明确错误。拒绝理由：内部库没有兼容性负担，多一条永不可达的错误路径只是噪音。
- 后果：`scan_folder`、`_iter_files`、`_index_lyrics` 三处签名都要改；`tests/test_core.py` 的递归用例删除。

### D2: 删除 `STATUS_SAME` 常量与相关分支，而不是保留为不可达代码

保留它的唯一价值是"万一以后又支持递归"。但那时候的语义更可能变成另一种东西（例如"部分归档"），沿用旧常量反而会误导。

删除清单是机械的、可枚举的：

| 位置 | 改动 |
| --- | --- |
| `scanner.py` `STATUS_SAME` 常量 | 删除 |
| `scanner.py` `refresh_plan` 的 same 分支 | 删除 |
| `scanner.py` `summarize` 的 `same` 计数键 | 删除 |
| `cli.py` `STATUS_MARK["same"]` | 删除 |
| `cli.py` 摘要里的"已就位" | 删除 |
| `gui.py` `STATUS_TEXT` / `_row_tags` 的 same 分支 | 删除（本 change 只删分支，不重排界面） |
| `theme.py` `tree_tags` 的 `"same"` 项 | 本 change 保留不动，由 `modernize-ui` 连同 `same_fg` 一起删 |

最后一行是刻意的：`tests/test_theme.py` 断言 tag 集合恰好是五个，如果在这个 change 里删掉 `same` tag，一个纯语义 change 就会连带打挂主题测试。tag 集合与调色板键的删除留给 `modernize-ui`，因为它本来就要改配色。这个 change 只让 GUI 不再产生 `same` 标签即可 —— 有一个永远不会被使用的 tag 是良性的。

### D3: `Track.source == "folder"` 的死路径一并删除

`source` 的 `folder` 取值只服务于"递归时借用父文件夹名"。删除之后该分支不可达，`scan_folder` 的缺标签处理会塌缩成一条路径：`album = UNKNOWN_ALBUM`、追加"缺少专辑标签"警告、`source = "none"`。

`source` 字段本身保留 —— 界面和 JSON 输出仍用它区分"标签来自文件"还是"来自文件名推断"。

### D4: 状态判定顺序保持不变

`refresh_plan` 的判定顺序现在是：无标签保持原地 → 批内同名 → 已在目标位置 → 目标已存在 → 待移动。删掉"已在目标位置"这一格后剩余四项顺序不变。

理由：顺序决定结果。例如"批内同名"必须早于"目标已存在"，否则两个抢同一名字的文件会各自去查磁盘，得到与彼此无关的结论。这个 change 不动顺序，避免把语义变更和重构混在一起。

### D5: 空状态需要的子文件夹数量，用一个独立的轻量函数取

空状态要显示"子文件夹里有 12 个文件夹"。三种供数方式：

| 方案 | 代价 |
| --- | --- |
| `scan_folder` 返回 `(tracks, subfolder_count)` | 改坏三个调用方与四个测试的返回值形状 |
| 在 `Track` 列表上推算 | 递归没了，推不出来 |
| 新增 `count_subfolders(folder) -> int` | 一次 `iterdir()`，只在结果为空时调用 |

选第三种。它只在空结果路径上被调用一次，成本是 `iterdir()` 一次，而且不改变任何既有签名。实现时统计"是目录且不以 `.` 开头"的条目数（与 `_iter_files` 排除隐藏项的口径一致）。

### D6: 旧配置里的 `recursive` 键静默忽略

`%APPDATA%\SongAlbumSorter\config.json` 里可能有 `"recursive": true`。读取端不再认识这个键（`_apply_config` 里那行删掉），保存时也不写回，于是它自然从下一次保存起消失。

不做显式删除、不加迁移提示：用户不会因为一个已失效的布尔值遇到任何问题，而主动去改用户配置文件的收益为零。旧版本回退时该键若还在，行为会还原成"递归"，属于可接受的回退不一致。

### D7: 本 change 附带文档,而不是留给界面 change

`README.md` 的四处错话全部由扫描语义造成，不是界面造成的。放在同一个 commit 里，语义和描述一起变；否则会有一段时间文档在教用户"勾上含子文件夹"，而程序里没有这个复选框。

## Risks / Trade-offs

- **[历史用法被打断]** 有用户把未分类的散歌放在 `根层/某文件夹/` 里，靠 `--recursive` 整理。升级后这些歌不再被看到，且程序会说"本层没有未分类的音乐"。→ 缓解：空状态必须解释原因并给出子文件夹数量（spec 已固化）；README 增加"升级说明"段落；CHANGELOG 标 **BREAKING** 并给出操作建议（先把要整理的歌移到根层）。
- **[无法从界面回到旧行为]** 没有开关，就不能临时递归一次。→ 这是刻意的：一个能打开递归的开关会立刻带回"已就位"这个不可行动的状态。需要整理深层文件时的正确做法是先移动上来。
- **[`theme.py` 留下死 tag]** `tree_tags` 里仍有 `same`，本 change 之后没有任何代码会产生它。→ 由 `modernize-ui` 删除；在 tasks 里明确标注，避免变成永久垃圾。
- **[测试覆盖下降]** 删掉递归用例后，"借用文件夹名"和"递归越界"这些场景没有替代。→ 新增两个用例：根层扫描不进入子目录（用嵌套结构断言候选数为 0）、根层文件缺标签不借用任何文件夹名。
- **[配置键残留]** 见 D6。→ 接受。

## Migration Plan

无数据迁移。`.song_sorter/undo-*.json` 格式不变，历史记录照常可撤销。

部署顺序：随 1.2.0 一起发布（与 `modernize-ui` 同一版本），CHANGELOG 顶部单列 BREAKING 小节。

回滚：`git revert` 即可。旧配置里的 `recursive` 键未被删除，回退后若该键为 `true`，行为会还原为递归整理；否则需要用户手动设回。

## Open Questions

无。遗留的实现细节（`count_subfolders` 的具体命名、空状态文案的确切措辞）不影响 spec、方案或任务拆分，可在实现时决定；空状态的实际呈现由 `modernize-ui` 落地。
