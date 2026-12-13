# Design

## Context

现状与约束（动机见 proposal.md）：

- 270 个用例全部按 `unittest` 编写，`discover -s tests` 可直接发现；`tests/` 没有 `__init__.py`，按命名空间包运行。
- 每个测试文件自己 `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")`，但 `tests/gui_check.py` 与 `tests/bench_render.py` 仅部分覆盖。
- `song_sorter/qgui.py` 在模块导入时求值 `CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "SongAlbumSorter"`，因此配置目录无法在进程内替换，必须在子进程启动前设好环境变量。
- `tests/gui_check.py` 会 `CONFIG_FILE.unlink()`，并断言外部曲库"正好 5 首、3 批"，结束后才恢复；`tests/bench_render.py` 自带一份 `tiny_flac` 生成器，与 `gui_check.py` 重复。
- 打包由 `build.py` 完成，产物为 `dist/SongAlbumSorter-<version>.exe` 与 `-cli.exe`；仓库没有 CI 配置。
- 已有可复用能力：`tests/test_hidpi.py` 用子进程跑 150% 缩放（环境变量必须在 `QApplication` 前设置的先例）；`tools/shots.py` 用离屏平台出图；手工验证 exe 时已跑通过 ctypes `PrintWindow` 截图与 PowerShell UI Automation 调用按钮。

## Goals / Non-Goals

**Goals:**

- 一条命令得到可信的"能不能提交/发版"结论，且结果不依赖某台机器的曲库或配置。
- 测试跑完不留副作用：配置、曲库、临时目录都恢复或删除。
- 打包产物有一次真实的、可重复的冒烟，而不是靠人眼看。
- 文档只承诺命令，不承诺数字。

**Non-Goals:**

- 不迁移到 pytest，不引入 coverage 门槛，不做视觉快照回归。
- 不自动打 tag、不自动上传 GitHub/Gitee Release（`tools/gitee_release.py` 保持现状）。
- 不支持 Linux / macOS 运行；Windows 是唯一目标平台。
- 不改 `song_sorter/` 运行时行为，不改 exe 命名与打包参数。

## Decisions

### D1. 入口是一个薄 runner，层内仍是子进程

`tools/verify.py` 只做编排：准备环境 → 按层启动子进程 → 汇总结果。三档：

| 档位 | 内容 | 目标耗时 |
|---|---|---|
| `--fast`（默认） | 全部 `unittest`（核心、主题、布局、图标、组件、CLI、HiDPI） | < 60 s |
| `--full` | fast + 合成分库上的 `gui_check.py` | < 3 min |
| `--release` | full + `build.py` + `exe_smoke.py` + `bench_render.py` | 本机决定 |

用 `subprocess` 而不是 `unittest` in-process 的理由：Qt 的 `QApplication` 单例、主题登记表、配置模块的导入期求值都会跨用例串状态；子进程还能让"测试污染了环境"这类问题直接暴露成进程边界。代价是每个子进程约 0.5 s 启动开销，三档都在可接受范围。

备选：pytest + fixture + marker。功能更强，但要重写 270 个用例的组织方式，收益与风险不成比例。

### D2. 隔离靠环境变量，不靠测试自觉

runner 在启动子进程前构造环境：

- `APPDATA` → 本次运行的临时目录（`tempfile.mkdtemp(prefix="sas_verify_")`），使 `CONFIG_DIR` 落到临时位置；
- `QT_QPA_PLATFORM=offscreen` → 除 exe 冒烟外的所有子进程；
- `PYTHONPATH` → 仓库根，保证 `python tests/gui_check.py` 与 `python -m unittest` 等价。

runner 退出时 `shutil.rmtree` 临时根；不读写真实 `%APPDATA%`。`gui_check.py` 删除 `CONFIG_FILE.unlink()`，改为"配置目录由环境决定"，并断言退出前配置与曲库均未变化（曲库用文件数 + 内容哈希对比）。

备选：给应用加 `SAS_HOME`/`--data-dir` 覆盖。更显式，但要改运行时模块，违背"不动运行时"的边界；环境变量在本项目已足够。

### D3. 合成曲库由共享 fixtures 生成

新增 `tests/fixtures.py`：

- `tiny_flac(album, artist, title)`：从 `bench_render.py` 提取，114 字节级，`mutagen` 可正常读标签；
- `make_case_library(folder)`：生成 5 首、4 个目标专辑、含 5 个歌词文件、1 首无专辑标签，正好满足 `gui_check.py` 现有断言（可整批移动分 3 批）；
- `library_fingerprint(folder)`：文件名 + 大小 + sha256，用于"跑完恢复原状"的断言。

`gui_check.py` 与 `bench_render.py` 改为从这里导入，删除两份重复实现。

### D4. `gui_check.py` 接受由 runner 传入的曲库

