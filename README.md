# zWiki-LF

**面向 Z 系与 Pascal 生态的 Wiki 信息系统（服务器 + 手机可浏览）：浏览器里编辑内容、每次保存生成可对比的修订记录；外部工具流（爬虫、远程脚本、其它 LingoFuse 服务、Pascal 客户端）通过 LingoFuse 提交条目进入审核队列，由人工批准入库或驳回。内置一套中文演示数据，点一下按钮就能马上跑起来看效果。**

zWiki-LF 是 z 系列独立仓库。服务端是一个常驻 Python 进程（`App Wiki`，端点 `ipc:wiki`），内置 Flask Web UI 与 SQLite 存储，默认监听 `0.0.0.0:8790`：本机打开 `http://127.0.0.1:8790/`，同一 Wi-Fi 下的手机打开 `http://<本机局域网 IP>:8790/` 即可浏览与搜索。对外暴露 20 个 LingoFuse API 与一组 HTTP JSON API：`wiki.info`、`wiki.health`、`wiki.ping`、`wiki.bye`、`wiki.shutdown`、`wiki.get`、`wiki.list`、`wiki.search`、`wiki.put`、`wiki.delete`、`wiki.submit`、`wiki.ingest`、`wiki.submissions`、`wiki.submission`、`wiki.review`、`wiki.history`、`wiki.diff`、`wiki.stats`、`wiki.recent`、`wiki.demo`。

内容的编辑改造体系由三层组成：**页面**（标题、slug、Markdown 正文、摘要、分类、标签、保护标记）、**修订**（每次保存追加一条 `rN`，支持历史列表、任意两版 unified diff、回退生成新修订）与**审核队列**（外部提交先进入 `pending`，批准后新建页面或按 `attach_mode` 追加/替换到既有页面，驳回只改状态不动页面）。所有写操作记录在活动流，可在 Web 的「最近更改」、`wiki.recent` 与 Pascal 审核工作台中回溯。

协议与语言无关：服务端返回统一 JSON envelope，Pascal 客户端由 7 个 `Wiki.*.pas` 单元组成，并附带 3 个真实运行的 Lazarus/LCL 图形 Demo：1710 桌面工作台、1711 外部工具流提交台、1712 审核工作台。后续接入 C++、Go、Rust、C# 等语言时，只需实现同一套 JSON envelope 即可。

## v0.2 新增：中文演示数据 + 手机端

**内置中文演示站点「星云科技团队知识库」**：`src\zwikilf\demo_data.py` 存放整套演示内容——11 篇中文页面（其中《首页》《新员工入职指南》《部署与发布手册》《2026 年 Q4 项目里程碑》各有多次编辑，共 16 个演示修订，可直接看历史与 diff）、6 条外部提交示例（2 条待审核：爬虫回传的 Python 3.14 摘要、远程巡检记录；2 条已批准并自动建页：《SQLite WAL 模式实践笔记》《开源 Wiki 选型对比（外部回传）》；2 条已驳回：广告垃圾、重复副本）。载入后共 13 个页面、18 个修订、待审核 2 条。

**两种载入方式（都在首页「演示数据」卡片一键完成）**：

- **加入演示数据**：保留现有页面与提交，只补充缺少的演示内容，可重复执行不会重复加入。命令行 `python wiki_lf_service.py --demo` 或 `wiki_cli.py demo load`；LingoFuse `wiki.demo` `{"action":"load"}`；HTTP `POST /api/demo` `{"action":"load"}`。
- **使用演示数据（重置）**：清空当前 Wiki 的全部页面、修订与提交，只保留演示内容，适合拿到就马上看效果。命令行 `python wiki_lf_service.py --demo-reset` 或 `wiki_cli.py demo reset`；LingoFuse `wiki.demo` `{"action":"reset"}`；HTTP `POST /api/demo` `{"action":"reset"}`。
- **查看状态**：返回演示页面/提交的已载入数量与 `mode`（off / partial / demo）。命令行 `wiki_cli.py demo status`；LingoFuse `wiki.demo` `{"action":"status"}`；HTTP `GET /api/demo`。

