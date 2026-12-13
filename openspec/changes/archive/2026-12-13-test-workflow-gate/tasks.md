# Tasks

## 1. 隔离与共享素材

- [x] 1.1 新增 `tests/fixtures.py`：从 `tests/bench_render.py` 提取 `tiny_flac`，新增 `make_case_library(folder)`（5 首、4 个目标专辑、5 个歌词、1 首无专辑标签）与 `library_fingerprint(folder)`（文件名+大小+sha256）。验证：`python -c` 生成一份曲库，`mutagen` 能读出专辑标签，`gui_check.py` 现有断言所需的形状成立。
- [x] 1.2 改造 `tests/gui_check.py`：删除 `CONFIG_FILE.unlink()`，曲库路径由参数传入（保留手工用法），开始时记录曲库指纹并在结束时断言未变化；`bench_render.py` 改为从 `tests/fixtures.py` 导入，删除重复的迷你 FLAC 构造。验证：`QT_QPA_PLATFORM=offscreen python tests/gui_check.py <临时曲库>` 输出「图形界面自检通过 ✔」，且运行前后 `%APPDATA%` 配置逐字节不变。
- [x] 1.3 给 `tests/bench_render.py` 增加 `--json` 摘要（首屏毫秒、内存 MB、涟漪/阴影帧耗时与阈值），stdout 仍保留人类可读输出。验证：`python tests/bench_render.py --count 200 --json` 返回可解析 JSON，数值与阈值字段齐全。

## 2. 快速档

- [x] 2.1 新增 `tools/verify.py`：解析 `--fast/--full/--release`（缺省 fast）、`--report PATH`，构造子进程环境（临时 `APPDATA`、离屏平台、`PYTHONPATH`），按层执行、打印 `[fast] N tests, T s, OK`、汇总失败并以退出码 0/1/2 表达结果。验证：`python tools/verify.py --fast` 跑完并显示用例数与耗时。
- [x] 2.2 在 `tests/` 新增 runner 自测：环境构造会覆盖 `APPDATA` 与 `QT_QPA_PLATFORM`、exe 冒烟前会移除离屏变量、拒绝把非 `sas_verify_*` 路径当作可写曲库、未知参数返回 2。验证：`python -m unittest tests.test_verify -v` 全部通过。
- [x] 2.3 让快速档实际执行 `python -m unittest discover -s tests`，并在失败时只打印失败用例位置、不继续后续层。验证：临时改坏一个断言后 `--fast` 以 1 退出并指出该用例，恢复后回到 0 且 270 个用例全过。

## 3. 完整档

- [x] 3.1 `--full` 在临时目录生成合成曲库（`tests.fixtures.make_case_library`），以隔离环境运行 `gui_check.py`，结束后删除曲库与临时配置，并断言真实配置与真实曲库未被触碰。验证：`python tools/verify.py --full` 输出自检检查项清单与总耗时，`%APPDATA%\SongAlbumSorter\config.json` 哈希前后一致。

## 4. 发布档

- [x] 4.1 新增 `tools/exe_smoke.py`：临时配置 + 合成曲库启动 `dist/SongAlbumSorter-<version>.exe`，用 PowerShell UI Automation 按名称触发「执行移动」，轮询断言确认按钮与「取消」按钮同时存在，`PrintWindow` 截图存档，取消后断言根目录 flac 数不变，关闭进程并清理；失败时保留截图与 UIA 树文本并以非零退出。验证：`python tools/exe_smoke.py` 通过并生成截图。
- [x] 4.2 `--release` 串联 `build.py`、`exe_smoke.py` 与 `bench_render.py --json`；打包或 UIA 不可用返回 2，断言失败返回 1；超阈值打印实测值与阈值。验证：`python tools/verify.py --release` 一次跑通，产物为 `dist/SongAlbumSorter-2.3.0.exe`。

## 5. CI

- [ ] 5.1 新增 `.github/workflows/test.yml`：`windows-latest`，push 跑 `--fast`、PR 跑 `--full`、`v*` 标签与 `workflow_dispatch` 跑 `--release`，缓存 pip，release 上传 exe 与 `build/test-report.txt`。验证：`workflow_dispatch` 触发一次，fast/full 任务结论为通过。
- [x] 5.2 在 README 的版本控制一节记录 CI 触发条件与失败含义。验证：对照 workflow 文件逐条核对触发分支与命令一致。

## 6. 文档与约定

- [x] 6.1 重写 README「开发」与「发一个版本」两节：只列 `python tools/verify.py --fast/--full/--release` 与环境要求，删除写死的用例数字；补充「修缺陷先补一个修复前会失败的回归用例」的约定。验证：全文不再出现具体用例数（如 162、270）。
- [x] 6.2 在 `CHANGELOG.md` 2.3.0 下补一条流程说明（不改变版本号），说明新增统一校验入口与隔离要求。验证：CHANGELOG 顶部条目可读，版本号仍为 2.3.0。

## 7. 收尾验证

- [x] 7.1 依次运行 `python tools/verify.py --fast` 与 `python tools/verify.py --full`，确认全绿；再手工按旧方式运行 `python tests/gui_check.py <临时曲库>`，确认向后兼容。验证：两次退出码均为 0。
- [x] 7.2 运行 `openspec validate test-workflow-gate --strict` 与 `openspec validate --specs --strict`。验证：两项均通过。
