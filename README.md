# zWiki-LF

**面向 Z 系与 Pascal 生态的本地 Wiki 信息系统：浏览器里编辑内容、每次保存生成可对比的修订记录；外部工具流（爬虫、远程脚本、其它 LingoFuse 服务、Pascal 客户端）通过 LingoFuse 提交条目进入审核队列，由人工批准入库或驳回。**

zWiki-LF 是 z 系列独立仓库。服务端是一个常驻 Python 进程（`App Wiki`，端点 `ipc:wiki`），内置 Flask 本地 Web UI（默认 `http://127.0.0.1:8790/`）与 SQLite 存储，对外同时暴露 19 个 LingoFuse API 与一组 HTTP JSON API：`wiki.info`、`wiki.health`、`wiki.ping`、`wiki.bye`、`wiki.shutdown`、`wiki.get`、`wiki.list`、`wiki.search`、`wiki.put`、`wiki.delete`、`wiki.submit`、`wiki.ingest`、`wiki.submissions`、`wiki.submission`、`wiki.review`、`wiki.history`、`wiki.diff`、`wiki.stats`、`wiki.recent`。

内容的编辑改造体系由三层组成：**页面**（标题、slug、Markdown 正文、摘要、分类、标签、保护标记）、**修订**（每次保存追加一条 `rN`，支持历史列表、任意两版 unified diff、回退生成新修订）与**审核队列**（外部提交先进入 `pending`，批准后新建页面或按 `attach_mode` 追加/替换到既有页面，驳回只改状态不动页面）。所有写操作记录在活动流，可在 Web 的「最近更改」、`wiki.recent` 与 Pascal 审核工作台中回溯。

协议与语言无关：服务端返回统一 JSON envelope，Pascal 客户端由 7 个 `Wiki.*.pas` 单元组成，并附带 3 个真实运行的 Lazarus/FCL 图形 Demo：1710 桌面工作台、1711 外部工具流提交台、1712 审核工作台。后续接入 C++、Go、Rust、C# 等语言时，只需实现同一套 JSON envelope 即可。

## 本版本验证结果

以下数字均来自 2026-12-26 在单台 Windows x64 机器上的真实运行：

- `python wiki_lf_service.py --selftest` → `SELFTEST OK passed=20/20`，覆盖种子页面、提交、去重、审核建页、编辑修订、历史、diff、搜索、批量 ingest、回退、删除与 Web 路由（含 `/feed.xml`、`/llms.txt`）。
- `python tests\lf_client_smoke.py ipc:wiki` → `SMOKE PASS passed=17/17`，走真实 `ipc:wiki` 端点覆盖 info、health、ping、get、list、search、put、history、diff、submit、submissions、submission、review、ingest、stats、recent、delete。
- Web UI 11 张真实截图（浅色 / 深色）全部来自运行中的本地服务：首页、页面渲染、编辑实时预览、审核队列、审核详情、修订历史、diff、搜索、最近更改。
- Pascal Demo 1710 `--auto`：`pages total=6` → 打开 `首页` r4 → `保存：updated 首页 r5` → `DEMO_OK`，截图 `True 1136x799`。
- Pascal Demo 1711 `--auto`：`提交：submission #8 pending from zCrawl-LF` → `DEMO_OK`，截图 `True 1056x819`。
- Pascal Demo 1712 `--auto --id=8 --action=approve`：`审核：submission #8 approved -> 爬虫回传lingofuse-外部提交流实践-034054 r1`、`DEMO_OK`；`--id=4 --action=none` 取待审核详情截图 `True 1096x799`。
- FPC 3.2.2 + Lazarus `lazbuild` 编译 1710 / 1711 / 1712 三个工程均通过，`build_demo.ps1` 输出 `BUILD_OK`，三个 exe 各约 2.9 MB。
- `python -m compileall src wiki_lf_service.py wiki_cli.py` 通过。

## 环境要求

