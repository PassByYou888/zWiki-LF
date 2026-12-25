# zWiki-LF Pascal Demo

本目录是 **zWiki-LF**（Wiki 信息系统 · LingoFuse 服务，App `Wiki`，端点 `ipc:wiki`，Python / Flask + SQLite 后端）的 Pascal / Lazarus 客户端演示源码，与本地工作副本 `<demo-dir>\` 对应。

## 目录结构

- `Common\` — 构建时由 `build_demo.ps1` 从 `clients\pascal\` 复制的客户端库（`Wiki.Types/Json/Protocol/Client/Service.Manager/Facade.pas`、`WikiDemo.Kit.pas`、LingoFuse 绑定）。
- `_1710_zWiki_Studio\` — LCL 图形界面 Demo（`.lfm` + `.pas` 成对，标题「zWiki-LF Studio」）：页面列表 + 搜索 + Markdown 正文编辑 + `wiki.put` 保存修订。
- `_1711_zWiki_Submitter\` — LCL 图形界面 Demo（「zWiki-LF Submitter」）：模拟外部工具流（爬虫 / 远程脚本）用 `wiki.submit` / `wiki.ingest` 提交条目到审核队列。
- `_1712_zWiki_Review\` — LCL 图形界面 Demo（「zWiki-LF Review」）：审核工作台，查看提交详情并用 `wiki.review` 批准入库或驳回。
- `screenshots\` — 三个 Demo 自动模式截图：`1710_zWiki_Studio.png`、`1711_zWiki_Submitter.png`、`1712_zWiki_Review.png`。
- `build_demo.ps1` — 一键构建脚本（复制 Common / DLL → 依次 `lazbuild` 三个工程）。
- `LEDGER.md` — Demo 编号与验收台账。

## 运行前提

- 服务端仓库 `<repo>`：`wiki_lf_service.py` + `src\zwikilf\`；本地配置 `<repo>\config\service.local.json` 可覆盖 `data_dir` / `log_dir`。
- 客户端 `TWIKIServiceManager` / `TWIKIFacade.EnsureService` 通过环境变量 `WIKI_LF_ROOT=<repo>` 自动查找并拉起服务；也可手动在 `<repo>` 运行 `python wiki_lf_service.py`。
- 服务端自检：`python wiki_lf_service.py --selftest`（20/20）；冒烟：`python tests\lf_client_smoke.py ipc:wiki`（17/17 PASS）。
- 运行 Demo 前设置 `$env:WIKI_LF_ROOT = '<repo>'`（可选 `$env:WIKI_LF_PYTHON` 指定 Python）。

## Demo 1710 · zWiki-LF Studio（桌面工作台）

```powershell
cd <demo-dir>
$env:WIKI_LF_ROOT = '<repo>'
.\Binary\_1710_zWiki_Studio.exe --auto --base=<repo> `
  --json=<demo-dir>\Binary\1710_zWiki_Studio.json `
  --log=<demo-dir>\Binary\1710_zWiki_Studio_run.log `
  --shot=<demo-dir>\screenshots\1710_zWiki_Studio.png
```

可选 `--title=首页`、`--summary=<修订摘要>`、`--append=0`（不追加示范行）。实跑：`DEMO_OK`，`首页` 保存为 r5，截图 1136x799。

## Demo 1711 · zWiki-LF Submitter（外部工具流提交台）

```powershell
.\Binary\_1711_zWiki_Submitter.exe --auto --base=<repo> `
  --json=<demo-dir>\Binary\1711_zWiki_Submitter.json `
  --log=<demo-dir>\Binary\1711_zWiki_Submitter_run.log `
  --shot=<demo-dir>\screenshots\1711_zWiki_Submitter.png `
  --title="爬虫回传：..." --dedupe=zcrawl:example.org/wiki-flow-034054
```

界面字段：来源工具、提交者、分类、摘要、条目标题、原始链接、标签、去重键、Markdown 正文（可直接在窗口里编辑改造）、提交按钮与日志框。实跑：`DEMO_OK`，生成 submission #8（pending），截图 1056x819。

## Demo 1712 · zWiki-LF Review（审核工作台）

```powershell
.\Binary\_1712_zWiki_Review.exe --auto --base=<repo> `
  --json=<demo-dir>\Binary\1712_zWiki_Review.json `
  --log=<demo-dir>\Binary\1712_zWiki_Review_run.log `
  --shot=<demo-dir>\screenshots\1712_zWiki_Review.png `
  --id=4 --action=none
```

`--action=approve|reject|none`（默认 `none` 只查看详情）；`--reviewer=`、`--note=` 覆盖审核人与备注；批准动作的截图在动作执行前抓取。实跑：`DEMO_OK`；`--id=8 --action=approve` 生成页面 `爬虫回传lingofuse-外部提交流实践-034054` r1，队列 `pending=1 · approved=3 · rejected=4`，截图 1096x799。

## 编译（FPC 3.2.2 / lazbuild）

```powershell
powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
```

- `Temp\zcore\` 需要本机 Z 核心单元（`Z.Core.pas` 等与 `*.inc`，不随仓库分发）；`-ZCoreDir` 或环境变量 `ZWIKI_ZCORE` 指向其所在目录。
- LingoFuse 运行库 4 个 DLL（`LingoFuse64.dll`、`z_ipc_64.dll`、`mimalloc64.dll`、`mimalloc-redirect.dll`）由使用者从本机 LingoFuse 发行目录复制到 `deploy\`；`build_demo.ps1` 会把它们复制到 `Binary\`。
- 三个工程 `OtherUnitFiles` 均为 `..\Common;..\Temp\zcore`，输出到 `Binary\`、中间文件在 `Temp\dcu\`；界面全部为 `.lfm` 窗体与 `.pas` 成对实现（保留 `{$R *.lfm}`），正文不小于 12pt。
- 截图统一用 `PrintWindow(PW_RENDERFULLCONTENT)` 抓窗体，不含鼠标指针。

## 与仓库的关系

Pascal 客户端库正式副本在 `clients\pascal\`；本目录 `Common\`、`Binary\`、`Temp\` 是构建产物（已在 `.gitignore` 中忽略），不要手改，改源头后重跑 `build_demo.ps1`。