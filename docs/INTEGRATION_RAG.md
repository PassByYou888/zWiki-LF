# zWiki-LF × Z-AgentHub RAG 协同指南（v0.3）

zWiki-LF 与 Z-AgentHub 的 RAG / Weaver 子系统是两套**可独立运行、也可组合运行**的服务：

- **zWiki-LF**：结构化 Wiki 页面、修订、diff、回退、审核队列，负责「内容沉淀与治理」。
- **Z-AgentHub RAG（Weaver）**：文档转换、切块、混合检索（BM25 + 向量）、问答与引用，负责「知识检索与问答」。
- 不配置对方地址时，两边都按原有方式独立工作；配置后通过公开 HTTP API 双向协同，无需改数据库或共享进程。

## 1. 协同架构

```text
                    ┌──────────────────────────────┐
                    │        zWiki-LF Web/API      │
                    │  http://127.0.0.1:8790       │
                    │  /api/pages /api/page/<slug> │
                    │  /api/submit /api/rag/*      │
                    └───────▲──────────────┬───────┘
       Weaver 拉取页面      │              │  Wiki 主动调用 RAG
       回写审核队列         │              ▼
                    ┌───────┴──────────────────────┐
                    │  Z-AgentHub RAG / Weaver     │
                    │  http://127.0.0.1:19200      │
                    │  /api/weaver/wiki/*          │
                    │  /api/rag/search|ask|ingest  │
                    └──────────────────────────────┘
```

两条链路都由公开 HTTP API 完成：

1. **RAG → Wiki（已由 Z-AgentHub Weaver 实现）**
   - `GET /api/health`、`GET /api/stats`：探测 Wiki 状态与统计。
   - `GET /api/pages?limit=&offset=&category=`、`GET /api/page/<slug>`：分页拉取页面，按内容哈希做增量同步，来源记为 `wiki:<slug>`。
   - `GET /api/search?q=&limit=`：RAG 的 Agent 工具 `wiki_search` 实时检索 Wiki。
   - `POST /api/submit`（`X-Wiki-Token` = Wiki 的 `submit_token`）：把 RAG 文档或回答回写到 Wiki 审核队列，批准后建页或合并。
2. **Wiki → RAG（v0.3 新增，本仓库 `src/zwikilf/ragbridge.py`）**
   - `GET /api/weaver/status`：Wiki 首页展示 RAG 连接状态、文档数与切块数。
   - `POST /api/weaver/wiki/sync`：让 Weaver 增量/全量同步 Wiki 页面到 RAG。
   - `POST /api/rag/ingest`：把单个 Wiki 页面渲染为 Markdown 推入 RAG，来源同样是 `wiki:<slug>`，同源替换不产生重复文档。
   - `POST /api/rag/search`、`POST /api/rag/ask`：用 RAG 混合检索与问答增强 Wiki 侧智能体。
   - 可选 `rag.auto_push: true`：每次页面新建/编辑后尽力推送一次（最多等 2 秒，失败只记活动、不影响保存）。

两边对同一页面使用相同的 `source=wiki:<slug>` 与相近的 Markdown 结构，因此无论由 Weaver 同步还是由 Wiki 自动推送，RAG 中同一页面只有一份文档。

## 2. 配置

### 2.1 zWiki-LF（`config/service.json` 或 `config/service.local.json`）

```json
{
  "submit_token": "",
  "admin_token": "",
  "rag": {
    "base_url": "http://127.0.0.1:19200",
    "token": "env:Z_AGENTHUB_TOKEN",
    "timeout_s": 8,
    "auto_push": false,
    "wiki_url": "http://127.0.0.1:8790",
    "category": "z-agenthub"
  }
}
```