- Windows x64（Web UI、LingoFuse 服务与 Pascal 客户端均在此验证；Python 核心代码为纯标准库 + Flask，可移植）。
- Python 3.11–3.14 之一，`pip install -r requirements\runtime.txt`（Flask、Werkzeug、markdown-it-py）；本版本在 Python 3.14 上验证。
- LingoFuse 运行时：Python 侧 `lingofuse` 包（本机安装，非必需仅 `--web-only` 时不需要）；原生侧 4 个 DLL（`LingoFuse64.dll`、`z_ipc_64.dll`、`mimalloc64.dll`、`mimalloc-redirect.dll`）放入 `deploy\`，不提交进 Git。
- 编译 Pascal 需要 Lazarus 2.x（FPC 3.2.2）、Z 核心单元（`Z.Core` 等，来自本机核心库，编译期复制到 `demos\pascal\Temp\zcore`，不随仓库分发）。

## 快速开始

1. **安装 Python 依赖**：
   ```powershell
   python -m pip install -r requirements\runtime.txt
   ```
   把 4 个 LingoFuse DLL 复制到 `deploy\`（不使用 LingoFuse 时可跳过，改用 `--web-only`）。
2. **启动服务**（默认同时起 Web UI 与 `ipc:wiki` 端点）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\start_service.ps1
   # 或前台：python wiki_lf_service.py
   ```
   首次启动会在 `data\wiki.db` 写入 5 个种子页面与 1 条示例待审核提交。本机目录、端口与令牌可在 `config\service.local.json` 覆盖（已在 `.gitignore` 中）。
3. **打开 Web UI**：`http://127.0.0.1:8790/`；健康检查 `http://127.0.0.1:8790/api/health`。
4. **自检与冒烟**：
   ```powershell
   python wiki_lf_service.py --selftest
   python tests\lf_client_smoke.py ipc:wiki
   ```
5. **命令行使用**（`wiki_cli.py` 直接读写同一 SQLite 库，无需服务在跑）：
   ```powershell
   python wiki_cli.py list
   python wiki_cli.py get 首页
   python wiki_cli.py put "新页面" --file page.md --author editor --tags "入门, 示例"
   python wiki_cli.py submit "外部条目" --file item.md --source zCrawl-LF --url https://example.org/a
   python wiki_cli.py submissions --status pending
   python wiki_cli.py review 1 approve --reviewer reviewer --note "核实无误"
   python wiki_cli.py history 首页
   python wiki_cli.py diff 首页
   ```
6. **编译并运行 Pascal Demo**（源码在 `demos\pascal\`）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
   $env:WIKI_LF_ROOT = (Get-Location).Path
   .\demos\pascal\Binary\_1710_zWiki_Studio.exe --auto --base=<repo>
   ```
   三个 Demo 的完整参数、实跑证据与已知事项见 `demos\pascal\README.md` 与 `demos\pascal\LEDGER.md`。

## Web UI 功能

- **页面**：首页按分类列出页面目录、最近更改与待审核数量；页面视图展示渲染后的 Markdown（表格、围栏代码、`[[wikilink]]` 内链与缺失提示）、标签、作者、来源、修订号、反向链接与历史列表。
- **编辑改造**：编辑器为左 Markdown 原文、右实时预览（`/api/preview`），填写修订摘要、作者、标签、分类；保存即生成新修订。支持历史查看、任意两版 diff、回退到旧版（生成新修订）、页面保护开关与删除。
- **外部提交流**：`/review` 待审核队列显示提交编号、标题、来源、作者、时间与计数；详情页同时给出原始 Markdown 与渲染预览，`批准入库` 或 `驳回` 一键完成，批准后跳到新页面并带 `?approved=<id>` 提示。
- **检索与活动**：`/search` 对标题、正文、标签、摘要做 LIKE 检索并高亮命中；`/recent` 展示 create / update / delete / submit / approve / reject / ingest 活动流。
- **机器可读入口**：`/feed.xml`（RSS）、`/sitemap.xml`、`/robots.txt`、`/llms.txt`（实时页面索引与接口说明）。
- **主题**：页头一键切换浅色 / 深色并存 `localStorage`；`?theme=dark` 或 `?theme=light` 可强制主题用于截图。