也支持在 `config\service.json` 里设置 `"demo_on_start": "append"` 或 `"reset"`，启动时自动载入。

**手机 / 服务器使用**：默认 `host` 为 `0.0.0.0`，启动日志会打印本机地址与手机访问地址（例如 `http://192.168.2.158:8790/`）。Web 端已做移动端适配：640px 以下为手机布局（页头导航横向滑动、搜索框全宽、按钮 40px 以上触控高度、表格与代码块横向滚动、输入框 16px 防止 iOS 缩放），手机浏览器可正常浏览页面、搜索、看历史/diff、进审核队列；页面带 `manifest.webmanifest` 与图标，可「添加到主屏幕」。若手机打不开，请在 Windows 防火墙放行对应 TCP 端口。**注意**：Web 表单没有登录机制，监听 `0.0.0.0` 时请只在可信局域网使用；公网暴露前请配置 `submit_token` / `admin_token` 或前置反向代理鉴权。

## 本版本验证结果

以下数字均来自 2026-12-26 在单台 Windows x64 机器上的真实运行：

- `python wiki_lf_service.py --selftest` → `SELFTEST OK passed=36/36`，在 v0.1 的 20 项之外新增演示数据 16 项：加入/幂等/重置、已批准建页、r1→r3 修订与 diff、中文搜索、待审核计数、`GET/POST /api/demo`、Web `POST /demo` 跳转、首页演示卡片文案、移动端 viewport 与 manifest。
- `python tests\lf_client_smoke.py ipc:wiki` → `SMOKE PASS passed=19/19`，走真实 `ipc:wiki` 端点，新增 `wiki.demo` 的 status 与 load 两项（`mode=demo present=11/11`）。
- 服务以 `--demo-reset` 启动：`pages_created=11 skipped=0 revisions=16 submissions=6 reviewed=4 -> mode=demo`；`/api/health` 返回 `demo_mode=demo pages=13 pending=2 revisions=18`。
- 局域网访问实测：本机请求 `http://192.168.2.158:8790/api/health` 返回正常（Windows 防火墙三个配置文件均为关闭状态，无需额外放行）。
- 手机端用 Edge CDP 设备模拟（390×844 CSS 像素、2 倍像素密度、Android 手机 UA、触控开启）实测：首页、文章页、搜索页 `innerWidth=390`、`scrollWidth=390`，无横向溢出。
- 截图共 20 张（13 张桌面 + 7 张手机），全部来自运行中的 v0.2 演示数据服务：桌面浅色/深色首页与演示数据卡片、演示页面、多版本页面与修订历史、r1→r3 diff、编辑实时预览、审核队列、审核详情、搜索、最近更改；手机端首页、演示卡片、文章页、搜索、审核队列、diff、深色首页。
- Pascal 客户端库与 3 个 Lazarus Demo 在 v0.2 中未改动；v0.1.0 首版实跑记录保留如下：1710 `DEMO_OK`（1136×799）、1711 `DEMO_OK`（1056×819）、1712 `DEMO_OK`（1096×799），FPC 3.2.2 + Lazarus `lazbuild` 三工程 `BUILD_OK`，LingoFuse 协议向后兼容。
- `python -m py_compile` 检查全部 Python 源文件通过。

## 环境要求

