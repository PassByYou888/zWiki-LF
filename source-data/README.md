# source-data

本目录说明 zWiki-LF 的原始证据来源与取样口径；大体积运行产物不随仓库提交。

- **离线自检**：`python wiki_lf_service.py --selftest` 在临时目录新建独立 SQLite 库，覆盖建页、提交、去重、审核建页、编辑修订、历史、diff、搜索、批量 ingest、回退、删除与 Web 路由，输出 `SELFTEST OK passed=20/20`。
- **LingoFuse 冒烟**：`python tests/lf_client_smoke.py ipc:wiki` 走真实 `ipc:wiki` 端点，逐个调用 `wiki.info`、`wiki.health`、`wiki.ping`、`wiki.get`、`wiki.list`、`wiki.search`、`wiki.put`、`wiki.history`、`wiki.diff`、`wiki.submit`、`wiki.submissions`、`wiki.submission`、`wiki.review`、`wiki.ingest`、`wiki.stats`、`wiki.recent`、`wiki.delete`，输出 `SMOKE PASS passed=17/17`。
- **Web UI 截图（11 张）**：`screenshots/web/web_01_home.png` 至 `web_11_recent.png`，为本机真实服务（`127.0.0.1:8790`）的浅色 / 深色界面截图，覆盖首页、页面、编辑预览、审核队列、审核详情、历史、diff、搜索、最近更改。
- **Pascal Demo 实跑证据**：`demos/pascal/screenshots/1710_zWiki_Studio.png`、`1711_zWiki_Submitter.png`、`1712_zWiki_Review.png` 为三个 LCL Demo 在 `--auto` 模式下的真实窗口截图（`PrintWindow`，无鼠标指针）；对应的运行日志与结果 JSON 记录在本地 `<demo-dir>/Binary/`，不随仓库提交，结果摘要见 `demos/pascal/LEDGER.md`。
- **种子内容**：首次启动时写入的 5 个示例页面与 1 条待审核提交为本项目原创示例文本，随 `src/zwikilf/service.py` 源码分发，不含任何第三方抓取内容。

以上所有数字均来自单台 Windows x64 机器的真实运行，只用于说明验证边界，不代表其他环境的性能承诺。