## 服务 API 摘要

LingoFuse 调用：`app=Wiki`，端点 `ipc:wiki`，参数为 JSON 对象；响应统一为 `{"ok":true,"v":1,"api":"...","data":{...},"meta":{...}}` 或 `{"ok":false,"v":1,"error":{"code":"...","message":"..."}}`。

- `wiki.info` / `wiki.health` / `wiki.ping` / `wiki.stats` / `wiki.recent` — 服务信息、健康度、统计与活动流。
- `wiki.get` / `wiki.list` / `wiki.search` — 读取页面（可按标题或 slug）、分页目录、关键词搜索。
- `wiki.put` / `wiki.delete` — 受信任编辑：新建或追加修订（相同内容不产生空修订）、删除页面。
- `wiki.history` / `wiki.diff` — 修订历史、任意两版 unified diff。
- `wiki.submit` / `wiki.ingest` — 外部工具流：单条提交、批量提交（≤200 条，带 `dedupe_key` / `url` 去重，重复返回已有记录）。
- `wiki.submissions` / `wiki.submission` — 审核队列列表与单条详情（含完整正文）。
- `wiki.review` — `approve` 建页或合并进目标页（`attach_mode=auto|replace`），`reject` 仅标记；非 `pending` 返回 `CONFLICT`。
- `wiki.bye` / `wiki.shutdown` — 客户端告别与服务退出。

错误码：`BAD_REQUEST`、`INVALID_ARGUMENT`、`NOT_FOUND`、`CONFLICT`、`FORBIDDEN`、`PAYLOAD_TOO_LARGE`、`INTERNAL`。完整字段、HTTP API 与表单路由见 `docs\API.md`；工作流见 `docs\WORKFLOW.md`；Pascal 客户端见 `docs\PASCAL_CLIENT.md`；构建运行见 `docs\BUILD_AND_RUN.md`。

## 仓库结构