- Windows x64（Web UI、LingoFuse 服务与 Pascal 客户端均在此验证；Python 核心代码为纯标准库 + Flask，可移植到 Linux/macOS）。
- Python 3.11–3.14 之一，`pip install -r requirements\runtime.txt`（Flask、Werkzeug、markdown-it-py）；本版本在 Python 3.14 上验证。
- LingoFuse 运行时：Python 侧 `lingofuse` 包（本机安装，非必需，仅 `--web-only` 时不需要）；原生侧 4 个 DLL（`LingoFuse64.dll`、`z_ipc_64.dll`、`mimalloc64.dll`、`mimalloc-redirect.dll`）放入 `deploy\`，不提交进 Git。
- 编译 Pascal 需要 Lazarus 2.x（FPC 3.2.2）、Z 核心单元（`Z.Core` 等，来自本机核心库，编译期复制到 `demos\pascal\Temp\zcore`，不随仓库分发）。

## 快速开始

1. **安装 Python 依赖**：
   ```powershell
   python -m pip install -r requirements\runtime.txt
   ```
   把 4 个 LingoFuse DLL 复制到 `deploy\`（不使用 LingoFuse 时可跳过，改用 `--web-only`）。
2. **启动服务**（默认同时起 Web UI 与 `ipc:wiki` 端点，监听 `0.0.0.0:8790`）：
   ```powershell
   # 推荐：直接载入中文演示数据，马上看效果（会清空当前库并替换为演示内容）
   python wiki_lf_service.py --demo-reset
   # 或者：保留现有内容，只补充演示数据
   python wiki_lf_service.py --demo
   # 普通启动（不载入演示数据）
   powershell -ExecutionPolicy Bypass -File scripts\start_service.ps1
   ```
   首次普通启动会在 `data\wiki.db` 写入 3 个种子页面。本机目录、端口、监听地址与令牌可在 `config\service.local.json` 覆盖（已在 `.gitignore` 中）。
3. **打开 Web UI**：本机 `http://127.0.0.1:8790/`；手机与电脑连同一 Wi-Fi，打开启动日志里打印的 `http://<本机局域网 IP>:8790/`；健康检查 `http://127.0.0.1:8790/api/health`。
4. **演示数据操作**：首页「演示数据」卡片点「加入演示数据」或「使用演示数据（重置）」；命令行 `python wiki_cli.py demo status`、`demo load`、`demo reset`。
5. **自检与冒烟**：
   ```powershell
   python wiki_lf_service.py --selftest
   python tests\lf_client_smoke.py ipc:wiki
   ```
6. **命令行使用**（`wiki_cli.py` 直接读写同一 SQLite 库，无需服务在跑）：
   ```powershell
   python wiki_cli.py list
   python wiki_cli.py get 首页
   python wiki_cli.py put "新页面" --file page.md --author editor --tags "入门, 示例"
   python wiki_cli.py submit "外部条目" --file item.md --source zCrawl-LF --url https://example.org/a
   python wiki_cli.py submissions --status pending
   python wiki_cli.py review 1 approve --reviewer reviewer --note "核实无误"
   python wiki_cli.py history 首页
   python wiki_cli.py diff 首页
   python wiki_cli.py demo status
   ```
7. **编译并运行 Pascal Demo**（源码在 `demos\pascal\`）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
   $env:WIKI_LF_ROOT = (Get-Location).Path
   .\demos\pascal\Binary\_1710_zWiki_Studio.exe --auto --base=<repo>
   ```
   三个 Demo 的完整参数、实跑证据与已知事项见 `demos\pascal\README.md` 与 `demos\pascal\LEDGER.md`。

## Web UI 功能

- **页面**：首页按分类列出页面目录、最近更改与待审核数量；页面视图展示渲染后的 Markdown（表格、围栏代码、`[[wikilink]]` 内链与缺失提示）、标签、作者、来源、修订号、反向链接与历史列表。
- **演示数据**：首页「演示数据」卡片显示当前载入状态（未载入 / 部分载入 / 已载入演示数据）与「加入演示数据」「使用演示数据（重置）」两个按钮，并显示手机访问地址提示。
- **编辑改造**：编辑器为左 Markdown 原文、右实时预览（`/api/preview`），填写修订摘要、作者、标签、分类；保存即生成新修订。支持历史查看、任意两版 diff、回退到旧版（生成新修订）、页面保护开关与删除。
- **外部提交流**：`/review` 待审核队列显示提交编号、标题、来源、作者、时间与计数；详情页同时给出原始 Markdown 与渲染预览，`批准入库` 或 `驳回` 一键完成，批准后跳到新页面并带 `?approved=<id>` 提示。
- **检索与活动**：`/search` 对标题、正文、标签、摘要做 LIKE 检索并高亮命中；`/recent` 展示 create / update / delete / submit / approve / reject / ingest / demo 活动流。
- **手机适配**：640px 以下切换手机布局（导航横向滑动、卡片单列、按钮加高、表单纵向堆叠、表格/代码块横向滚动）；`/manifest.webmanifest` 与 `/static/icon.svg` 支持添加到主屏幕。
- **机器可读入口**：`/feed.xml`（RSS）、`/sitemap.xml`、`/robots.txt`、`/llms.txt`（实时页面索引、接口与演示数据状态）。
- **主题**：页头一键切换浅色 / 深色并存 `localStorage`；`?theme=dark` 或 `?theme=light` 可强制主题用于截图。

