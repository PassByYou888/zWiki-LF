# zWiki-LF 文档导入中心与全语言语法高亮（v0.9.0）

导入中心把「一键导入整个目录」、424 种格式识别、格式转换、超大文本分卷、全语言语法高亮预览和后台任务追踪放在同一个 `/import` 页面，同时提供 CLI 与 MCP 两种自动化入口。桌面与手机浏览器操作的是同一套接口和 SQLite 数据。

## 功能总览

- **一键导入目录**：服务端递归扫描一个或多个本地目录、整盘根目录、UNC 网络共享；浏览器端「一键上传整个目录」选择文件夹后自动遍历子目录并保留相对路径。
- **424 种格式**：Office 41、电子书与邮件 6、文本与 Markdown 21、数据/配置/标记 62、网页 10、源代码 284，共 6 组。
- **全语言语法高亮**：110 种源代码语言，Pygments 优先（打包内置 Pygments 2.21.1，98 个原生 lexer），内置 tokenizer 兜底，任何代码围栏都不会退化成无高亮纯文本。
- **转换与高亮预览**：上传任意受支持文件即可先看 Markdown 转换结果、识别语言、引擎、字符数与警告，不会写入 Wiki。
- **大文本自动分卷**：超过 480K 字符的文本/日志按卷拆分（默认每文件最多 80 卷），续卷重新打开原代码围栏语言，页面顶部生成「Parts · 分卷」导航。
- **幂等与增量**：同一路径按 SHA-256 去重；未变化文件跳过，变化文件就地生成新修订，重复导入不会产生重复页面。

## 三种导入方式

### 1. 浏览器导入中心 `/import`

页面由五部分组成：

- **KPI 统计条**：文档来源数、已入库页面、活跃任务、转换引擎、单文件大小上限、语法高亮覆盖与引擎版本。
- **扫描与转换**：本地目录 / 磁盘 / 网络共享路径，支持一次多行添加；`auto` 分类会把源代码归入「源代码」，其他归入「文档」；可选审核队列或直接发布。
- **网页镜像**：输入 URL 抓取整页并本地化图片/视频/样式资源（v0.8 起保留）。
- **上传 / 预览 / 能力（桌面三栏）**：「一键上传整个目录」（`webkitdirectory`）或选择多文件；格式转换与语法高亮预览；当前引擎、格式数量、语言矩阵、Markdown/Pygments 状态。
- **任务进度、来源记录与历史**：实时显示扫描/导入/更新/跳过/失败计数与当前文件；来源表显示分卷数量与可点击的 Wiki 页面。

手机端（≤940px）自动变为单栏布局，格式组、上传区、预览卡片与任务进度均可在 390px 宽度下操作，宽表格和代码块只在自身容器内横向滚动，不会把页面撑出横向溢出。

### 2. HTTP API

所有写接口在配置了 `admin_token` 时需要携带 `X-Admin-Token` 或 `Authorization: Bearer`。

```http
GET  /api/import/docs/capabilities
GET  /api/convert/status
POST /api/import/docs
     {"roots":["docs/手册","team-share/规范"],
      "mode":"publish", "category":"auto", "exts":["@office","@code"],
      "recursive":true, "max_files":2000, "max_file_mb":64}
POST /api/import/upload            multipart: files[]（相对路径保留目录层级）, mode, category, exts[]
POST /api/import/preview           multipart: file；或 JSON {"path":"..."}
GET  /api/import/docs/jobs
GET  /api/import/docs/jobs/<id>
POST /api/import/docs/jobs/<id>/cancel
GET  /api/import/docs/sources
```

`POST /api/import/docs` 返回任务对象后，可轮询 `GET /api/import/docs/jobs/<id>` 查看 `status`、`scanned`、`imported`、`updated`、`skipped`、`failed`、`current` 等字段。

### 3. CLI 与 MCP

```powershell
python wiki_cli.py import-docs --roots docs\手册 code\规范 --category auto --mode publish --exts .py,.md,@office,@code
python wiki_cli.py import-docs --root .\docs --max-files 2000 --max-file-mb 64
```

MCP 新增 3 个工具（MCP 工具总数 25，只读 15 个）：

- `wiki_import_capabilities`（只读）：返回 424 种格式目录、6 个分组、语言矩阵、高亮引擎与依赖状态。
- `wiki_import_docs`（写入）：提交目录 / 文件导入任务，支持 `roots`、`paths`、`root`、`groups`、`exts`、`category`、`wait_seconds`。
- `wiki_import_job`（只读）：按 `job_id` 查询导入任务进度与结果。

外部智能体（Z-AgentHub 聚合或直连 `POST /mcp`）可先用 `wiki_import_capabilities` 了解格式，再调用 `wiki_import_docs` 并轮询 `wiki_import_job`；整个流程与网页导入共用同一任务管理器和审核/发布管线。

## 格式目录

`src/zwikilf/formats.py` 是唯一事实来源，所有页面、预览、MCP 与 CLI 都从这里读取支持列表。六个分组如下：

- **`office` Office 与办公文档（41）**：DOC、DOCX、XLS、XLSX、XLSB、PPT、PPTX、PDF、RTF、ODT/ODS/ODP、OFD、VSDX、Pages/Numbers/Keynote、MSG 等。
- **`ebook` 电子书与邮件（6）**：EPUB、MOBI、AZW3、FB2、MHTML、EML。
- **`text` 文本与 Markdown（21）**：TXT、LOG、MD、MARKDOWN、RST、ADOC、ASCIIDOC、ORG、TEX、RTF、NFO 等。
- **`data` 数据、配置与标记（62）**：JSON、JSONL、JSON5、YAML、TOML、CSV、TSV、XML、HTML、H5、HTM、INI、CFG、ENV、PROPERTIES、PLIST、SQLite/DB 等。
- **`web` 网页（10）**：HTML、HTM、XHTML、MHTML、Vue、Svelte、Astro 等网页源码与归档。
- **`code` 源代码（284）**：见下方语言覆盖说明。