- `base_url`：留空即**独立运行**，Wiki 不发起任何 RAG 请求。填写 Z-AgentHub HTTP 地址后进入协同模式。
- `token`：Z-AgentHub 的 Bearer Token（`operator` 或 `admin` 角色可同步/提问，`viewer` 仅可看状态/检索）；也可写 `env:变量名` 从环境变量读取。不要把真实令牌提交进仓库。
- `auto_push`：默认 `false`；开启后页面保存触发尽力推送。
- `wiki_url`：写入页面元数据「链接」字段的 Wiki 地址；留空时取 `public_url` 或 `http://127.0.0.1:<port>`。
- `category`：默认 `z-agenthub`（保留给回写场景）。
- `submit_token`：若设置，必须与 Z-AgentHub `rag.weaver.wiki_token` 一致，供 Weaver 回写审核队列；留空时本机默认放行。

### 2.2 Z-AgentHub（`z_agenthub.json`）

```json
{
  "deployment": {
    "host": "127.0.0.1",
    "port": 19200,
    "auth": {
      "enabled": true,
      "tokens": [
        {"token": "replace-with-your-token", "role": "operator", "user": "wiki-bridge"}
      ]
    }
  },
  "rag": {
    "enabled": true,
    "store_dir": ".z_agenthub/rag",
    "weaver": {
      "wiki_enabled": true,
      "wiki_base_url": "http://127.0.0.1:8790",
      "wiki_token": "",
      "wiki_timeout_s": 10,
      "wiki_category": "z-agenthub"
    }
  }
}
```

- `rag.enabled: true` 启用 Z-AgentHub 的 RAG/Weaver。
- `weaver.wiki_base_url` 指向 zWiki-LF；`wiki_token` 与 Wiki 的 `submit_token` 保持一致。
- `weaver.wiki_category` 是 **RAG 回写 Wiki 时的默认分类**，不是同步过滤条件。
- 两边都监听 `127.0.0.1` 时只在本机互通；跨机器/手机访问时把 `wiki_base_url` 与 `base_url` 换成局域网地址，并在防火墙放行端口。

## 3. 快速联调

1. 启动 zWiki-LF（带中文演示数据）：
   ```powershell
   python wiki_lf_service.py --demo --host 127.0.0.1 --port 8790
   ```
2. 准备 `z_agenthub.json`（按上节开启 `rag.enabled` 与 Weaver），启动 Z-AgentHub HTTP 服务：
   ```powershell
   python src\hub_server.py --config z_agenthub.json --host 127.0.0.1 --port 19200
   ```