## 服务 API 摘要

LingoFuse 调用：`app=Wiki`，端点 `ipc:wiki`，参数为 JSON 对象；响应统一为 `{"ok":true,"v":1,"api":"...","data":{...},"meta":{...}}` 或 `{"ok":false,"v":1,"error":{"code":"...","message":"..."}}`。

- `wiki.info` / `wiki.health` / `wiki.ping` / `wiki.stats` / `wiki.recent` — 服务信息、健康度（含 `demo_mode`）、统计与活动流；`wiki.info` 附带演示数据状态。
- `wiki.get` / `wiki.list` / `wiki.search` — 读取页面（可按标题或 slug）、分页目录、关键词搜索。
- `wiki.put` / `wiki.delete` — 受信任编辑：新建或追加修订（相同内容不产生空修订）、删除页面。
- `wiki.history` / `wiki.diff` — 修订历史、任意两版 unified diff。
- `wiki.submit` / `wiki.ingest` — 外部工具流：单条提交、批量提交（≤200 条，带 `dedupe_key` / `url` 去重，重复返回已有记录）。
- `wiki.submissions` / `wiki.submission` — 审核队列列表与单条详情（含完整正文）。
- `wiki.review` — `approve` 建页或合并进目标页（`attach_mode=auto|replace`），`reject` 仅标记；非 `pending` 返回 `CONFLICT`。
- `wiki.demo` — `status`（默认）查看演示数据状态；`load` 加入演示数据（幂等追加）；`reset` 使用演示数据（清空后只保留演示内容，需要 `admin_token`）。
- `wiki.bye` / `wiki.shutdown` — 客户端告别与服务退出。

错误码：`BAD_REQUEST`、`INVALID_ARGUMENT`、`NOT_FOUND`、`CONFLICT`、`FORBIDDEN`、`PAYLOAD_TOO_LARGE`、`INTERNAL`。完整字段、HTTP API 与表单路由见 `docs\API.md`；工作流见 `docs\WORKFLOW.md`；Pascal 客户端见 `docs\PASCAL_CLIENT.md`；构建运行见 `docs\BUILD_AND_RUN.md`。

## 仓库结构