- `wiki_lf_service.py` — 服务入口（LingoFuse App `Wiki` + 可选 Flask Web UI），支持 `--web-only`、`--no-web`、`--info`、`--health`、`--selftest`。
- `wiki_cli.py` — 命令行客户端：`serve`、`list`、`get`、`search`、`put`、`submit`、`ingest`、`submissions`、`review`、`history`、`diff`、`stats`、`recent`、`export`、`import`。
- `src\zwikilf\` — `config.py`、`proto.py`、`store.py`（SQLite 表结构）、`markdown_view.py`（markdown-it-py + wikilink 解析）、`service.py`（业务核心）、`lfbridge.py`（LingoFuse 暴露 19 个 API）、`web.py`（Flask 应用）。
- `web\` — 12 个 Jinja 模板（`base`、`index`、`page`、`edit`、`history`、`diff`、`review`、`review_detail`、`search`、`recent`、`404`、`error`）与 `static\wiki.css`、`static\wiki.js`。
- `clients\pascal\` — Pascal 客户端库：`Wiki.Types`、`Wiki.Json`、`Wiki.Protocol`、`Wiki.Client`、`Wiki.Facade`、`Wiki.Service.Manager`、`WikiDemo.Kit` 与 `lingofuse_import.pas`、`lingofuse_helper.pas`。
- `demos\pascal\` — 三个 LCL Demo 源码（1710 / 1711 / 1712）、`build_demo.ps1`、`README.md`、`LEDGER.md`、`screenshots\`。
- `tests\lf_client_smoke.py` — 17 项 LingoFuse 冒烟。
- `scripts\` — `start_service.ps1`、`stop_service.ps1`。
- `screenshots\web\` — 11 张 Web UI 截图。
- `config\`、`requirements\`、`deploy\`（本地 DLL，忽略提交）、`docs\`、`source-data\`、`LICENSES\`、`LICENSE`、`THIRD_PARTY_NOTICES.md`、`llms.txt`、`CHANGELOG.md`。

## 依赖关系

- Python 运行时依赖：Flask（BSD-3-Clause）、Werkzeug（BSD-3-Clause）、markdown-it-py（MIT），通过 `requirements\runtime.txt` 安装；数据库使用 Python 标准库 `sqlite3`；不需要任何模型权重或 GPU。
- LingoFuse：Python 侧从本机已安装的 `lingofuse` 包导入绑定（MIT，作者老张，不随仓库分发），原生侧使用 `deploy\` 中四个 DLL（不随 Git 分发）；Pascal 侧使用 `clients\pascal\lingofuse_import.pas`、`lingofuse_helper.pas`（MIT，未修改）。
- Pascal 编译依赖：FPC 3.2.2、Lazarus LCL（三个 Demo）、Z 核心单元（`Z.Core` 等，来自本机核心库，不随仓库分发）。
- 参考项目：zCrawl-LF（服务骨架、Pascal 客户端单元风格与 Demo 布局；本项目的「爬虫回传示例」即对应 zCrawl-LF 的爬虫输出）、zCaption-LF / zTTS（LingoFuse 服务化范式）；上游 Flask（https://github.com/pallets/flask ）、markdown-it-py（https://github.com/executablebooks/markdown-it-py ）。

## 技术体系构成

- **S07 跨语言 RPC 与分布式系统** — LingoFuse 服务（App `Wiki`，端点 `ipc:wiki`）、JSON envelope v1 协议、19 个 API、Pascal 客户端 7 单元 + 2 个 LingoFuse 绑定单元、`TWIKIServiceManager` 自动拉起与附着管理。
- **Wiki 内容与修订治理** — SQLite 页面 / 修订 / 提交 / 活动四表、每次保存追加修订、unified diff、回退成新修订、页面保护、wikilink 解析与反向链接、LIKE 搜索。
- **外部工具流审核** — `wiki.submit` / `wiki.ingest` / HTTP `/api/submit` 入队、`dedupe_key` 与 URL 去重、`wiki.review` 批准建页或按 `attach_mode` 追加/替换、驳回留痕。
- **本地 Web UI 与可发现性** — Flask 12 模板、markdown-it-py 实时预览、浅色/深色主题、RSS、sitemap、`llms.txt`、`robots.txt`。

## 代码量统计

只统计仓库内源码文件（排除二进制、构建产物、运行数据、第三方绑定）。统计口径：物理行数；代码行排除空行与纯注释行。

- 共 43 个代码文件，12,521 物理行，10,726 代码行。
- Python：11 个文件，2,455 物理行，2,002 代码行（服务入口、`wiki_cli.py`、`src\zwikilf\*`、`tests\lf_client_smoke.py`）。
- Pascal：12 个文件，8,352 物理行，7,076 代码行（客户端 7 单元、LingoFuse 绑定 2 单元、3 个 Demo 的 `.pas`）。
- PowerShell：3 个文件，139 物理行，114 代码行（`scripts\start_service.ps1`、`scripts\stop_service.ps1`、`demos\pascal\build_demo.ps1`）。
- Lazarus 窗体：3 个文件，697 物理行（3 个 `.lfm`）。
- Web（HTML / JS / CSS）：14 个文件，878 物理行，837 代码行。

## AI 重生成成本假设估算

以下为假设性估算，不代表实际发生费用，代码不一定全部由 AI 生成。沿用保守口径：阅读按 20 倍输入 token、生成按 8 倍输出 token 计。

- 工程输入约 12,521 × 20 = 250,420 tokens；输出约 12,521 × 8 = 100,168 tokens；合计约 350,588 tokens。
- 低价编码套餐价格约 CNY 184 / 464k token：约 CNY 139（USD 19）。
- 高档前沿模型价格约 CNY 395 / 464k token：约 CNY 298（USD 41）。
- 另需人工审阅、种子内容整理、真实服务截图核对与多轮 Pascal 编译验证，均未计入上述金额。

## Demo 与真实截图

截图分两组：Lazarus/FPC 图形 Demo 在前，Web UI 在后；全部为真实运行画面的原始 PNG。

**1710 zWiki Studio** — LCL 图形界面（`.lfm` + `.pas` 成对）：左侧页面列表（含修订号）与搜索框，右侧 Markdown 正文编辑器、摘要与「保存为修订（wiki.put）」；本次实跑把 `首页` 从 r4 保存为 r5，列表选中项同步刷新为 `首页 · r5`。

![zWiki Studio demo 1710](demos/pascal/screenshots/1710_zWiki_Studio.png)

**1711 zWiki Submitter** — LCL 图形界面：外部工具流提交台（来源工具、提交者、分类、摘要、标题、原始链接、标签、去重键、可编辑正文），按钮「提交到审核队列（wiki.submit）」「批量提交两条（wiki.ingest）」「查看待审核队列」；实跑生成 submission #8（pending）。

![zWiki Submitter demo 1711](demos/pascal/screenshots/1711_zWiki_Submitter.png)

**1712 zWiki Review** — LCL 图形界面：审核工作台，左侧待审核队列，右侧显示提交 #4 的状态、来源、作者、分类、时间与完整 Markdown 正文，底部审核人 / 备注输入与「批准入库（approve）」「驳回（reject）」。

![zWiki Review demo 1712](demos/pascal/screenshots/1712_zWiki_Review.png)

**Web 01 首页（浅色）** — 顶栏导航（首页 / 新建页面 / 搜索 / 审核队列 / 最近更改 / 主题切换），页面目录按分类分组并标注修订号，右侧显示最近更改与待审核计数；正文为种子 `首页`。

![zWiki-LF web home light](screenshots/web/web_01_home.png)

**Web 02 首页（深色）** — 同一首页在深色主题下的显示，验证深色模式下文字与卡片对比度。

![zWiki-LF web home dark](screenshots/web/web_02_home_dark.png)

**Web 03 页面渲染（浅色）** — `LingoFuse 提交流指南` 页面的 Markdown 渲染：表格、围栏代码块与 `[[wikilink]]` 内链。

![zWiki-LF web page light](screenshots/web/web_03_page.png)

**Web 04 页面渲染（深色）** — 同一页面在深色主题下的渲染效果。

![zWiki-LF web page dark](screenshots/web/web_04_page_dark.png)

**Web 05 编辑与实时预览** — 编辑页左栏 Markdown 原文、右栏实时预览，下方修订摘要输入与保存按钮。

![zWiki-LF web edit preview](screenshots/web/web_05_edit_preview.png)

**Web 06 审核队列** — 待审核提交列表（编号、标题、来源、作者、分类、时间）与「批准 / 驳回」表单。

![zWiki-LF web review queue](screenshots/web/web_06_review_queue.png)

**Web 07 审核详情** — 单条提交详情：原始 Markdown 与渲染预览并列，给出审核人、备注与批准 / 驳回按钮。

![zWiki-LF web review detail](screenshots/web/web_07_review_detail.png)

**Web 08 修订历史** — 页面修订历史列表（修订号、作者、来源、摘要、时间、大小），可进入对比或回退。

![zWiki-LF web history](screenshots/web/web_08_history.png)

**Web 09 修订对比** — 任意两版之间的 unified diff，绿色为新增行、红色为删除行，并显示新增 / 删除行数。

![zWiki-LF web diff](screenshots/web/web_09_diff.png)

**Web 10 搜索** — 关键词搜索命中标题、正文、标签与摘要，结果中高亮显示命中片段。

![zWiki-LF web search](screenshots/web/web_10_search.png)

**Web 11 最近更改** — 活动流：create / update / submit / approve / reject / ingest 等事件按时间倒序，可按类型筛选。

![zWiki-LF web recent](screenshots/web/web_11_recent.png)

## 关于作者

**老张（Lao Zhang）** — 独立开发者，z 系列开源工具。

- QQ: 600585
- GitHub: [PassByYou888](https://github.com/PassByYou888)
- Gitee: [passbyyou888](https://gitee.com/passbyyou888)
- ModelScope: [PassByYou888](https://www.modelscope.cn/models/PassByYou888)