除扩展名外，还识别特殊文件名：`Makefile`、`GNUmakefile`、`Dockerfile`、`CMakeLists.txt`、`package.json`、`composer.json`、`pyproject.toml`、`Cargo.toml`、`go.mod`、`go.sum`、`requirements.txt`、`.env`、`.editorconfig`、`.gitignore`、`.dockerignore`、`Vagrantfile`、`Gemfile`、`Rakefile` 等。

`.v` 扩展名会先读取内容判断是 V 语言还是 Verilog；同时存在多义语言的扩展名由 `detect_source_language()` 统一裁决。

格式过滤值可用 `.py`、`py`、分组名或 `@office`、`@code`、`@text`、`@data`、`@web`、`@ebook` 形式，同时传入时取并集。

## LingoFuse 与 Notepad++ 源代码覆盖

- **LingoFuse**：按 LingoFuse 仓库的全部语言目录（Py、Rust、Pascal、C/C++、C#、Java、Kotlin、Go、Dart、JS/TS、PHP、Ruby、Lua、Zig、Nim、Odin、Crystal、Elixir、Erlang、Haskell、F#、OCaml、Scala、Swift、R、Julia、Fortran、D、V、Verilog、Tcl、Perl、Visual Basic、Beef、C3、Cangjie、MoonBit、Gleam、Koka、Lean4 等）逐一映射，覆盖 113 个相关扩展名。
- **Notepad++**：对照 Notepad++ 官方语言模型 `langs.model.xml` 的 95 种语言与 243 个后缀，校验缺 0。
- **高亮策略**：先按语言别名调用 Pygments；没有原生 lexer 的新语言映射到相近词法器（如 Beef/C3 → 类 C 词法器、Cangjie → 类 Swift/Java 词法器、MoonBit → 类 Rust 词法器、FreeBasic → 类 BASIC 词法器）；仍无法匹配时由内置 tokenizer 识别关键字、字符串、注释、数字、函数与类型，保证「入库必有高亮」。

`GET /api/import/docs/capabilities` 会返回 `highlight` 节点：`engine`（`pygments` 或 `tokenizer`）、`version`、`native_lexers`、`fallback_tokenizer`；`/api/import/docs/capabilities` 中的 `formats` 给出完整分组与清单。

## 转换管线

1. 根据文件名与扩展名解析 `format_key` 与源代码语言。
2. 路由转换器：PDF、DOCX、XLSX、PPTX、HTML、EPUB、MSG、IPYNB、RSS/Atom 等优先交给 Microsoft MarkItDown（安装包内置）；其余走确定性内置转换器，保留原文代码围栏与换行，避免把源代码当普通段落破坏缩进。
3. 源代码类文件包装为带语言标识的 fenced code block（例如 ```` ```rust ````、```` ```pascal ````），Markdown 渲染阶段交给 `highlight.highlight_code()` 输出统一代码块。
4. 超长文本按 ~480K 字符拆卷，续卷重新写出原始 opening fence，保证每一卷独立可渲染、可搜索。
5. 通过 `save_uploads()`（上传）或 `create_job()`（目录扫描）写入；自动分类 `auto` 时，`code` 分组进「源代码」分类，其余进「文档」分类；`mode=review` 时进入审核队列，`mode=publish` 直接发布。

当 MarkItDown 不可用（例如开发环境缺少其依赖）时页面会显示提示并回退内置解析器，此时 Office/PDF 的解析深度会降低，但格式清单、源代码导入、高亮与分卷不受影响。安装包内已包含 MarkItDown 与 Pygments，不依赖联网。

## 去重与更新语义

- 目录扫描和上传都按「相对路径 + 文件名」建立来源，目录层级保留在页面 slug 或来源元数据中。
- 每个来源保存 SHA-256：内容未变化且页面存在时记为 `skip`；内容变化则更新原页面并追加新修订；新文件创建页面。
- 同一目录再次导入可用于增量同步，不会重复堆叠页面。
- 来源表（Sources）显示文件名、分组、语言、分卷数和状态，可在任务历史和来源列表中回看。

## 排错

- **`.docx` / `.pdf` 转换太简单**：确认安装包完整解压，或设置 `ZWIKI_MARKITDOWN_PATH` 指向含 `markitdown` 的 Python 依赖目录；`capabilities.markitdown` 为 `true` 表示已加载。
- **源代码没有高亮**：检查页面是否经过 Markdown 渲染及 `web/static/wiki.css` 是否加载；`capabilities.highlight.engine` 应显示 `pygments` 或 `tokenizer`，二者都能出高亮。
- **文件夹上传没有保留目录层级**：浏览器需支持 `webkitdirectory`（Chrome / Edge / Safari 现代版本）；建议直接使用服务端目录扫描（`/import` 路径或 MCP）获得最完整的层级与去重。
- **超大文件没有全部导入**：单个文本/源代码最多读取 32M 字符（超出会截断并在任务 `warnings` 中提示），每来源最多拆为 80 卷；整文件大小上限由 `max_file_mb` 控制（默认 64 MB，可调大到 2048 MB）。