保留现有位置参数（向后兼容手工运行），新增行为：路径缺省时报错并提示用 runner；不再假定"用户的真实曲库"。断言里的 `assert n == 5` 等保持，因为 fixtures 保证形状；若未来形状变化，改 fixtures 而不是改断言。

### D5. 打包冒烟用 UI Automation 驱动，截图留证

`tools/exe_smoke.py` 流程：

1. 建临时 APPDATA 与临时曲库，写一份指向曲库的 `config.json`（浅色主题）；
2. 以干净环境启动 `dist/SongAlbumSorter-<version>.exe`（显式移除 `QT_QPA_PLATFORM`，否则窗口不会真正出现）；
3. 用 PowerShell `UIAutomationClient` 按窗口标题找到窗口，按名称 `执行移动` 找到主操作并 `Invoke()`；
4. 轮询 UIA 树，断言同时存在名为 `执行移动` 的确认按钮与名为 `取消` 的按钮，且窗口标题元素可见；用 ctypes `PrintWindow` 保存截图到 `build/test-artifacts/`；
5. `Invoke()` 取消按钮，断言曲库根目录 flac 数与启动前一致，窗口恢复；
6. 关闭进程（`WM_CLOSE`，超时再 `TerminateProcess`），清理临时目录；失败时保留截图与 UIA 树文本作为诊断。

只用系统自带 PowerShell + ctypes，不新增依赖。备选：`pywinauto`（新增依赖、版本漂移）、纯 COM via ctypes（实现复杂、易错）、模拟鼠标坐标（受窗口位置与 DPI 影响，且会动用户光标），均不采用。

### D6. 性能基准输出机器可读摘要

`bench_render.py` 增加 `--json`：输出 `{first_paint_ms, memory_mb, ripple_ms, shadow_ms, limits:{...}}`，阈值仍是现有常量（内存 10 MB、首屏 300 ms）。runner 解析 JSON 判定，不再用正则抓 stdout。`--release` 里基准失败即整档失败。

### D7. CI 单工作流、三触发

`.github/workflows/test.yml`：

- `push` → `--fast`；
- `pull_request` → `--full`；
- `push` 标签 `v*` 与 `workflow_dispatch` → `--release`，上传 exe 与 `build/test-report.txt` 为 artifact；
- 全部 `runs-on: windows-latest`，`pip` 缓存 `requirements.txt`。

exe 冒烟不进每 PR 门禁：托管 runner 的桌面会话与 UIA 稳定性未验证，避免把发布档变成随机红灯。备选：self-hosted Windows runner 上全量跑；列入后续观察项。

### D8. 报告与退出码

- 每层结束打印 `[fast] 270 tests, 24.3 s, OK`；
- 失败打印失败用例的 `file:line` 与首行断言信息；
- `--report <path>` 写同样的文本；
- 退出码：0 全过；1 测试失败；2 环境/打包错误（例如 exe 未生成、UIA 不可用）。

## Risks / Trade-offs

- **UIA 在托管 runner 上不可用** → 发布档只在本机或手动触发执行；失败时明确报 "UIA unavailable" 并以 2 退出，绝不静默跳过。
- **offscreen 渲染与真实窗口存在差异**（本次对话框问题正是真实窗口才暴露） → 冒烟走真实 exe；界面自检继续保留可见性断言；`tools/shots.py` 仍可人工出图对比。
- **性能阈值受机器影响** → 阈值不放宽；发布档在固定开发机或后续 self-hosted runner 上跑；CI 的 release job 若抖动，先降级为手动触发而不是改阈值。
- **临时 APPDATA 路径较长** → 曲库与配置都放在 `tempfile.gettempdir()` 下的短前缀目录，避免 Windows 260 字符限制。
- **子进程环境泄漏** → runner 显式复制并清理环境，特别是 exe 冒烟前必须 pop `QT_QPA_PLATFORM`；每条环境构造都有单元测试。
- **gui_check 仍会真的移动文件**（在临时曲库上） → 只跑在 `sas_verify_*` 目录，runner 校验路径前缀后再执行，防止参数误传真实曲库。

## Migration Plan

1. 先落 `tests/fixtures.py` 与 `gui_check.py` 隔离改造，验证现有 270 用例与自检结果不变；
2. 再加 `tools/verify.py` 的 fast/full 两档并接入文档；
3. 补 exe 冒烟与 `--release`，在本机跑通一次完整发布档；
4. 最后加 CI workflow；首次运行以 `workflow_dispatch` 验证。
5. 回滚：workflow 文件与 `tools/verify.py` 均可整体删除，`gui_check.py` 的位置参数保持兼容，不影响手工流程。

## Open Questions

- CI 平台是否为 GitHub Actions（公开仓库）仍待确认；若为 Gitee，workflow 文件需换一套语法，`verify.py` 契约不变。
- 托管 runner 上 UIA 冒烟的稳定性需实测一次后再决定是否升级为每标签必跑。
