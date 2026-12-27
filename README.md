# zWiki-LF

**面向 Z 系与 Pascal 生态的 Wiki 信息系统（服务器 + 手机可浏览）：浏览器里编辑内容、每次保存生成可对比的修订记录；文档导入中心支持一键导入整个目录，覆盖 424 种格式（Office / 电子书 / 文本 / 数据配置 / 网页 / 284 种源代码后缀），所有源代码入库自动语法高亮；媒体与文件库支持任意图片、视频与整文件上传，上传时明确区分「整文件存档」与「拆分为知识库」，手机与电脑都能搜索、浏览、播放与下载；后台服务器原生提供标准 MCP（Streamable HTTP + stdio，30 个工具），前台维护台与外部提交页也可通过 Z-AgentHub 调用 MCP；外部工具流（爬虫、远程脚本、其它 LingoFuse 服务、Pascal 客户端）通过 LingoFuse / HTTP / MCP 提交条目进入审核队列，由人工批准入库或驳回。内置一套中文演示数据，点一下按钮就能马上跑起来看效果。**

zWiki-LF 是 z 系列独立仓库。服务端是一个常驻 Python 进程（`App Wiki`，端点 `ipc:wiki`），内置 Flask Web UI 与 SQLite 存储，默认监听 `0.0.0.0:8790`：本机打开 `http://127.0.0.1:8790/`，同一 Wi-Fi 下的手机打开 `http://<本机局域网 IP>:8790/` 即可浏览、搜索、播放媒体与下载文件。对外暴露 24 个 LingoFuse API、30 个 MCP 工具（`POST /mcp` 与 `python wiki_mcp.py --stdio`）与一组 HTTP JSON API：`wiki.info`、`wiki.health`、`wiki.ping`、`wiki.bye`、`wiki.shutdown`、`wiki.get`、`wiki.list`、`wiki.search`、`wiki.put`、`wiki.delete`、`wiki.submit`、`wiki.ingest`、`wiki.submissions`、`wiki.submission`、`wiki.review`、`wiki.history`、`wiki.diff`、`wiki.stats`、`wiki.recent`、`wiki.demo`、`wiki.rag_status`、`wiki.rag_sync`、`wiki.rag_search`、`wiki.rag_ask`。

内容的编辑改造体系由三层组成：**页面**（标题、slug、Markdown 正文、摘要、分类、标签、保护标记）、**修订**（每次保存追加一条 `rN`，支持历史列表、任意两版 unified diff、回退生成新修订）与**审核队列**（外部提交先进入 `pending`，批准后新建页面或按 `attach_mode` 追加/替换到既有页面，驳回只改状态不动页面）。所有写操作记录在活动流，可在 Web 的「最近更改」、`wiki.recent` 与 Pascal 审核工作台中回溯。

## v0.10 新增：图片 / 视频媒体与整文件库

- **任意媒体与文件上传**：新增 `/library`「媒体与文件库」页面与 API，支持上传图片、视频、音频、PDF、Office 文档、压缩包、源码等任意文件（默认单文件上限 2 GB，单批 100 个）；内容以 SHA-256 内容寻址不可变存储，相同文件自动去重，并记录标题、摘要、分类、标签、作者与来源。
- **上传时明确二选一**：**整文件存档（archive）**——原样存入 Wiki 服务器文件库，保留原始文件名、大小、MIME 与下载入口，不改写内容；**拆分为知识库（split）**——图片/视频/音频生成可播放、可嵌入的 Wiki 页面（重复拆分幂等，不重复追加修订），文档、文本、配置文件与 424 种源码文件直接进入现有文档转换与分卷、语法高亮流程，生成可搜索的 Wiki 页面；已存档的条目可随时再执行「拆分为知识库」。
- **手机与电脑都能用**：媒体库列表、类型/关键词筛选、详情页、原生 `<video>`/`<audio>` 播放器、图片灯箱预览与附件下载在桌面 1440px 与手机 390px 下均可用；视频支持 HTTP Range 206 断点拖动与 HEAD，安卓/iOS 手机浏览器可直接播放。
- **内部存储参考 Z 系数据设计**：采用 SQLite 元数据表 `library_items` + FTS5 trigram 全文索引 `library_fts` + 内容寻址 blob 目录 `data/library/blobs/<sha[:2]>/<sha[2:4]>/<sha>`，写入走临时文件加原子改名，读取支持流式分段；这一思路与 Z 系知识库 `ObjectData` 的不可变对象与 `Z.ZDB2.DataSet.SQL` 的索引分离设计保持一致。
- **全站搜索与编辑器贯通**：全站搜索 `/search` 同时混排 Wiki 页面与媒体/文件条目；编辑器工具栏新增「媒体库」按钮，可从已有条目一键插入 `![标题](/media/library/<sha>)`、`!video[标题](/media/library/<sha>)`、`!audio[标题](/media/library/<sha>)`；页面渲染支持视频、音频与图片，并对媒体 URL 做白名单校验。
- **MCP / CLI 同步升级**：新增 5 个 MCP 工具——`wiki_library_capabilities`、`wiki_library_list`、`wiki_library_get`、`wiki_library_submit`、`wiki_library_split`（MCP 工具总数 **30**，18 个只读 + 12 个写工具），外部智能体可直接投递本地路径文件、按模式归档/拆分或把已存档条目再拆分为页面；CLI 新增 `wiki_cli.py library list|get|submit|split|capabilities|stats`。
- **测试与验证**：新增 `tests/test_library.py`（12 个 unittest），全量 unittest **24 tests OK**，`--selftest` **120/120 PASS**；真实 Edge CDP 在桌面 1440×1050 与手机 390×844@2x 下逐页检查 23 个检查点，全部零横向溢出，视频 `readyState=4` 可播放，编辑器媒体选择器插入 `!video[]` 成功；`docs/screenshots/v10/` 保存 25 张真实截图。
- **安装包**：`zWiki-LF-Setup-0.10.0.exe` 与 `zWiki-LF-Portable-0.10.0.zip`。

## v0.9 新增：一键导入目录、424 种格式覆盖与全语言语法高亮

- **一键导入整个目录**：导入中心 `/import` 与 `POST /api/import/docs` 支持按目录递归扫描（本地磁盘、整盘、UNC 网络共享）、保留目录层级入库；上传区新增「一键上传整个目录」（`webkitdirectory`），一次选择整个文件夹即可自动遍历子目录、保留相对路径并转换入库。同一目录重复导入按 SHA-256 去重（已存在且未变化直接跳过），变化文件就地更新为新修订；后台任务实时显示扫描/导入/更新/跳过/失败计数与当前文件。
- **424 种格式全目录**：`src/zwikilf/formats.py` 建立统一格式目录，分为 6 组：Office 与办公文档 41 种（DOC/DOCX、XLS/XLSX/XLSB、PPT/PPTX、PDF、RTF、ODF/ODS/ODP、OFD、VSDX、iWork 等）、电子书与邮件 6 种（EPUB、MOBI、AZW3、FB2、MHTML、EML）、文本与 Markdown 21 种、数据/配置/标记 62 种（JSON/JSONL/YAML/TOML/CSV/TSV/XML/HTML/H5/INI/ENV 等）、网页 10 种、源代码 284 种；另识别 Makefile、Dockerfile、CMakeLists.txt、`package.json`、`go.mod`、`.env`、`.editorconfig` 等特殊文件名。
- **LingoFuse 与 Notepad++ 源代码全覆盖**：内置 110 种源代码语言、113 个 LingoFuse 相关扩展名，并对 LingoFuse 全部语言目录逐一映射；Notepad++ 官方语言清单的 95 种语言、243 个后缀全部覆盖（缺 0）。`.v` 依据内容自动区分 V 与 Verilog；Beef、C3、Cangjie（仓颉）、MoonBit、FreeBasic 等较新语言映射到相近词法器或内置 tokenizer。
- **所有源代码入库必高亮**：`src/zwikilf/highlight.py` 以 Pygments（随安装包内置 `Pygments>=2.18`，0.9.0 安装包内置 2.21.1、98 个原生 lexer）优先，自研 tokenizer 兜底，输出统一 `.code-block.hljs` 代码块（标题栏 + 语言标识 + token 配色），页面渲染、导入预览、英文/中文界面与手机端保持一致；不认识的围栏语言也会走兜底高亮，不再出现纯文本代码。
- **格式转换与语法高亮预览**：导入中心新增预览卡片，可先上传任意受支持文件（`.vue`、`.rs`、`.pas`、配置、办公文档等）查看转换后的 Markdown、识别到的语言、高亮引擎、字符数与警告，再决定是否正式入库。
- **大文本自动分卷**：超大日志/文本超过 480K 字符自动拆分为多页（默认每文件最多 80 卷），续页自动重新打开原始代码围栏语言，页面顶部生成「Parts · 分卷」导航，保证每卷仍可读、可搜索、可高亮。
- **MCP 与 CLI 同步升级**：新增 3 个 MCP 工具——`wiki_import_capabilities`、`wiki_import_docs`、`wiki_import_job`（MCP 工具总数达到 **25**，只读 15 个），支持通过 MCP 指定目录 `roots`/`paths`、格式组 `groups`/`exts`、自动分类与等待完成；CLI `wiki_cli.py import-docs` 默认 `category=auto`、单文件上限 64 MB，`--exts` 支持 `.py,.md,@office,@code`。
- **导入中心 UI 现代化**：桌面端格式组卡片 + 全选/清空/仅办公/仅源码快捷按钮、可展开 424 种格式清单、上传/预览/转换能力三栏并排、6 项 KPI 统计条；手机端 390px 单列布局、格式组/预览/上传均可操作，CDP 实测零横向溢出。
- **安装包**：`zWiki-LF-Setup-0.9.0.exe` 与 `zWiki-LF-Portable-0.9.0.zip` 将 Pygments 一并打入嵌入 Python 运行时，安装后无需联网即可高亮全部源代码。