- `wiki_lf_service.py` — 服务入口（LingoFuse App `Wiki` + 可选 Flask Web UI），支持 `--web-only`、`--no-web`、`--info`、`--health`、`--selftest`、`--demo`、`--demo-reset`。
- `wiki_cli.py` — 命令行客户端：`serve`、`list`、`get`、`search`、`put`、`submit`、`ingest`、`submissions`、`review`、`history`、`diff`、`stats`、`recent`、`export`、`import`、`demo`。
- `src\zwikilf\` — `config.py`（含局域网地址探测）、`proto.py`、`store.py`（SQLite 表结构）、`markdown_view.py`（markdown-it-py + wikilink 解析）、`demo_data.py`（内置中文演示数据）、`service.py`（业务核心 + 演示数据载入）、`lfbridge.py`（LingoFuse 暴露 20 个 API）、`web.py`（Flask 应用 + manifest + `/api/demo`）。
- `web\` — 12 个 Jinja 模板（`base`、`index`、`page`、`edit`、`history`、`diff`、`review`、`review_detail`、`search`、`recent`、`404`、`error`）与 `static\wiki.css`（含手机端响应式样式）、`static\wiki.js`、`static\icon.svg`。
- `clients\pascal\` — Pascal 客户端库：`Wiki.Types`、`Wiki.Json`、`Wiki.Protocol`、`Wiki.Client`、`Wiki.Facade`、`Wiki.Service.Manager`、`WikiDemo.Kit` 与 `lingofuse_import.pas`、`lingofuse_helper.pas`。
- `demos\pascal\` — 三个 LCL Demo 源码（1710 / 1711 / 1712）、`build_demo.ps1`、`README.md`、`LEDGER.md`、`screenshots\`。
- `tests\lf_client_smoke.py` — 19 项 LingoFuse 冒烟。
- `scripts\` — `start_service.ps1`、`stop_service.ps1`。
- `screenshots\web\` — 20 张 Web UI 截图（13 张桌面 + 7 张手机端）。
- `config\`、`requirements\`、`deploy\`（本地 DLL，忽略提交）、`docs\`、`source-data\`、`LICENSES\`、`LICENSE`、`THIRD_PARTY_NOTICES.md`、`llms.txt`、`CHANGELOG.md`。

## 依赖关系

- Python 运行时依赖：Flask（BSD-3-Clause）、Werkzeug（BSD-3-Clause）、markdown-it-py（MIT），通过 `requirements\runtime.txt` 安装；数据库使用 Python 标准库 `sqlite3`；不需要任何模型权重或 GPU。
- LingoFuse：Python 侧从本机已安装的 `lingofuse` 包导入绑定（MIT，作者老张，不随仓库分发），原生侧使用 `deploy\` 中四个 DLL（不随 Git 分发）；Pascal 侧使用 `clients\pascal\lingofuse_import.pas`、`lingofuse_helper.pas`（MIT，未修改）。
- Pascal 编译依赖：FPC 3.2.2、Lazarus LCL（三个 Demo）、Z 核心单元（`Z.Core` 等，来自本机核心库，不随仓库分发）。
- 参考项目：zCrawl-LF（服务骨架、Pascal 客户端单元风格与 Demo 布局；本项目的「爬虫回传示例」即对应 zCrawl-LF 的爬虫输出）、zCaption-LF / zTTS（LingoFuse 服务化范式）；上游 Flask（https://github.com/pallets/flask ）、markdown-it-py（https://github.com/executablebooks/markdown-it-py ）。演示站点人物、制度与数值均为虚构内容。

## 技术体系构成

- **S07 跨语言 RPC 与分布式系统** — LingoFuse 服务（App `Wiki`，端点 `ipc:wiki`）、JSON envelope v1 协议、20 个 API、Pascal 客户端 7 单元 + 2 个 LingoFuse 绑定单元、`TWIKIServiceManager` 自动拉起与附着管理。
- **Wiki 内容与修订治理** — SQLite 页面 / 修订 / 提交 / 活动四表、每次保存追加修订、unified diff、回退成新修订、页面保护、wikilink 解析与反向链接、LIKE 搜索。
- **外部工具流审核** — `wiki.submit` / `wiki.ingest` / HTTP `/api/submit` 入队、`dedupe_key` 与 URL 去重、`wiki.review` 批准建页或按 `attach_mode` 追加/替换、驳回留痕。
- **演示数据与移动端** — 内置中文演示数据集（11 页 + 6 条提交，加入/重置两种模式，CLI / Web / LingoFuse / HTTP 四入口）、`0.0.0.0` 服务器监听与局域网地址探测、手机响应式布局与 PWA manifest。
- **本地 Web UI 与可发现性** — Flask 12 模板、markdown-it-py 实时预览、浅色/深色主题、RSS、sitemap、`llms.txt`、`robots.txt`。

## 代码量统计

只统计仓库内源码文件（排除二进制、构建产物、运行数据、第三方绑定）。统计口径：物理行数；代码行排除空行与纯注释行。

- 共 45 个代码文件，13,530 物理行，10,919 代码行。
- Python：12 个文件，3,285 物理行，2,894 代码行（服务入口、`wiki_cli.py`、`src\zwikilf\*` 含 `demo_data.py`、`tests\lf_client_smoke.py`）。
- Pascal：12 个文件，8,352 物理行，7,070 代码行（客户端 7 单元、LingoFuse 绑定 2 单元、3 个 Demo 的 `.pas`）。
- PowerShell：3 个文件，139 物理行，114 代码行（`scripts\start_service.ps1`、`scripts\stop_service.ps1`、`demos\pascal\build_demo.ps1`）。
- Lazarus 窗体：3 个文件，697 物理行（3 个 `.lfm`）。
- Web（HTML / JS / CSS / SVG）：15 个文件，1,057 物理行，841 代码行。

## AI 重生成成本假设估算

以下为假设性估算，不代表实际发生费用，代码不一定全部由 AI 生成。沿用保守口径：阅读按 20 倍输入 token、生成按 8 倍输出 token 计。

- 工程输入约 13,530 × 20 = 270,600 tokens；输出约 13,530 × 8 = 108,240 tokens；合计约 378,840 tokens。
- 低价编码套餐价格约 CNY 184 / 464k token：约 CNY 150（USD 21）。
- 高档前沿模型价格约 CNY 395 / 464k token：约 CNY 323（USD 44）。
- 另需人工审阅、演示内容整理、真实服务截图核对与 Pascal 编译验证，均未计入上述金额。

## Demo 与真实截图

截图分三组：Lazarus/FPC 图形 Demo、Web UI 桌面端（v0.2 演示数据）、Web UI 手机端（390×844 @2x，CDP 设备模拟）；全部为真实运行画面的原始 PNG。

**1710 zWiki Studio** — LCL 图形界面（`.lfm` + `.pas` 成对）：左侧页面列表（含修订号）与搜索框，右侧 Markdown 正文编辑器、摘要与「保存为修订（wiki.put）」。

![zWiki Studio demo 1710](demos/pascal/screenshots/1710_zWiki_Studio.png)

**1711 zWiki Submitter** — LCL 图形界面：外部工具流提交台（来源工具、提交者、分类、摘要、标题、原始链接、标签、去重键、可编辑正文），按钮「提交到审核队列（wiki.submit）」「批量提交两条（wiki.ingest）」「查看待审核队列」。

![zWiki Submitter demo 1711](demos/pascal/screenshots/1711_zWiki_Submitter.png)

**1712 zWiki Review** — LCL 图形界面：审核工作台，左侧待审核队列，右侧显示提交的元数据与完整 Markdown 正文，底部审核人 / 备注输入与「批准入库（approve）」「驳回（reject）」。

![zWiki Review demo 1712](demos/pascal/screenshots/1712_zWiki_Review.png)

**Web 01 首页（浅色）** — v0.2 演示数据载入后的首页：顶部统计（13 页面 / 18 修订 / 2 待审核 / 2 已批准 / 29 活动），「演示数据」卡片提供「加入演示数据」「使用演示数据（重置）」按钮与手机访问地址，下方是页面目录、外部提交流与最近更改。

![zWiki-LF web home light](screenshots/web/web_01_home.png)

**Web 02 首页（深色）** — 同一首页在深色主题下的显示，含演示数据卡片与手机访问提示。

![zWiki-LF web home dark](screenshots/web/web_02_home_dark.png)

**Web 03 页面渲染（浅色）** — 《LingoFuse 外部提交流演示》页面的 Markdown 渲染：流程说明、curl / Python 示例与参数表格。

![zWiki-LF web page light](screenshots/web/web_03_page.png)

**Web 04 页面渲染（深色）** — 同一页面在深色主题下的渲染效果。

![zWiki-LF web page dark](screenshots/web/web_04_page_dark.png)

**Web 05 编辑与实时预览** — 编辑《部署与发布手册》时左栏 Markdown 原文、右栏实时预览，标题显示当前 r3、保存后生成 r4。

![zWiki-LF web edit preview](screenshots/web/web_05_edit_preview.png)

**Web 06 审核队列** — 演示数据中的 2 条待审核提交（爬虫回传 Python 3.14 摘要、远程巡检记录），下方为批准 / 驳回表单。

![zWiki-LF web review queue](screenshots/web/web_06_review_queue.png)

**Web 07 审核详情** — 单条待审核提交详情：摘要、原链接、去重键、目标 slug、渲染预览与批准 / 驳回按钮。

![zWiki-LF web review detail](screenshots/web/web_07_review_detail.png)

**Web 08 修订历史** — 《部署与发布手册》的 r1 / r2 / r3 修订记录，可对比上一版或回退。

![zWiki-LF web history](screenshots/web/web_08_history.png)

**Web 09 修订对比** — 《部署与发布手册》r1 → r3 的 unified diff，展示「元旦发布窗口调整」与「紧急发布通道」新增内容。

![zWiki-LF web diff](screenshots/web/web_09_diff.png)

**Web 10 搜索** — 中文关键词「爬虫」的搜索结果，高亮命中片段并显示分类、标签、修订号。

![zWiki-LF web search](screenshots/web/web_10_search.png)

**Web 11 最近更改** — 演示数据的活动流：demo 重置、批准建页、驳回、爬虫提交等按时间倒序排列。

![zWiki-LF web recent](screenshots/web/web_11_recent.png)

**Web 12 演示页面：《新员工入职指南》** — 带表格、代码块与 `[[wikilink]]` 内链的演示文章，作者「人事小星」，r2。

![zWiki-LF demo page](screenshots/web/web_12_demo_page.png)

**Web 13 多版本演示页：《部署与发布手册》** — 正文含环境表、发布命令、回滚方案与补充章节，底部为 r3 / r2 / r1 修订历史。

![zWiki-LF demo page versions](screenshots/web/web_13_demo_page_versions.png)

**手机端 Web M01 首页** — 390×844 手机视口：品牌与主题按钮同一行、搜索框全宽、导航横向滑动，统计卡片 3 列，演示数据按钮通栏显示。

![zWiki-LF mobile home](screenshots/web/web_m01_home_mobile.png)

**手机端 Web M02 演示数据卡片** — 手机首页向下：「加入演示数据」「使用演示数据（重置）」大按钮、命令行说明与手机访问地址。

![zWiki-LF mobile demo card](screenshots/web/web_m02_demo_card_mobile.png)

**手机端 Web M03 文章页** — 手机阅读《新员工入职指南》：标题、修订信息、编辑 / 历史按钮与正文排版。

![zWiki-LF mobile page](screenshots/web/web_m03_page_mobile.png)

**手机端 Web M04 搜索** — 手机搜索「发布」，7 条命中结果与高亮片段。

![zWiki-LF mobile search](screenshots/web/web_m04_search_mobile.png)

**手机端 Web M05 审核队列** — 手机上查看待审核提交，查看详情、审核人与备注输入纵向堆叠。

![zWiki-LF mobile review](screenshots/web/web_m05_review_mobile.png)

**手机端 Web M06 修订对比** — 手机上查看 r1 → r3 差异，代码块横向滚动。

![zWiki-LF mobile diff](screenshots/web/web_m06_diff_mobile.png)

**手机端 Web M07 首页（深色）** — 手机端深色主题下的首页与演示数据卡片。

![zWiki-LF mobile home dark](screenshots/web/web_m07_home_dark_mobile.png)

## 关于作者

**老张（Lao Zhang）** — 独立开发者，z 系列开源工具。

- QQ: 600585
- GitHub: [PassByYou888](https://github.com/PassByYou888)
- Gitee: [passbyyou888](https://gitee.com/passbyyou888)
- ModelScope: [PassByYou888](https://www.modelscope.cn/models/PassByYou888)