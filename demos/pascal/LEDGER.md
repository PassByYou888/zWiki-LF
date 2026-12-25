# demos\pascal 台账（zWiki-LF）

- 所属项目：zWiki-LF（Wiki 信息系统 · LingoFuse 服务，App `Wiki`，端点 `ipc:wiki`，Python / Flask + SQLite 后端）
- 建立日期：2026-12-26
- 库源码：`clients\pascal\`
- 服务端：仓库根 `<repo>`（运行数据 `<data-dir>`，由 `config\service.local.json` 或默认 `data\` 指定）

## Demo 编号

| 编号 | 目录 | 类型 | 状态 | 证据 |
|---|---|---|---|---|
| 1710 | `_1710_zWiki_Studio` | LCL GUI：浏览 / 搜索 / 编辑 / 保存修订 | 通过（2026-12-26） | `screenshots\1710_zWiki_Studio.png`（1136x799） |
| 1711 | `_1711_zWiki_Submitter` | LCL GUI：外部工具流提交台（submit / ingest） | 通过（2026-12-26） | `screenshots\1711_zWiki_Submitter.png`（1056x819） |
| 1712 | `_1712_zWiki_Review` | LCL GUI：审核工作台（submission / review） | 通过（2026-12-26） | `screenshots\1712_zWiki_Review.png`（1096x799） |

编号说明：延续 z 系列 Demo 编号序列（zCrawl 1506–1569、zASR 等 1701–1709），本项目取 1710–1712。

各 Demo 的运行日志与结果 JSON 在本地工作副本的 `Binary\`（构建产物，不随仓库提交）：`1710_zWiki_Studio_run.log` / `.json`、`1711_zWiki_Submitter_run.log` / `.json`、`1712_zWiki_Review_run.log` / `.json`。

## 验收摘要

- 1710 `--auto --base=<repo>`：`pages total=6` → 打开 `首页` r4 → `保存：updated 首页 r5` → `DEMO_OK`，截图 `True 1136x799`，列表选中项刷新为 `首页 · r5`。
- 1711 `--auto --base=<repo>`：`提交：submission #8 pending from zCrawl-LF`，`审核队列：pending=2 approved=2 rejected=4`，`DEMO_OK`，截图 `True 1056x819`。
- 1712 `--auto --id=8 --action=approve`：`审核：submission #8 approved -> 爬虫回传lingofuse-外部提交流实践-034054 r1`，`DEMO_OK`；随后 `--id=4 --action=none` 取待审核详情截图 `True 1096x799`。
- 构建：`build_demo.ps1` 输出 `BUILD_OK`，三个 exe 各约 2.9 MB（LCL 静态链接，`Binary\` 仅需 LingoFuse 4 个 DLL）。
- 服务端：`--selftest` 20/20；`tests\lf_client_smoke.py ipc:wiki` 17/17 PASS。

## 踩坑记录

- `TWIKIPage` 同时有字段与同名方法 `Summary` 时 FPC 报 `Duplicate identifier "Summary"`；最终字段改名 `SummaryText`，方法保留 `Summary`（`TWIKISubmission*` 用 `Summary_`）。
- `Length(TPascalString)` 返回类型与 `IntToStr` 重载不匹配，改用 `Content.Len`。
- `SetStatus('已' + r.Summary)` 在 `TWIKIReviewResult` 上重载歧义，显式 `.Summary.Text`。
- `WikiDemo.Kit.pas` 的 `unit` 行必须与文件名一致（从同类 Demo 模板复制后曾遗漏改名）。
- 自动模式参数写成 `--json=<path> --log=<path> --shot=<path>` 显式带值，避免裸开关被当成路径。

## 已知事项

- 1710 的示范写入会在 `首页` 末尾追加带时间戳的一行（`--append=0` 可关闭），演示库中会累计若干修订，属正常演示痕迹。
- 1712 审核人输入框宽度对 13 字符的默认审核人恰好贴边。
- 三个 Demo 截图窗口标题栏与内容均为真实 LCL 控件渲染，不含鼠标指针。