## v0.8 新增：文档一键转 Markdown 入库、Ember & Slate 新 UI 与 ZSearch / Z-AgentChat 默认知识源

- **文档转换与批量导入中心**：新增 `/import` 页面、`wiki_cli.py import-docs` 与 `/api/import/docs*` API，支持 Word（DOCX）、PDF、PPTX、Excel（XLSX/XLSM）、HTML、Markdown、TXT/RTF、CSV/TSV、JSON/XML、EPUB 共 16 种格式；可扫描单文件、目录、整盘、服务器目录与 UNC 网络共享，后台任务实时显示扫描/导入/更新/跳过/失败计数。优先使用随安装包附带的 Microsoft MarkItDown，缺少时回退内置解析器（PDF 回退依赖 pdfplumber）。
- **FTS5 trigram 全文检索 + 自然语言多词覆盖**：SQLite FTS5 trigram 索引与 bm25 排序；长自然语言问题自动拆词并按覆盖度筛选，既支持精确短语也支持日常提问；`/api/search` 返回 `url=/wiki/<slug>`，`/api/health` 标注 `wiki_role=knowledge_source`。
- **ZSearch Studio / Z-AgentChat 默认知识源**：ZSearch 1.5 与 Z-AgentChat 3.3 自动探测本机 Wiki（默认 `http://127.0.0.1:8790`，可用 `ZWIKI_URL` 覆盖），在线时先检索 Wiki 再补充公共搜索引擎；Z-AgentChat 在 ZSearch 缺失时也能只凭 Wiki 完成回答。
- **Web UI 统一 Ember & Slate**：重写公共外壳、首页与导入中心，采用左侧竖向导航 rail、顶部全站搜索、余烬橙语义色板、浅/深双主题与手机响应式布局；首页展示知识流水线、来源统计与 Z-AgentHub RAG 协同状态。
- **验证与安装包**：`wiki_lf_service.py --selftest` **114/114 PASS**；端到端 PDF/DOCX 转换与重复导入去重通过；安装包 `zWiki-LF-Setup-0.8.0.exe` 内置 MarkItDown 转换引擎与 `zWiki-LF-Portable-0.8.0.zip` 便携包。

## v0.7 新增：English + 中文全链路双语、现代化 UI 与 MCP 全景整备

- **全链路双语（English + 中文为主，可扩展）**：Web 端按 `?lang=en|zh-CN` → Cookie → `Accept-Language` → 默认中文选择语言；导航、首页、搜索、编辑/手机编辑、维护台、提交页、审核台、错误页、`/llms.txt`、`/feed.xml`、`manifest` 全部双语；MCP 21 个工具的标题/描述/参数说明支持 `params.lang` 与 `_meta.lang` 切换；CLI 支持 `--lang` / `--demo-lang`；三款桌面工具与控制中心均可一键切换 中文 / EN 并记忆选择。
- **双语演示数据，装好即可跑**：内置中文演示站点与英文演示站点（`Nebula Labs International Team`，各 10 篇页面 + 6 条外部提交，含多版本、链接、审核队列）。首次启动同时写入中英文演示数据；Web 首页与 CLI 提供「加入演示数据（append）/ 使用演示数据（reset）」，`--demo-lang en|zh-CN` 可只加载一种语言。安装版实测新装与覆盖升级都会自动补齐全套双语数据。
- **Web UI v0.7 现代化重构**：重建 16 个页面模板、设计系统 CSS 与交互脚本——indigo 主色、浅色/深色主题、卡片化仪表盘、实时编辑预览、手机底部固定保存栏、移动端横向滚动导航、`/` 快捷键聚焦搜索、MCP 工具控制台（本地 Wiki MCP / Z-AgentHub 工具双语展示）、减少动效与打印样式；桌面 1440×1050 与手机 390×844 零横向溢出（CDP 实测）。
- **桌面工具现代化（LCL .lfm + .pas 成对）**：新增共享单元 `demos/pascal/Common/Wiki.UiKit.pas`（语言持久化 `%LOCALAPPDATA%\zWiki-LF\desktop_ui.ini`、统一配色与按钮样式）；`zWiki Studio`、`zWiki 提交台`、`zWiki 审核台` 统一浅色卡片设计、Z 品牌块、中文/EN 切换，保留原有 `--auto` 自动化与 LingoFuse 直连。
- **控制中心现代化 + MCP/Z-AgentHub 一体化**：`zWiki 控制中心` 重写为白卡片 + 彩色顶边状态卡（Wiki / 本地模型 / Z-AgentHub / OpenAI 网关）、中文/EN 切换、三种使用方式分区（桌面 GUI、Web/手机编辑、外部智能体 MCP），继续支持一键启动/停止、模型下载校验、复制手机地址、复制 MCP 配置与 OpenAI 示例；控制台日志对用户目录做 `%LOCALAPPDATA%` 缩写。
- **安装器现代化**：`zWiki-LF-Setup-0.8.0.exe`（SFX 提示、解压对话框与安装脚本均为中英双语；安装到 `%LOCALAPPDATA%\Programs\zWiki-LF`，免管理员）；`install.ps1` / `uninstall.ps1` / `build_installer.ps1` 统一 UTF-8 BOM，兼容 Windows PowerShell 5.1；构建管线支持完整桌面 Python 3.14 + PyInstaller 6.22 打包 Tkinter 控制中心；`zWiki-LF-Portable-0.8.0.zip` 解压即用。
- **验证**：服务自测 **114/114 PASS**；双语 Web/MCP 检查脚本 `fails=0`；安装版端到端 **28/28 PASS**（健康检查 v0.7.0、中英文页面、`/api/demo`、`/llms.txt` 双语默认、Wiki MCP initialize + 21 工具英文描述 + 中英文搜索、Z-AgentHub 21 个 `mcp__zwiki__*` 工具与调用、relay `/v1/models` + chat、三款安装版桌面工具 `--auto --lang=en`、`zWiki-ctl --headless --status --json` 4/4 服务）。
- **真实截图（`docs/screenshots/v07/`）**：`installer_prompt.png`、`icons_sheet.png`、`web_home_zh.png`、`web_home_en.png`、`web_page_en.png`、`web_console_en.png`、`web_editor_en.png`、`web_mobile_zh.png`、`web_mobile_en.png`、`web_mobile_editor_en.png`、`control_center_zh.png`、`control_center_en.png`、`studio_zh.png`、`studio_en.png`、`submitter_zh.png`、`submitter_en.png`、`review_zh.png`、`review_en.png`（内网 IP 已用 `<LAN-IP>` 脱敏；详见 [`docs/verification.md`](docs/verification.md) 的 v0.7.0 段）。

