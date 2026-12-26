# zWiki-LF v0.4 验证记录

本文件记录 2026-12-26 在单台 Windows x64 机器（Python 3.14）上的真实运行结果与门禁结论。

## 1. 自动化测试

- **离线自测**：`python wiki_lf_service.py --selftest` → `SELFTEST OK passed=102/102`。
  - 覆盖 v0.2 演示数据与 v0.3 RAG 协同原有 54 项；
  - 新增 v0.4 48 项：MCP 协议 `initialize` / `ping` / `tools/list` / `tools/call` / `notifications` / 批量请求、鉴权 401 与 `-32001`、HTTP 方法限制、body 上限、21 个工具读写分类与错误码、`allow_writes=false` 拒绝写工具、`/api/mcp/*` 与 `/api/agenthub/*` 代理、`/console` 与 `/submit` 页面渲染、Hub 结果解包与错误归一化、stdio 行协议。
- **真实双服务端到端**：`python scripts/test_mcp_agenthub.py --workdir <临时目录> --agenthub-dir <Z-AgentHub 目录>` → `MCP AGENTHUB E2E OK passed=35/35`。
  - 启动真实 zWiki-LF 进程与真实 Z-AgentHub 进程，使用隔离配置与临时数据目录；
  - 覆盖 zWiki HTTP MCP、stdio JSON-RPC、Hub 自动注册（21 → 42 工具，其中 21 个 `mcp__zwiki__*`）、经 Hub 调用 `wiki_search` 与 `wiki_submit`、前台 `/console` 与 `/submit`。
- **LingoFuse 兼容冒烟**：`python tests/lf_client_smoke.py ipc:wiki` → `SMOKE PASS passed=21/21`（v0.4 未改变既有 LingoFuse 24 个 API 的行为与返回结构）。

## 2. 截图与视觉验收

- 采集方式：Edge CDP 真实浏览器；桌面 1440px，手机 390×844 @2x；所有截图 `overflow=False`。
- 截图清单（`screenshots/web/`）：
  - `web_19_mcp_console_light.png` — 维护台浅色，Z-AgentHub 来源调用 `mcp__zwiki__wiki_search` 成功。
  - `web_20_mcp_console_dark.png` — 维护台深色。
  - `web_21_mcp_console_local_call.png` — 维护台切换本机 Wiki MCP 调用 `wiki_search`。
  - `web_22_mcp_submit_filled.png` — 外部提交页填写完成与实时预览。
  - `web_23_mcp_home_light.png` — 首页浅色（MCP 与 Z-AgentHub 卡片）。
  - `web_25_mcp_console_error_state.png` — 维护台工具错误态（`INVALID_ARGUMENT: slug is required`）。
  - `web_26_mcp_review_queue.png` — 审核队列。
  - `web_27_mcp_review_detail.png` — 审核详情。
  - `web_m09_mcp_console_mobile.png` — 手机维护台。
  - `web_m10_mcp_submit_mobile.png` — 手机外部提交页。
  - `web_m11_mcp_home_mobile.png` — 手机首页。
- 视觉复核发现并已修复的问题：
  - 提交页 Markdown 正文输入框过矮 → `#submitContent` 增加 440px（手机 300px）最小高度并重拍。
  - Hub 工具列表按字母排序看不到 Wiki 工具 → 排序改为 Wiki 工具优先并默认选中 `mcp__zwiki__wiki_search`。
  - 手机端选中工具时 `scrollIntoView` 导致整页滚动顶部被裁 → 改为只调整工具列表容器 `scrollTop`。
  - 手机端横向导航被裁切 → 改为自动换行，6 个导航入口全部可见。
  - 右侧「怎么用」有序列表受 `.info-list` 网格样式影响错位 → 新增 `.howto-list` 样式。

## 3. 代码与文档门禁

- `git diff --check`：通过（无空白错误）。
- `check-submit-privacy.ps1`：新增文件与改动不含机器名、盘符路径、UNC 路径或真实凭据。
- `check-md-layout.ps1`：文档表格列数、数据行数与单元格长度通过。
- `python -m py_compile`：全部 Python 源文件通过。
- Z-AgentHub 仓库仅作为只读联调对象，未做任何修改。

## 4. 真实运行环境说明

- zWiki-LF：`--web-only --demo-reset`，默认端口 8790，`ZWIKI_LF_SKIP_LOCAL=1` 隔离测试配置。
- Z-AgentHub：端口 19261，配置 `integrations/z-agenthub/z_agenthub.zwiki.json` 的等价副本，先启动 zWiki 再启动 Hub。
- 联调已知事项：Hub 只在启动时注册外部 MCP；若 zWiki 晚于 Hub 重启，需要重启 Hub 才会重新发现 21 个 `mcp__zwiki__*` 工具。

## 5. 设计评审结论

| 维度 | 得分 | 说明 |
|---|---:|---|
| 产品定义清晰度 | 9 | 定位、用户、场景与非目标明确 |
| 信息架构 | 8 | 首页 / 维护台 / 提交 / 审核路径清晰 |
| 任务流与反馈 | 9 | 选工具→填参→调用→结果闭环，含耗时与错误 |
| 状态完整 | 8 | 空/加载/成功/错误、连接与独立运行态齐全 |
| 视觉与设计系统 | 9 | 三层 token、浅深主题一致、无溢出 |
| 无障碍与键盘 | 9 | 焦点样式、触控尺寸、导航换行、状态双编码 |
| 文案与可读性 | 9 | 动作化按钮与可执行错误信息 |
| 产品化完成度 | 10 | 文档、截图、测试、集成配置齐全 |
| 合计 | 80 | PASS |

结论：**PASS** — 所有 P0/P1 问题已闭环，保留 2 个 P2 后续建议（自定义工具列表按组折叠、移动端工具列表加渐隐提示）。