3. 设置 `config/service.local.json` 的 `rag.base_url`/`token`（或环境变量 `Z_AGENTHUB_TOKEN`），重启 zWiki。首页「Z-AgentHub RAG 协同」卡片应显示「已连接」。
4. 一键验证双向链路：
   ```powershell
   python scripts\demo_rag_cooperation.py `
     --wiki http://127.0.0.1:8790 --hub http://127.0.0.1:19200 `
     --hub-token <operator-token> [--wiki-admin-token <token>] [--keep-submission]
   ```
   脚本依次验证 10 个检查点：Wiki 健康、Weaver 已连接、Weaver 同步、RAG 检索命中 `wiki:` 文档、Weaver 回写审核队列、队列可见、清理、Wiki 查询 RAG 状态、Wiki 调用 RAG 检索、Wiki 推送单页到 RAG。

## 4. 三种使用方式

### 4.1 LingoFuse（App `Wiki`，端点 `ipc:wiki`）

v0.3 新增 4 个 API（总计 24 个）：

- `wiki.rag_status` — `{probe?:true}`；返回 `configured/connected/base_url/rag_documents/rag_chunks/wiki_bridge/message`。未配置时 `mode=standalone`。
- `wiki.rag_sync` — `{slug?, full?, category?, max_pages?, token?}`；需 `admin_token`。带 `slug` 时推送单页到 RAG，否则调用 Weaver 全量/增量同步。
- `wiki.rag_search` — `{query, top_k?=5, alpha?, hybrid?}`；调用 RAG 混合检索，返回 `hits`。
- `wiki.rag_ask` — `{question, top_k?=5}`；调用 RAG 问答（需要 Z-AgentHub 已配置对话模型）。

### 4.2 CLI

```powershell
python wiki_cli.py rag status
python wiki_cli.py rag sync                 # Weaver 增量同步
python wiki_cli.py rag sync --full          # Weaver 全量重同步
python wiki_cli.py rag sync --slug 首页      # 只推送单页
python wiki_cli.py rag search "发布流程" --top-k 5
python wiki_cli.py rag ask "上线前要检查什么？"
```

未配置 `rag.base_url` 时 `rag status` 正常返回 `standalone`，`sync/search/ask` 返回 `INVALID_ARGUMENT` 提示，不影响其它命令。

### 4.3 HTTP JSON API

- `GET /api/rag?probe=1&force=0` — RAG 连接状态（`probe=0` 只看配置；`force=1` 跳过 5 秒缓存）。
- `POST /api/rag/sync` — `{slug?, full?, category?, max_pages?}`；需要 `admin_token`（`X-Wiki-Token`）。
- `POST /api/rag/search` — `{query, top_k?, alpha?, hybrid?}`。
- `POST /api/rag/ask` — `{question, top_k?}`。

Z-AgentHub 返回的 JSON 以顶层 `ok` 表示结果（不像 zWiki 使用 `{"ok":true,"data":...}` 信封），Wiki 的桥接层已做适配。

## 5. 独立运行与失败隔离

- **Wiki 独立运行**：`rag.base_url` 为空时，Wiki 不创建任何外部连接；Web、LingoFuse、审核队列、演示数据与手机端完全照旧。
- **RAG 独立运行**：Z-AgentHub 不配置 `weaver.wiki_base_url` 或 `wiki_enabled:false` 时，RAG 的文档上传、检索、问答与 8 个 RAG Demo 不受影响。
- **RAG 离线时**：Wiki 首页卡片显示「未连接 · Wiki 仍可独立运行」；保存页面不会被阻塞（`auto_push` 超时上限 2 秒、异常吞掉并记一条 `rag_push` 活动）；`wiki.rag_sync` 等调用返回明确错误。
- **删除页面**：目前不会自动删除 RAG 中已同步文档；可用 Z-AgentHub 的文档删除接口或重建索引清理。

## 6. 安全与运维建议

- 两套服务默认只监听本机或可信局域网；对外暴露前配置 `submit_token` / `admin_token` 与 Z-AgentHub `deployment.auth.tokens`。
- 令牌放在 `config/service.local.json`、`z_agenthub.local.json` 或环境变量，不写入仓库与日志。
- `token` 使用 `env:Z_AGENTHUB_TOKEN` 时，启动服务的进程需要能读到该环境变量。
- 健康检查 `/api/health` 只报告 `rag_configured`，不会反向探测 RAG，避免两边互相递归探测。

## 7. v0.3 实测记录

以下数据来自 2026-12-26 在单台 Windows x64 开发机上的真实双服务联调（Python 3.14）：zWiki-LF 以隔离配置启动在 `127.0.0.1:8790`（开启 RAG 客户端与 `auto_push`），Z-AgentHub Hub 以独立配置启动在 `127.0.0.1:19200`（`rag.enabled=true`、`weaver.wiki_enabled=true`、嵌入模式 `hash`）。两边只通过 HTTP 互通，未共享数据库或进程；以下令牌均为联调临时值，不写入仓库。

### 7.1 双向 HTTP 联调（`scripts\demo_rag_cooperation.py`）

联调前先经 Z-AgentHub 管理接口清空 RAG 索引，再执行一键联调脚本，输出 `RAG COOPERATION DEMO OK passed=10/10`：

1. **zWiki 健康检查**：`status=ok pages=13 revisions=18 pending=2 demo=demo rag_configured=true`。
2. **Weaver 已连接 Wiki**：`rag_docs=0 chunks=0 wiki_bridge=True`（RAG 索引为空，Wiki 桥接正常）。
3. **Weaver 同步 Wiki → RAG**：`total=13 ingested=13 unchanged=0 failed=0`。
4. **RAG 检索命中 Wiki 来源**：查询「指南」`hits=3`，来源 `wiki:新员工入职指南`，最高分 `0.589021`。
5. **Weaver 回写审核队列**：提交《Z-AgentHub RAG 回写：发布前检查清单》，`submission_id=8`、`status=pending`。
6. **Wiki 待审核队列可见**：待审核数量 `2 → 3`。
7. **清理联调提交**：`reject` 后待审核回到 `2`。
8. **Wiki 查询 RAG 状态**：`configured=true connected=true docs=13 chunks=63 auto_push=true`。
9. **Wiki 调用 RAG 检索**：查询「指南」`hits=3`。
10. **Wiki 推送单页到 RAG**：推送《开源 Wiki 选型对比（外部回传）》，`doc_id=doc_8b2c8ddf2165`，同源替换不新增文档。

补充观察：

- 首次以 `--demo-reset` 启动并开启 `auto_push` 时，未手工触发同步，RAG 已自动收到 `13 篇文档 / 63 个切块`，说明自动推送链路生效；随后 `Weaver sync` 返回 `ingested=0 unchanged=13 failed=0`，证明两边同源（`wiki:<slug>`）不会产生重复文档。
- 第二次先清空 RAG 再同步，得到 `ingested=13 unchanged=0 failed=0`，证明 Weaver 全量拉取链路同样完整。
- 保留了一条回写提交（`submission_id=9`，《Z-AgentHub RAG 回写：发布前检查清单》）用于截图，见 `screenshots/web/web_16_rag_review_queue.png`、`web_17_rag_review_detail.png`。

### 7.2 真实 LingoFuse 调用

另以 `App Wiki`、独立 IPC 端点启动同一配置的 zWiki-LF（端口 `127.0.0.1:8793`），用真实 LingoFuse 客户端调用 v0.3 API：

- `wiki.rag_status` → `configured=true connected=true docs=13 chunks=63 auto_push=true`。
- `wiki.rag_sync`（不带管理员令牌）→ `FORBIDDEN`，鉴权生效。
- `wiki.rag_sync`（带管理员令牌，`slug=首页`）→ `mode=page`，`doc_id=doc_2ae1ec326b83`，`status=unchanged`（同源内容未变，不产生重复或空更新）。
- `wiki.rag_search`（`query=入职, top_k=3`）→ `hits=3`，首条《新员工入职指南》。
- `wiki.rag_ask` → 当时 Z-AgentHub 未启动对话模型后端，返回结构化错误 `INTERNAL`（消息说明模型后端不可达），服务不崩溃、其它 API 不受影响；问答链路在 `--selftest` 的 mock Hub 中验证通过。配置好对话模型后即可返回带引用的答案。

### 7.3 截图与自检

- 截图（Edge CDP 真实运行画面）：`web_14_rag_home_connected.png`（浅色已连接）、`web_15_rag_home_connected_dark.png`（深色已连接）、`web_16_rag_review_queue.png`（回写审核队列）、`web_17_rag_review_detail.png`（回写详情）、`web_18_rag_home_standalone.png`（独立运行）、`web_m08_rag_home_connected.png`（手机端已连接，`innerWidth=390`、`scrollWidth=390` 无横向溢出）。
- `python wiki_lf_service.py --selftest` → `SELFTEST OK passed=54/54`；`python tests\lf_client_smoke.py ipc:wiki` → `SMOKE PASS passed=21/21`；`python -m py_compile` 通过。
- 联调中发现并修复：RAG 上游返回 5xx 时错误映射引用了未导入的常量 `E_INTERNAL`，已修复并补充「上游 500 → `INTERNAL`」自检项。

### 7.4 已知边界

- 实测针对 Z-AgentHub 仓库当前的 RAG / Weaver 工作树接口（`/api/weaver/status`、`/api/weaver/wiki/sync`、`/api/rag/search`、`/api/rag/ask`、`/api/rag/ingest`）；若对方后续调整字段，按同一契约适配即可。
- `rag.auto_push` 默认关闭；演示与联调时开启。删除 Wiki 页面不会自动删除 RAG 文档（见第 5 节）。