## v0.6 新增：Windows 安装程序（一键打包服务器 + 工具 + MCP + 本地大模型）

- **一个安装包全部装好**：`zWiki-LF-Setup-0.6.0.exe` 把 Wiki 服务器、zWiki Studio / 提交台 / 审核台、Z-AgentHub MCP 中枢、llama.cpp 本地模型运行时、嵌入 Python 3.12 与 LingoFuse 运行时打在一起；安装到当前用户目录，无需管理员权限，并创建开始菜单与桌面快捷方式。
- **zWiki 控制中心（图形界面）**：`zWiki 控制中心.exe` 提供四张状态卡（Wiki / 本地模型 / Z-AgentHub / OpenAI 网关）、一键启动与停止、模型下载与校验（断点续传、主备源）、打开数据/日志目录、复制手机地址、复制 MCP 配置 JSON、复制模型调用示例；窗口版无控制台弹窗，无界面参数（`--headless --setup --download-model --status --stop` 等）由同目录命令行孪生 `zWiki-ctl.exe` 承接，GUI 调用时自动委托。
- **下载模型即用**：首次运行自动下载 `Qwen3-0.6B-Q8_0.gguf`（ModelScope 主源、hf-mirror 备源，639,446,688 字节校验）；未下载完成时 Wiki 与 Z-AgentHub 仍可启动。下载完成后 llama.cpp 与 OpenAI 兼容网关随控制中心启动，模型别名 `qwen3-0.6b`。
- **三条使用路径**：① 图形界面 + Wiki 内置在线编辑器（`zWiki Studio` 桌面工具 / 网页 `/edit`、`/new`）；② Web UI 编辑工具（`/submit` 提交页、`/console` 维护台，桌面与手机均可）；③ 外部 AI 智能体经 MCP 操作（直连 `http://127.0.0.1:8790/mcp`，或经 Z-AgentHub `http://127.0.0.1:19261/mcp` 聚合）。
- **全套品牌图标**：控制中心、Studio、提交台、审核台、安装程序、服务器/Web/MCP、llama、CLI 等 12 套 ICO/PNG 图标由 `installer\icons\generate_icons.py` 统一生成；Web 端补齐 PNG/ICO favicon、192/512 图标、`apple-touch-icon` 与 `manifest.webmanifest`。
- **便携包**：`zWiki-LF-Portable-0.6.0.zip` 解压即用，配置/数据库/模型放在解压目录的 `userdata\`，不写系统目录。
- **安装/卸载脚本**：`installer\install.ps1` 支持 SFX 安装包与就地安装两种模式，写入 `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\zWiki-LF`；`uninstall.ps1` 先停服务再删快捷方式/程序（默认保留用户数据，`-PurgeUserData` 才清理）。
- 详细说明、端口、CLI、目录布局与排错见 [`docs/INSTALLER.md`](docs/INSTALLER.md)。

## v0.5 新增：线上编辑工作台 + 手机版编辑（与线下双端一起支持）

- **在线编辑工作台**：`/new` 与 `/edit/<slug>` 重写为完整编辑工作台——标题与可折叠页面设置、Markdown 工具栏（H2 / 粗体 / 斜体 / 引用 / 列表 / 编号 / 代码 / 代码块 / 链接 / 站内链 / 图片 / 表格 / 分隔线）、桌面端左侧编辑 + 右侧实时预览、字数/行数/阅读时长统计、`Ctrl/⌘+S` 保存等快捷键与编辑帮助。
- **手机版编辑**：960px 以下顶部「编辑 / 预览」标签切换单栏；640px 以下固定底部保存栏（预览切换 + 保存），工具栏横向滚动且按钮 ≥40px，正文 16px 防 iOS 缩放；阅读页新增手机底部「编辑本页 / 历史」快捷栏，手机上可完成新建、编辑、预览、保存全流程。
- **草稿自动保存与恢复**：编辑中 700ms 防抖把草稿写入本机 `localStorage`（`zwiki-draft:<slug>` / `zwiki-draft:new`），离开有未保存提醒；重新打开发现草稿时显示横幅，可「恢复草稿」或「丢弃草稿」；成功保存后自动清除草稿。
- **版本冲突保护**：`save_page(..., base_rev=...)` 使用乐观锁；编辑页提交携带 `base_rev`，若他人已先保存，返回 HTTP 409 并进入冲突对比页，可加载最新版继续编辑、查看差异，或明确选择「用我的版本覆盖保存」；新建页同名标题同样拦截。
- **双端一起支持**：线上 Web 与线下桌面/CLI/LingoFuse 共享同一 SQLite 存储、修订模型与审核队列；可一起运行也可独立运行，线下 `wiki.put`、`wiki_cli.py`、Pascal 客户端 24 个 LingoFuse API 保持兼容。
- **测试与截图**：`--selftest` 从 102 增至 **114/114 PASS**；真实 Edge CDP 浏览器功能与截图检查 **46/46 PASS**（工具栏、实时预览、手机标签切换、草稿恢复、手机保存、409 冲突、强制覆盖、手机新建、零 JS 报错、9 张截图零横向溢出）；新增 9 张真实截图（`web_28`–`web_30`、`web_m12`–`web_m17`）。

## v0.4 新增：后台原生 MCP + 前台维护台 + Z-AgentHub 双向绑定

- **后台 MCP 服务器**：`src/zwikilf/mcp.py` 提供 21 个工具（13 个只读 + 8 个写工具），同时支持 Streamable HTTP `POST /mcp`（协议 `2025-06-18`，Bearer / `X-MCP-Token` 鉴权，8 MiB 请求上限）与 stdio `python wiki_mcp.py --stdio`；支持 `initialize`、`ping`、`tools/list`、`tools/call`、`notifications/*`、`resources/list`、`prompts/list` 与批量请求。
- **前台维护台 `/console`**：可切换「Z-AgentHub 工具 / 本机 Wiki MCP」，支持工具筛选、schema 查看、JSON 参数、调用、结果 JSON 与耗时展示、错误态与一键复制；浏览器不接触任何令牌，由后端代理调用 Hub `/mcp`。
- **外部提交页 `/submit`**：结构化表单（来源工具名、提交者、标题、分类、标签、原始链接、去重键、摘要、目标页面、入库方式、Markdown 正文）+ 实时预览 + MCP 调用示例，提交后跳转审核详情。
- **Z-AgentHub 绑定**：`integrations/z-agenthub/z_agenthub.zwiki.json` 把 zWiki 登记为 `sources.mcp_servers`；Hub 启动后自动发现 21 个 `mcp__zwiki__*` 工具（总数 21 → 42），可经 Hub 调用 Wiki 工具，也可由 Wiki 维护台调用 Hub 其他工具。
- **独立或组合运行**：不配置 `agenthub.base_url` / `rag.base_url` 时，本机 MCP、页面维护、演示数据与手机端照常工作；配置后与 Z-AgentHub MCP / RAG 组合运行。
- **UI 重构**：三层语义 token、浅深主题、移动端 640px 布局（导航自动换行、工具面板单列、正文输入 300px）、空/加载/成功/错误态完整；详见 `docs/DESIGN.md` 与 `docs/UI_DESIGN.md`。
- **测试与文档**：`--selftest` 从 54 增至 **102/102 PASS**；真实双服务端到端 `scripts/test_mcp_agenthub.py` **35/35 PASS**；LingoFuse 冒烟保持 **21/21 PASS**；新增 `docs/MCP_API.md`、`docs/PRODUCT.md`、`docs/DESIGN.md`、`docs/UI_DESIGN.md`、`docs/verification.md` 与 11 张真实截图。

## v0.3 新增：与 Z-AgentHub RAG / Weaver 相辅相成

zWiki-LF 与 Z-AgentHub 的 RAG 子系统是两套**可各自独立运行、也可放在一起协同**的服务：Wiki 负责结构化页面、修订与审核，RAG 负责文档切块、混合检索与问答。配置对方地址后自动双向打通，不配置时各自照常工作。

- **RAG → Wiki**：Z-AgentHub Weaver 通过 `/api/health`、`/api/stats`、`/api/pages`、`/api/page/<slug>`、`/api/search` 拉取与实时检索 Wiki 页面（增量哈希同步，来源 `wiki:<slug>`），并通过 `/api/weaver/wiki/submit` → Wiki `/api/submit` 把 RAG 文档或回答回写审核队列，批准后建页或合并。
- **Wiki → RAG**：新增 `src/zwikilf/ragbridge.py`（纯标准库 HTTP 客户端）。在 `config/service.json` 的 `rag.base_url` 填 Z-AgentHub 地址、`rag.token` 填 Bearer 令牌（支持 `env:变量名`）后：首页「Z-AgentHub RAG 协同」卡片显示已连接状态与文档/切块计数；新增 LingoFuse `wiki.rag_status`、`wiki.rag_sync`、`wiki.rag_search`、`wiki.rag_ask`（总 API 20 → 24）、HTTP `GET /api/rag`、`POST /api/rag/sync|search|ask`、CLI `wiki_cli.py rag status|sync|search|ask`。
- **可选自动推送**：`rag.auto_push: true` 时，页面新建/编辑后尽力把该页推入 RAG（来源仍为 `wiki:<slug>`，与 Weaver 同源替换不重复）；RAG 离线时最多等 2 秒并只记一条 `rag_push` 活动，绝不阻塞或失败 Wiki 保存。
- **一键联调**：`python scripts\demo_rag_cooperation.py --wiki http://127.0.0.1:8790 --hub http://127.0.0.1:19200 --hub-token <token>` 依次验证 10 个双向检查点。完整配置与接口见 `docs\INTEGRATION_RAG.md`。真实双服务联调 `10/10` 通过：清空 RAG 后 Weaver 全量同步 13 页（`ingested=13 unchanged=0 failed=0`），RAG 检索命中 `wiki:` 来源文档，Weaver 回写审核队列，Wiki 调 RAG 状态/搜索/单页推送均成功。
- **兼容与测试**：`--selftest` 从 36 增至 54 项（含本地 mock Hub 的状态/同步/检索/问答/单页推送/自动推送/离线隔离/鉴权/HTTP API/首页卡片、上游 500 → `INTERNAL` 映射）；旧 Pascal 客户端与 1710–1712 Demo 无需改动。

## v0.2 功能：中文演示数据 + 手机端

**内置中文演示站点「星云科技团队知识库」**：`src\zwikilf\demo_data.py` 存放整套演示内容——11 篇中文页面（其中《首页》《新员工入职指南》《部署与发布手册》《2026 年 Q4 项目里程碑》各有多次编辑，共 16 个演示修订，可直接看历史与 diff）、6 条外部提交示例（2 条待审核：爬虫回传的 Python 3.14 摘要、远程巡检记录；2 条已批准并自动建页：《SQLite WAL 模式实践笔记》《开源 Wiki 选型对比（外部回传）》；2 条已驳回：广告垃圾、重复副本）。载入后共 13 个页面、18 个修订、待审核 2 条。

**两种载入方式（都在首页「演示数据」卡片一键完成）**：

- **加入演示数据**：保留现有页面与提交，只补充缺少的演示内容，可重复执行不会重复加入。命令行 `python wiki_lf_service.py --demo` 或 `wiki_cli.py demo load`；LingoFuse `wiki.demo` `{"action":"load"}`；HTTP `POST /api/demo` `{"action":"load"}`。
- **使用演示数据（重置）**：清空当前 Wiki 的全部页面、修订与提交，只保留演示内容，适合拿到就马上看效果。命令行 `python wiki_lf_service.py --demo-reset` 或 `wiki_cli.py demo reset`；LingoFuse `wiki.demo` `{"action":"reset"}`；HTTP `POST /api/demo` `{"action":"reset"}`。
- **查看状态**：返回演示页面/提交的已载入数量与 `mode`（off / partial / demo）。命令行 `wiki_cli.py demo status`；LingoFuse `wiki.demo` `{"action":"status"}`；HTTP `GET /api/demo`。

也支持在 `config\service.json` 里设置 `"demo_on_start": "append"` 或 `"reset"`，启动时自动载入。

**手机 / 服务器使用**：默认 `host` 为 `0.0.0.0`，启动日志会打印本机地址与手机访问地址（例如 `http://<LAN-IP>:8790/`）。Web 端已做移动端适配：640px 以下为手机布局（页头导航横向滑动、搜索框全宽、按钮 40px 以上触控高度、表格与代码块横向滚动、输入框 16px 防止 iOS 缩放），手机浏览器可正常浏览页面、搜索、看历史/diff、进审核队列；页面带 `manifest.webmanifest` 与图标，可「添加到主屏幕」。若手机打不开，请在 Windows 防火墙放行对应 TCP 端口。**注意**：Web 表单没有登录机制，监听 `0.0.0.0` 时请只在可信局域网使用；公网暴露前请配置 `submit_token` / `admin_token` 或前置反向代理鉴权。

## 本版本验证结果

以下数字均来自 2026-12-27 在单台 Windows x64 机器上的真实运行：

- `python wiki_lf_service.py --selftest` → `SELFTEST OK passed=120/120`（v0.10 在 114 项基础上新增 6 项媒体库检查：能力、归档、视频 Range/HEAD、拆分建页、搜索混排、MCP 工具）。
- `python -m unittest discover -s tests -p 'test_*.py'` → `Ran 24 tests ... OK`（含 v0.10 新增 `tests/test_library.py` 12 项：归档去重/统计、视频 Range/HEAD/download/416、SVG CSP、视频拆页、文档/源码拆分、超大与不支持拆分、已存档再拆、双语 UI、Web 表单上传、Markdown 媒体嵌入与编辑器、路径 API/MCP 工具、CLI）。
- 真实 Edge CDP 验收（v0.10）：对演示服务逐页检查 23 个检查点，桌面 1440px 与手机 390×844@2x 全部零横向溢出；视频 `readyState=4, duration=10.026667, controls=true`，媒体选择器加载 6 项并插入 `!video[产品演示视频](/media/library/<sha>)` 成功；`docs/screenshots/v10/` 共 25 张真实截图。
- v0.9 保留记录：`--selftest` 114/114、`tests/test_formats_highlight_import.py` 7/7、`tests/test_webimport.py` 5/5、424 种格式覆盖与 17 张 v0.9 截图。
- v0.5 Edge CDP 保留记录：`EDITOR UI CHECKS passed=46/46`。
- v0.4 保留记录：`--selftest` 102/102；真实双服务端到端 `scripts\test_mcp_agenthub.py` 35/35（MCP HTTP/stdio 协议、鉴权与错误码、21 个工具读写与错误、`/api/mcp/*` 与 `/api/agenthub/*`、`/console` 与 `/submit`、Hub 结果解包与错误归一化）；LingoFuse 冒烟保持 21/21；v0.4 截图 11 张（维护台浅/深色与 Hub 调用、本机调用、错误态、提交页填写、首页、审核队列/详情、手机端维护台/提交/首页）。
- v0.3 保留记录：`--selftest` 54/54、`lf_client_smoke.py` 21/21、`scripts\demo_rag_cooperation.py` 10/10（详见下文 v0.3 段与 `docs\INTEGRATION_RAG.md`）。
- `python tests\lf_client_smoke.py ipc:wiki` → `SMOKE PASS passed=21/21`（v0.2 的 19 项 + `wiki.rag_status` 独立运行判定 + 未配置时 `wiki.rag_search` 返回 `INVALID_ARGUMENT`；v0.3 未改动旧 API 行为，Pascal 协议保持兼容）。
- **真实双服务联调（v0.3）**：同时启动 zWiki-LF 与 Z-AgentHub Hub（各自独立配置）后 `scripts\demo_rag_cooperation.py` → `RAG COOPERATION DEMO OK passed=10/10`；清空 RAG 后 Weaver 全量同步 `total=13 ingested=13 unchanged=0 failed=0`，文档/切块 `13 / 63`，RAG 检索命中 `wiki:` 来源，Weaver 回写审核队列成功；另经真实 LingoFuse 端点验证 `wiki.rag_status`、`wiki.rag_sync`（无令牌 `FORBIDDEN`、有令牌单页推送 `unchanged`）、`wiki.rag_search` 均通过。`wiki.rag_ask` 在问答模型后端未启动时返回结构化 `INTERNAL`（不崩溃、不影响其它 API），mock Hub 下问答链路通过。详见 `docs\INTEGRATION_RAG.md` 第 7 节。
- v0.2 保留记录：`--demo-reset` 启动后 `pages_created=11 skipped=0 revisions=16 submissions=6 reviewed=4 -> mode=demo`，`/api/health` 返回 `demo_mode=demo pages=13 pending=2 revisions=18`；手机端 Edge CDP 模拟 390×844 @2x 实测首页/文章/搜索无横向溢出；20 张 v0.2 截图保存在 `screenshots\web\`。
- v0.3 截图：Edge CDP 真实截取 6 张（桌面已连接浅色/深色、RAG 回写审核队列与详情、独立运行卡片、手机端已连接首页），手机视口 `innerWidth=390`、`scrollWidth=390` 无横向溢出；全部保存在 `screenshots\web\`。
- Pascal 客户端库与 3 个 Lazarus Demo 在 v0.2/v0.3 中未改动；v0.1.0 首版实跑记录保留如下：1710 `DEMO_OK`（1136×799）、1711 `DEMO_OK`（1056×819）、1712 `DEMO_OK`（1096×799），FPC 3.2.2 + Lazarus `lazbuild` 三工程 `BUILD_OK`。
- `python -m py_compile` 检查全部 Python 源文件通过（v0.3 复跑）。
- v0.3 与真实 Z-AgentHub RAG / Weaver 联调记录见 `docs\INTEGRATION_RAG.md` 第 7 节。

## 环境要求

- Windows x64（Web UI、LingoFuse 服务与 Pascal 客户端均在此验证；Python 核心代码为纯标准库 + Flask，可移植到 Linux/macOS）。
- Python 3.11–3.14 之一，`pip install -r requirements\runtime.txt`（Flask、Werkzeug、markdown-it-py）；本版本在 Python 3.14 上验证。
- LingoFuse 运行时：Python 侧 `lingofuse` 包（本机安装，非必需，仅 `--web-only` 时不需要）；原生侧 4 个 DLL（`LingoFuse64.dll`、`z_ipc_64.dll`、`mimalloc64.dll`、`mimalloc-redirect.dll`）放入 `deploy\`，不提交进 Git。
- 编译 Pascal 需要 Lazarus 2.x（FPC 3.2.2）、Z 核心单元（`Z.Core` 等，来自本机核心库，编译期复制到 `demos\pascal\Temp\zcore`，不随仓库分发）。

## 快速开始

**最快的 Windows 方式（无需装 Python）**：运行 `zWiki-LF-Setup-0.10.0.exe`（中英双语安装提示），安装后打开「zWiki 控制中心」→ 等待模型下载完成 → 点「一键启动」；首次启动已自动写入中英文演示数据，打开 Wiki 首页即可浏览、搜索、编辑。之后可从控制中心打开 zWiki Studio、Wiki 首页/在线编辑、提交台/审核台与 MCP 配置；控制中心右上角可切换 中文 / EN。详见 [`docs/INSTALLER.md`](docs/INSTALLER.md)。也可以解压 `zWiki-LF-Portable-0.10.0.zip` 直接运行 `zWiki 控制中心.exe`。

从源码运行：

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
5. **（可选）与 Z-AgentHub RAG 协同**：保持 zWiki-LF 运行，在 Z-AgentHub 开启 `rag.enabled` 并把 `rag.weaver.wiki_base_url` 指向 `http://127.0.0.1:8790`；在 `config\service.local.json` 给 `rag.base_url` 填 Z-AgentHub 地址、`rag.token` 填 Bearer 令牌后重启，本机打开首页看到「Z-AgentHub RAG 协同 · 已连接」，再跑 `python scripts\demo_rag_cooperation.py --hub-token <token>` 验证双向 10 项。不配置 RAG 时 Wiki 独立运行，完全不受影响。详见 `docs\INTEGRATION_RAG.md`。
6. **MCP 与 Z-AgentHub 绑定（v0.4）**：
   - 后台原生 MCP：`POST http://127.0.0.1:8790/mcp` 或 `python wiki_mcp.py --stdio`；默认免令牌，可在 `config\service.local.json` 设置 `mcp.token`。
   - 浏览器维护台：打开 `http://127.0.0.1:8790/console`，可切换「Z-AgentHub 工具 / 本机 Wiki MCP」；外部提交页 `http://127.0.0.1:8790/submit`。
   - 绑定 Z-AgentHub：先启动 zWiki-LF，再用 `integrations\z-agenthub\z_agenthub.zwiki.json` 启动 Hub；Hub 工具数从 21 变为 42（含 21 个 `mcp__zwiki__*`）。在 `config\service.local.json` 设置 `agenthub.base_url` 与 `agenthub.token` 后，维护台默认经 Hub 调用。完整说明见 `docs\MCP_API.md` 与 `integrations\z-agenthub\README.md`。
7. **自检与冒烟**：
   ```powershell
   python wiki_lf_service.py --selftest
   python tests\lf_client_smoke.py ipc:wiki
   python scripts\test_mcp_agenthub.py --agenthub-dir <Z-AgentHub 目录>
   ```
8. **命令行使用**（`wiki_cli.py` 直接读写同一 SQLite 库，无需服务在跑）：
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
   python wiki_cli.py rag status
   ```
9. **编译并运行 Pascal Demo**（源码在 `demos\pascal\`）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
   $env:WIKI_LF_ROOT = (Get-Location).Path
   .\demos\pascal\Binary\_1710_zWiki_Studio.exe --auto --base=<repo>
   ```
   三个 Demo 的完整参数、实跑证据与已知事项见 `demos\pascal\README.md` 与 `demos\pascal\LEDGER.md`。

## Web UI 功能

- **页面**：首页按分类列出页面目录、最近更改与待审核数量；页面视图展示渲染后的 Markdown（表格、围栏代码、`[[wikilink]]` 内链与缺失提示）、标签、作者、来源、修订号、反向链接与历史列表。
- **演示数据**：首页「演示数据」卡片显示当前载入状态（未载入 / 部分载入 / 已载入演示数据）与「加入演示数据」「使用演示数据（重置）」两个按钮，并显示手机访问地址提示。
- **RAG 协同状态**：首页「Z-AgentHub RAG 协同」卡片显示独立运行 / 已连接 / 未连接（仍可独立运行），已连接时展示 RAG 文档数、切块数、嵌入模式与双向协同说明及自动推送开关状态。
- **在线编辑改造（v0.5）**：`/new`、`/edit/<slug>` 为在线编辑工作台，桌面端左编辑右预览，手机端「编辑 / 预览」切换 + 固定底部保存栏；Markdown 工具栏、字数/行数统计、草稿自动保存与恢复、离开提醒；保存带 `base_rev` 乐观锁，冲突时进入 409 对比页（加载最新版 / 查看差异 / 覆盖保存）。阅读页手机底部提供「编辑本页 / 历史」快捷栏。保存即生成新修订。支持历史查看、任意两版 diff、回退到旧版（生成新修订）、页面保护开关与删除。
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
- `wiki.rag_status` / `wiki.rag_sync` / `wiki.rag_search` / `wiki.rag_ask` — 可选 Z-AgentHub RAG 协同：查看连接状态、触发 Weaver 同步或推送单页、检索 RAG、向 RAG 提问（需要 `rag.base_url` 与令牌；`rag_sync` 需要 `admin_token`）。
- `wiki.bye` / `wiki.shutdown` — 客户端告别与服务退出。

错误码：`BAD_REQUEST`、`INVALID_ARGUMENT`、`NOT_FOUND`、`CONFLICT`、`FORBIDDEN`、`PAYLOAD_TOO_LARGE`、`INTERNAL`。完整字段、HTTP API 与表单路由见 `docs\API.md`；工作流见 `docs\WORKFLOW.md`；RAG 协同见 `docs\INTEGRATION_RAG.md`；Pascal 客户端见 `docs\PASCAL_CLIENT.md`；构建运行见 `docs\BUILD_AND_RUN.md`。

## 仓库结构

- `wiki_lf_service.py` — 服务入口（LingoFuse App `Wiki` + 可选 Flask Web UI），支持 `--web-only`、`--no-web`、`--info`、`--health`、`--selftest`、`--demo`、`--demo-reset`。
- `wiki_cli.py` — 命令行客户端：`serve`、`list`、`get`、`search`、`put`、`submit`、`ingest`、`submissions`、`review`、`history`、`diff`、`stats`、`recent`、`export`、`import`、`demo`、`rag`。
- `src\zwikilf\` — `config.py`（含局域网地址探测、`mcp`、`agenthub` 与 `rag` 配置）、`proto.py`、`store.py`（SQLite 表结构）、`markdown_view.py`（markdown-it-py + wikilink 解析）、`demo_data.py`（内置中文演示数据）、`ragbridge.py`（可选 Z-AgentHub RAG / Weaver 客户端）、`mcp.py`（原生 MCP 核心：HTTP + stdio、21 个工具）、`agenthub_mcp.py`（Z-AgentHub MCP 客户端与结果归一化）、`service.py`（业务核心 + 演示数据载入 + RAG 钩子）、`lfbridge.py`（LingoFuse 暴露 24 个 API）、`web.py`（Flask 应用 + `/mcp` + `/api/mcp/*` + `/api/agenthub/*` + `/api/demo` + `/api/rag*`）。
- `wiki_mcp.py` — MCP stdio / `--info` / `--list-tools` 入口。
- `web\` — 15 个 Jinja 模板（`base`、`index`、`console`、`submit`、`page`、`edit`、`conflict`、`history`、`diff`、`review`、`review_detail`、`search`、`recent`、`404`、`error`）与 `static\wiki.css`（v0.5 三层 token、在线编辑工作台与手机端规则）、`static\wiki.js`、`static\icon.svg`。
- `clients\pascal\` — Pascal 客户端库：`Wiki.Types`、`Wiki.Json`、`Wiki.Protocol`、`Wiki.Client`、`Wiki.Facade`、`Wiki.Service.Manager`、`WikiDemo.Kit` 与 `lingofuse_import.pas`、`lingofuse_helper.pas`。
- `demos\pascal\` — 三个 LCL Demo 源码（1710 / 1711 / 1712）、`build_demo.ps1`、`README.md`、`LEDGER.md`、`screenshots\`。
- `tests\lf_client_smoke.py` — 21 项 LingoFuse 冒烟。
- `scripts\` — `start_service.ps1`、`stop_service.ps1`、`demo_rag_cooperation.py`（zWiki × Z-AgentHub RAG 双向联调脚本）、`test_mcp_agenthub.py`（真实 zWiki + 真实 Z-AgentHub 35 项端到端测试）。
- `integrations\z-agenthub\` — Z-AgentHub 绑定配置示例 `z_agenthub.zwiki.json` 与接入说明。
- `screenshots\web\` — Web UI 真实截图（v0.2 20 张、v0.3 6 张、v0.4 11 张、v0.5 9 张，共 46 张，见下）。
- `docs\` — `API.md`、`PASCAL_CLIENT.md`、`BUILD_AND_RUN.md`、`WORKFLOW.md`、`INTEGRATION_RAG.md`、`MCP_API.md`、`PRODUCT.md`、`DESIGN.md`、`UI_DESIGN.md`、`verification.md`。
- `config\`、`requirements\`、`deploy\`（本地 DLL，忽略提交）、`docs\`、`source-data\`、`LICENSES\`、`LICENSE`、`THIRD_PARTY_NOTICES.md`、`llms.txt`、`CHANGELOG.md`。

## 依赖关系

- Python 运行时依赖：Flask（BSD-3-Clause）、Werkzeug（BSD-3-Clause）、markdown-it-py（MIT），通过 `requirements\runtime.txt` 安装；数据库使用 Python 标准库 `sqlite3`；不需要任何模型权重或 GPU。
- LingoFuse：Python 侧从本机已安装的 `lingofuse` 包导入绑定（MIT，作者老张，不随仓库分发），原生侧使用 `deploy\` 中四个 DLL（不随 Git 分发）；Pascal 侧使用 `clients\pascal\lingofuse_import.pas`、`lingofuse_helper.pas`（MIT，未修改）。
- Pascal 编译依赖：FPC 3.2.2、Lazarus LCL（三个 Demo）、Z 核心单元（`Z.Core` 等，来自本机核心库，不随仓库分发）。
- 参考项目：zCrawl-LF（服务骨架、Pascal 客户端单元风格与 Demo 布局；本项目的「爬虫回传示例」即对应 zCrawl-LF 的爬虫输出）、zCaption-LF / zTTS（LingoFuse 服务化范式）；上游 Flask（https://github.com/pallets/flask ）、markdown-it-py（https://github.com/executablebooks/markdown-it-py ）。演示站点人物、制度与数值均为虚构内容。

## Z 系工具体系与仓库互链

- 工具体系底座：Z-AgentHub（含 Z-AgentHub RAG 信息支持子系统）。
- 依赖 Z-AgentHub 的工具：Z-AgentHub RAG、Z-AgentChat、ZSearch Studio、zWiki-LF。
- 层级关系：Z-AgentChat 是最高层应用；其下为中间层 ZSearch Studio；底座为 Z-AgentHub（含 RAG）。
- 检索链路：Z-AgentChat 触发搜索时，把搜索请求转给 ZSearch Studio；ZSearch Studio 按当前环境决定是否检索 zWiki-LF，并同时把查询转给 Z-AgentHub RAG。
- 本仓库定位：本仓库是 Z 系工具体系的本地知识库；依赖 Z-AgentHub（RAG / Weaver），被 ZSearch Studio 与 Z-AgentChat 自动检索。

### 其他 Z 系工具仓库

- Z-Studio Desktop：https://github.com/PassByYou888/Z-Studio
- Z-AgentHub（含 RAG）：https://github.com/PassByYou888/Z-AgentHub
- Z-AgentChat：https://github.com/PassByYou888/Z-AgentChat
- ZSearch Studio：https://github.com/PassByYou888/ZSearch-Studio
- Z-MediaStudio：https://github.com/PassByYou888/Z-MediaStudio
- Z.ImLang Studio：https://github.com/PassByYou888/Z-ImLang
- zCaption Studio（zCaption-LF）：https://github.com/PassByYou888/zCaption-LF
- zFileTunnel-LF：https://github.com/PassByYou888/zFileTunnel-LF
- Z-Snap：https://github.com/PassByYou888/Z-Snap
- zSDCPP-LF（zSDStudio）：https://github.com/PassByYou888/zSDCPP-LF
- zShell（远程执行工作室）：https://github.com/PassByYou888/zShell

## 技术体系构成

- **S07 跨语言 RPC 与分布式系统** — LingoFuse 服务（App `Wiki`，端点 `ipc:wiki`）、JSON envelope v1 协议、24 个 API、Pascal 客户端 7 单元 + 2 个 LingoFuse 绑定单元、`TWIKIServiceManager` 自动拉起与附着管理。
- **Wiki 内容与修订治理** — SQLite 页面 / 修订 / 提交 / 活动四表、每次保存追加修订、unified diff、回退成新修订、页面保护、wikilink 解析与反向链接、LIKE 搜索。
- **外部工具流审核** — `wiki.submit` / `wiki.ingest` / HTTP `/api/submit` 入队、`dedupe_key` 与 URL 去重、`wiki.review` 批准建页或按 `attach_mode` 追加/替换、驳回留痕。
- **演示数据与移动端** — 内置中文演示数据集（11 页 + 6 条提交，加入/重置两种模式，CLI / Web / LingoFuse / HTTP 四入口）、`0.0.0.0` 服务器监听与局域网地址探测、手机响应式布局与 PWA manifest。
- **Z-AgentHub RAG 协同** — 可选双向桥接：Weaver 通过公开 HTTP API 拉取/检索 Wiki 并回写审核队列；Wiki 通过 `ragbridge.py` 调用 RAG 状态/同步/检索/问答、支持自动推送单页、离线完全隔离；`scripts\demo_rag_cooperation.py` 验证双向闭环。
- **本地 Web UI 与可发现性** — Flask 12 模板、markdown-it-py 实时预览、浅色/深色主题、RSS、sitemap、`llms.txt`、`robots.txt`。

## 代码量统计

只统计仓库内源码文件（排除二进制、构建产物、运行数据、第三方绑定）。统计口径：物理行数；代码行排除空行与纯注释行。

- 共 53 个代码文件，18,681 物理行，16,284 代码行。
- Python：18 个文件，6,708 物理行，5,743 代码行（服务入口、`wiki_cli.py`、`wiki_mcp.py`、`src\zwikilf\*` 含 `demo_data.py`、`ragbridge.py`、`mcp.py`、`agenthub_mcp.py`、`tests\lf_client_smoke.py`、`scripts\demo_rag_cooperation.py`、`scripts\test_mcp_agenthub.py`）。
- Pascal：12 个文件，8,352 物理行，7,076 代码行（客户端 7 单元、LingoFuse 绑定 2 单元、3 个 Demo 的 `.pas`）。
- PowerShell：3 个文件，139 物理行，114 代码行（`scripts\start_service.ps1`、`scripts\stop_service.ps1`、`demos\pascal\build_demo.ps1`）。
- Lazarus 窗体：3 个文件，697 物理行（3 个 `.lfm`）。
- Web（HTML / JS / CSS / SVG）：17 个文件，2,785 物理行，2,654 代码行。

## AI 重生成成本假设估算

以下为假设性估算，不代表实际发生费用，代码不一定全部由 AI 生成。沿用保守口径：阅读按 20 倍输入 token、生成按 8 倍输出 token 计。

- 工程输入约 18,681 × 20 = 373,620 tokens；输出约 18,681 × 8 = 149,448 tokens；合计约 523,068 tokens。
- 低价编码套餐价格约 CNY 184 / 464k token：约 CNY 207（USD 29）。
- 高档前沿模型价格约 CNY 395 / 464k token：约 CNY 445（USD 62）。
- 另需人工审阅、演示内容整理、真实服务截图核对与 Pascal 编译验证，均未计入上述金额。

## Demo 与真实截图

截图分多组：Lazarus/FPC 图形 Demo、Web UI 桌面端与手机端（各版本真实 Edge 截图）。v0.10 媒体与文件库的 25 张真实截图保存在 [`docs/screenshots/v10/`](docs/screenshots/v10/)，包含媒体库与上传、媒体网格（中/英/深色）、视频播放与文件详情、归档压缩包详情、搜索混排、视频/文档拆分生成的 Wiki 页面、编辑器媒体选择器与插入效果，以及桌面 1440px 与手机 390×844 两套布局。

![v0.10 中文媒体与文件库](docs/screenshots/v10/library_upload_zh.png)

![v0.10 中文媒体网格](docs/screenshots/v10/library_grid_zh.png)

![v0.10 视频详情与播放](docs/screenshots/v10/library_item_video_zh.png)

![v0.10 编辑器媒体选择器](docs/screenshots/v10/editor_media_picker_zh.png)

![v0.10 手机端媒体网格](docs/screenshots/v10/library_grid_mobile_zh.png)

![v0.10 手机端视频播放](docs/screenshots/v10/library_item_mobile_zh.png)

v0.9 导入中心与全语言高亮截图在 [`docs/screenshots/v09/`](docs/screenshots/v09/)，v0.7 双语界面截图在 [`docs/screenshots/v07/`](docs/screenshots/v07/)。

以下为早期 Lazarus Demo 与 v0.2 演示数据截图（全部为真实运行画面的原始 PNG）。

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

**v0.3 RAG 协同（浅色）** — 首页新增「Z-AgentHub RAG 协同」卡片：已连接状态、RAG 索引 `13 篇文档 · 63 个切块 · hash`、双向协同说明与自动推送已开启；右侧最近更改可见 RAG 同步与 Weaver 回写记录。

![zWiki-LF v0.3 RAG connected home light](screenshots/web/web_14_rag_home_connected.png)

**v0.3 RAG 协同（深色）** — 同一协同首页在深色主题下的显示，卡片、RAG 索引与审核队列保持全站深色可读。

![zWiki-LF v0.3 RAG connected home dark](screenshots/web/web_15_rag_home_connected_dark.png)

**v0.3 RAG 回写审核队列** — Z-AgentHub Weaver 通过 `/api/weaver/wiki/submit` 回写的 2 条中文提交（「退换货政策」演示页与「Z-AgentHub RAG 回写：发布前检查清单」）与演示提交一起进入待审核队列。

![zWiki-LF v0.3 RAG review queue](screenshots/web/web_16_rag_review_queue.png)

**v0.3 RAG 回写审核详情** — 回写条目《Z-AgentHub RAG 回写：发布前检查清单》的摘要、来源 `z-agenthub-weaver`、标签与渲染预览，由人工批准入库或驳回。

![zWiki-LF v0.3 RAG review detail](screenshots/web/web_17_rag_review_detail.png)

**v0.3 独立运行模式** — 未配置 `rag.base_url` 时首页卡片显示「独立运行」，说明如何与 Z-AgentHub RAG / Weaver 一起运行；编辑、搜索、审核等全部功能照常可用。

![zWiki-LF v0.3 RAG standalone home](screenshots/web/web_18_rag_home_standalone.png)

**v0.3 手机端 RAG 协同首页** — 390×844 @2x 手机视口：演示数据卡片与「Z-AgentHub RAG 协同 · 已连接」卡片依次排列，无横向溢出，手机上可继续浏览与搜索。

![zWiki-LF v0.3 RAG connected mobile](screenshots/web/web_m08_rag_home_connected.png)

**v0.4 维护台（浅色）** — `/console` 默认经 Z-AgentHub 调用 `mcp__zwiki__wiki_search`：状态卡显示本机 MCP 21 工具、Hub 42 工具（Wiki 21 个）、RAG 独立运行与演示数据；结果区展示来源、耗时与搜索 JSON。

![zWiki-LF v0.4 MCP console light](screenshots/web/web_19_mcp_console_light.png)

**v0.4 维护台（深色）** — 同一维护台在深色主题下的显示，工具列表、schema、JSON 与结果区保持可读。

![zWiki-LF v0.4 MCP console dark](screenshots/web/web_20_mcp_console_dark.png)

**v0.4 本机 Wiki MCP 调用** — 切换到「本机 Wiki MCP」直接调用 `wiki_search`，不依赖 Hub。

![zWiki-LF v0.4 local MCP call](screenshots/web/web_21_mcp_console_local_call.png)

**v0.4 工具错误态** — 调用 `wiki_get_page` 缺少必填参数时显示 `INVALID_ARGUMENT: slug is required` 与红色错误 JSON。

![zWiki-LF v0.4 MCP error state](screenshots/web/web_25_mcp_console_error_state.png)

**v0.4 外部提交页** — `/submit` 填写完成：来源 crawler-demo、标题、标签、正文与右侧实时预览，右侧栏给出 MCP 调用示例。

![zWiki-LF v0.4 MCP submit filled](screenshots/web/web_22_mcp_submit_filled.png)

**v0.4 首页（浅色）** — 新增「MCP 与 Z-AgentHub」卡片（21 工具 / Hub 已配置），演示数据与审核队列入口保持原样。

![zWiki-LF v0.4 MCP home light](screenshots/web/web_23_mcp_home_light.png)

**v0.4 审核队列** — 外部提交（含 MCP 提交）统一进入待审核队列。

![zWiki-LF v0.4 MCP review queue](screenshots/web/web_26_mcp_review_queue.png)

**v0.4 审核详情** — 单条提交的摘要、来源、去重键、目标 slug、渲染预览与批准/驳回表单。

![zWiki-LF v0.4 MCP review detail](screenshots/web/web_27_mcp_review_detail.png)

**v0.4 手机端维护台** — 390×844 @2x：导航自动换行，状态卡单列，工具列表限高可滚动，可切换来源并调用。

![zWiki-LF v0.4 MCP console mobile](screenshots/web/web_m09_mcp_console_mobile.png)

**v0.4 手机端外部提交** — 表单单列排列，Markdown 正文与预览完整可见。

![zWiki-LF v0.4 MCP submit mobile](screenshots/web/web_m10_mcp_submit_mobile.png)

**v0.4 手机端首页** — 演示数据、MCP 与 Z-AgentHub 卡片、页面目录在手机上完整显示，无横向溢出。

![zWiki-LF v0.4 MCP home mobile](screenshots/web/web_m11_mcp_home_mobile.png)

**v0.5 在线编辑工作台（桌面浅色）** — `/edit/部署与发布手册`：标题与页面设置、Markdown 工具栏、左侧原文编辑与右侧实时预览，底部显示字数/行数与预览状态。

![zWiki-LF v0.5 online editor desktop light](screenshots/web/web_28_online_editor_desktop_light.png)

**v0.5 在线编辑工作台（桌面深色）** — 同一工作台在深色主题下的显示，工具栏、正文与预览保持可读。

![zWiki-LF v0.5 online editor dark](screenshots/web/web_29_online_editor_dark.png)

**v0.5 版本冲突对比页** — 两处同时编辑后保存旧版本，返回 409 冲突页并列展示最新版本 r2 与你的版本 r1，可加载最新版、查看差异或明确覆盖保存。

![zWiki-LF v0.5 online editor conflict](screenshots/web/web_30_online_editor_conflict.png)

**v0.5 手机版编辑（编辑态）** — 390×844 @2x：顶部「编辑 / 预览」标签、横向滚动 Markdown 工具栏、16px 正文编辑区与固定底部保存栏。

![zWiki-LF v0.5 mobile editor edit](screenshots/web/web_m12_online_editor_mobile_edit.png)

**v0.5 手机版编辑（预览态）** — 切换到「预览」标签后单栏展示实时渲染结果，底部按钮变为「继续编辑 / 保存修改」。

![zWiki-LF v0.5 mobile editor preview](screenshots/web/web_m13_online_editor_mobile_preview.png)

**v0.5 手机版页面设置** — 展开页面设置可编辑分类、标签、作者与修改摘要，表单单列、输入框 16px。

![zWiki-LF v0.5 mobile editor settings](screenshots/web/web_m14_online_editor_mobile_settings.png)

**v0.5 手机端草稿恢复** — 编辑中离开后草稿自动保存在本机，重新打开显示「发现未保存草稿」横幅，可恢复或丢弃。

![zWiki-LF v0.5 mobile editor draft](screenshots/web/web_m15_online_editor_mobile_draft.png)

**v0.5 手机端版本冲突页** — 手机上的 409 冲突对比页，最新版本与你的版本纵向堆叠，三个操作按钮全宽。

![zWiki-LF v0.5 mobile editor conflict](screenshots/web/web_m16_online_editor_mobile_conflict.png)

**v0.5 手机阅读页快捷编辑栏** — 文章页底部固定「编辑本页 / 历史」栏，手机浏览时一键进入在线编辑。

![zWiki-LF v0.5 mobile page edit bar](screenshots/web/web_m17_online_editor_mobile_page_editbar.png)

**v0.9 导入中心（中文桌面）** — `/import`：6 项 KPI 统计条、一键导入本地目录 / 整盘 / 网络共享、网页镜像、424 种格式与 110 种语言高亮能力。

![zWiki-LF v0.9 import center zh](docs/screenshots/v09/import_zh.png)

**v0.9 格式组选择（中文桌面）** — 按 Office / 电子书 / 文本 / 数据配置 / 网页 / 源代码 6 组筛选，支持全选、清空、仅办公、仅源码快捷按钮。

![zWiki-LF v0.9 format groups zh](docs/screenshots/v09/import_formats_zh.png)

**v0.9 全部格式清单（中文桌面）** — 可展开的 424 种格式清单，逐一列出扩展名、所属分组与高亮语言。

![zWiki-LF v0.9 format catalog zh](docs/screenshots/v09/import_catalog_zh.png)

**v0.9 上传与一键上传目录（中文桌面）** — 浏览器选择任意文件或整个文件夹，自动遍历子目录、保留目录层级、按 SHA-256 去重并分卷入库。

![zWiki-LF v0.9 upload directory zh](docs/screenshots/v09/import_upload_zh.png)

**v0.9 格式转换与语法高亮预览（中文桌面）** — 上传 Vue SFC 文件后先看转换结果与真实 token 高亮，再决定入库。

![zWiki-LF v0.9 preview highlight zh](docs/screenshots/v09/import_preview_zh.png)

**v0.9 导入后的 Rust 页面（中文桌面）** — 导入 `main.rs` 自动归入「源代码」分类，页面内代码块带标题栏、语言标识与完整高亮。

![zWiki-LF v0.9 imported Rust page](docs/screenshots/v09/wiki_code_highlight_zh.png)

**v0.9 超大日志自动分卷（中文桌面）** — 1.15 MB 日志自动拆分为多卷，顶部提供「Parts · 分卷」导航，续卷保留代码围栏与高亮。

![zWiki-LF v0.9 large log parts](docs/screenshots/v09/wiki_parts_zh.png)

**v0.9 导入中心（中文深色主题）** — 同一导入中心在深色主题下的显示。

![zWiki-LF v0.9 import center dark](docs/screenshots/v09/import_zh_dark.png)

**v0.9 Import Center（English desktop）** — full English UI for format groups, upload, preview and capability report.

![zWiki-LF v0.9 import center en](docs/screenshots/v09/import_en.png)

**v0.9 Upload directory（English desktop）** — file picker and one-click whole-directory upload with format-group filter.

![zWiki-LF v0.9 upload directory en](docs/screenshots/v09/import_upload_en.png)

**v0.9 Convert & highlight preview（English desktop）** — Rust source preview with language, engine and character-count badges.

![zWiki-LF v0.9 preview highlight en](docs/screenshots/v09/import_preview_en.png)

**v0.9 手机端导入中心（390×844 @2x，中文）** — 单列卡片布局，顶部搜索、语言/主题切换与底部导航完整可用，零横向溢出。

![zWiki-LF v0.9 import center mobile zh](docs/screenshots/v09/import_mobile_zh.png)

**v0.9 手机端格式组（中文）** — 格式组卡片在手机上单列排列，可勾选分组后再选择文件或目录。

![zWiki-LF v0.9 mobile format groups zh](docs/screenshots/v09/import_mobile_formats_zh.png)

**v0.9 手机端上传区（中文）** — 选择文件、一键上传整个目录、自动分类与入库方式在手机上一屏可操作。

![zWiki-LF v0.9 mobile upload zh](docs/screenshots/v09/import_mobile_upload_zh.png)

**v0.9 手机端高亮预览（中文）** — 预览 Vue SFC 后的真实高亮结果，代码块内部横向滚动、页面不溢出。

![zWiki-LF v0.9 mobile preview zh](docs/screenshots/v09/import_mobile_preview_zh.png)

**v0.9 Import Center（English mobile）** — English mobile import center at 390×844 with zero horizontal overflow.

![zWiki-LF v0.9 import center mobile en](docs/screenshots/v09/import_mobile_en.png)

**v0.9 手机端导入后的 Rust 页面（中文）** — 手机上阅读带语法高亮的源代码页面。

![zWiki-LF v0.9 mobile Rust page](docs/screenshots/v09/wiki_code_highlight_mobile_zh.png)

## 关于作者

**老张（Lao Zhang）** — 独立开发者，z 系列开源工具。

- QQ: 600585
- GitHub: [PassByYou888](https://github.com/PassByYou888)
- Gitee: [passbyyou888](https://gitee.com/passbyyou888)
- ModelScope: [PassByYou888](https://www.modelscope.cn/models/PassByYou888)