# zWiki-LF v0.5 验证记录

本文件记录 2026-12-26 在单台 Windows x64 机器（Python 3.14）上的真实运行结果与门禁结论。

## 1. 自动化测试

- **离线自测**：`python wiki_lf_service.py --selftest` → `SELFTEST OK passed=114/114`。
  - 覆盖 v0.2 演示数据、v0.3 RAG 协同、v0.4 MCP 与维护台原有 102 项；
  - 新增 v0.5 12 项：编辑工作台结构标记、手机端提示文案、编辑页 `base_rev`、匹配 `base_rev` 保存成功、保存成功页清除草稿提示、旧 `base_rev` 返回 409 且不落盘、`force_overwrite` 覆盖保存、新建页面、同名标题新建冲突、服务层 `save_page` 冲突、缺标题 400、预览表格渲染。
- **真实浏览器功能检查**：Edge CDP 驱动实录 → `EDITOR UI CHECKS passed=46/46`。
  - 桌面 1440×900：/edit 页面加载与右侧预览、工具栏选中文字加粗并刷新预览、草稿横幅出现与丢弃、深色主题。
  - 手机 390×844 @2x：默认编辑态、底部保存栏 fixed 贴底、编辑/预览标签切换单栏、工具与预览完整渲染、页面设置展开、文章页底部「编辑本页 / 历史」栏。
  - 草稿：输入 700ms 后 `localStorage` 出现 `zwiki-draft:<slug>`，重开显示横幅，恢复填回正文并标记未保存；手机保存后跳转 `?saved=1`、内容落盘、草稿清除。
  - 冲突：打开 r1 后服务端由另一入口保存 r2，浏览器提交旧 `base_rev` 进入 409 冲突页并展示双版本；选择覆盖保存生成 r3 且内容为我的版本。
  - 新建：手机视口 `/new` 填标题正文保存，跳转新页面并显示内容。
  - 9 张截图全部 `overflow=False`、`window.__errs` 为空。
- **LingoFuse 兼容冒烟**：`python tests/lf_client_smoke.py ipc:wiki` → `SMOKE PASS passed=21/21`（v0.5 未改变既有 24 个 LingoFuse API 的行为与返回结构）。
- **v0.4 保留记录**：`scripts/test_mcp_agenthub.py` 真实双服务 35/35 PASS；`--selftest` 102/102；v0.4 主要改动为 MCP 21 工具、`/console`、`/submit` 与 Hub 绑定，v0.5 未改动其语义。

## 2. 截图与视觉验收

- 采集方式：Edge CDP 真实浏览器；桌面 1440×900，手机 390×844 @2x；所有截图 `overflow=False`。
- 截图清单（`screenshots/web/`）：
  - `web_28_online_editor_desktop_light.png` — 桌面浅色在线编辑工作台：标题与页面设置、工具栏、左侧 Markdown、右侧实时预览。
  - `web_29_online_editor_dark.png` — 桌面深色在线编辑工作台。
  - `web_30_online_editor_conflict.png` — 桌面 409 版本冲突对比页（最新 r2 vs 我的版本 r1）。
  - `web_m12_online_editor_mobile_edit.png` — 手机编辑态：顶部编辑/预览标签、工具栏、正文编辑区、底部固定保存栏。
  - `web_m13_online_editor_mobile_preview.png` — 手机预览态：单栏渲染正文，底部按钮变为「继续编辑 / 保存修改」。
  - `web_m14_online_editor_mobile_settings.png` — 手机展开页面设置（分类、标签、作者、修改摘要）。
  - `web_m15_online_editor_mobile_draft.png` — 手机草稿恢复横幅（恢复草稿 / 丢弃草稿）。
  - `web_m16_online_editor_mobile_conflict.png` — 手机版本冲突对比页（双版本纵向堆叠，操作按钮全宽）。
  - `web_m17_online_editor_mobile_page_editbar.png` — 手机文章页底部固定「编辑本页 / 历史」栏。
- 视觉复核发现并已修复的问题：
  - 桌面编辑页底部保存栏 `sticky` 悬浮遮挡编辑/预览区 → 桌面改为文档流静态布局，仅手机固定底部；重拍浅/深色截图。
  - 手机头部导航多行换行 + 编辑页副标题占去近半屏 → 手机主导航改单行横向滚动、编辑页隐藏副标题并压缩返回/历史按钮；截图定位到编辑区。
  - 手机编辑页底部露出被固定保存栏截断的页脚文字 → 手机编辑页隐藏页脚并保留底部安全留白。
  - 工具栏测试产生的本机草稿残留到后续截图 → 增加草稿丢弃步骤并断言后再拍深色主题。
  - 原有基础表单样式类缺失导致编辑器结构异常 → 补回 `.field` / `.field-row` / `.form-error` / `.char-count` 并验证。

## 3. 代码与文档门禁

- `git diff --check`：通过（无空白错误）。
- `python -m py_compile`：全部 Python 源文件通过。
- `node --check web/static/wiki.js`：通过。
- `check-submit-privacy.ps1`：新增文件与改动不含机器名、盘符路径、UNC 路径或真实凭据。
- `check-md-layout.ps1`：文档表格列数、数据行数与单元格长度通过。
- Z-AgentHub 仓库仅作为只读联调对象，未做任何修改。

## 4. 真实运行环境说明

- zWiki-LF：`--web-only --demo-reset`，隔离运行配置位于本地 runtime 目录，监听 `127.0.0.1:8790`；演示数据含 13 页面 / 18 修订 / 2 待审核。
- 浏览器验证使用 Edge headless CDP，独立 profile，桌面与手机视口分别采集；测试后调用 `/demo` `reset` 恢复干净演示态。
- 已知边界：Web 表单无登录机制，仅建议在可信局域网使用；公网暴露前需配置令牌或反向代理鉴权。离线 U 盘仓库镜像保留在 `repos/zWiki-LF` 子目录；E 盘镜像本机未挂载。

## 5. 设计评审结论

| 维度 | 得分 | 说明 |
|---|---:|---|
| 产品定义清晰度 | 9 | 线上 Web 与线下 CLI/LingoFuse 双端定位明确 |
| 信息架构 | 9 | 阅读页编辑入口、编辑工作台、冲突页、历史/差异路径闭环 |
| 任务流与反馈 | 9 | 工具栏、实时预览、状态行、草稿与保存反馈完整 |
| 状态完整 | 9 | 未修改/未保存/草稿/预览中/冲突/错误/保存成功均覆盖 |
| 视觉与设计系统 | 9 | 浅深主题一致，桌面与手机 9 张截图无溢出 |
| 无障碍与键盘 | 9 | 快捷键、焦点环、触控目标、手机横向滚动工具栏 |
| 文案与可读性 | 9 | 按钮动作化，冲突说明与差异操作直接 |
| 产品化完成度 | 9 | 自测、浏览器实测、截图、文档与双平台发布齐全 |
| 合计 | 81 | PASS |

结论：**PASS** — 所有 P0/P1 问题已闭环；保留 2 个 P2 后续建议（冲突页行内差异高亮、离线草稿跨设备同步）。

---

## v0.6.0 — Windows 安装程序与便携包（2026-12-26）

### 1. 构建产物

- `zWiki-LF-Setup-0.6.0.exe`（49.6 MB）：7zS SFX + 纯 LZMA2 payload；中文确认框；安装到 `%LOCALAPPDATA%\Programs\zWiki-LF`。
- `zWiki-LF-Portable-0.6.0.zip`（67.6 MB）：解压即用，`portable.flag` 启用，配置/数据库/模型写入解压目录 `userdata\`。
- `install_manifest.json`：1850 个文件 / 147,451,979 字节，版本 `0.6.0`；含 Wiki 服务、3 个桌面工具、Z-AgentHub、嵌入 Python 3.12、llama.cpp、LingoFuse 与全套图标。

payload 内 5 个主要 EXE：`zWiki 控制中心.exe`（窗口子系统，无控制台弹窗）、`zWiki-ctl.exe`（控制台孪生，用于 `--headless` 自动化）、`zWiki Studio.exe`、`zWiki 提交台.exe`、`zWiki 审核台.exe`。

### 2. 真实安装、首次运行与覆盖升级

- 使用隔离 runtime 脚本 `launch_setup.py` 以 `DETACHED_PROCESS` 启动最终 Setup，弹出真实中文确认框（`screenshots\v06\installer_prompt.png`，477×201），自动化点击「是」后完成解压与安装；`%TEMP%\zWiki-LF-install.log` 记录复制、快捷方式、完成提示。
- 首次运行（空数据目录）：控制中心窗口启动且无任何控制台窗口；自动下载 `Qwen3-0.6B-Q8_0.gguf`，实测 639,446,688 字节（ModelScope 主源，约 35 秒），随后自动启动 Wiki / Z-AgentHub / llama.cpp / OpenAI 网关。
- 覆盖升级（旧控制中心与四个服务仍在运行时再次运行最终 Setup）：安装脚本先调用旧版 `--headless --stop`，再关闭安装目录内的旧控制中心窗口，替换全部 EXE，并自动拉起新版控制中心与四个服务。
- 卸载：`uninstall.ps1 -Silent -PurgeUserData` 实测删除安装目录、开始菜单目录、桌面快捷方式、卸载注册项与 `%LOCALAPPDATA%\zWiki-LF` 用户数据，并关闭该安装目录内运行中的控制中心。

### 3. 端到端验证（最终安装版）

- **四服务健康（PASS）**：8790 / 18081 / 19161 / 19261 全部监听，控制中心显示 4/4 服务运行中。
- **演示数据（PASS）**：页面 ≥13，待审核 ≥2（首页可一键重置）。
- **Web 五个页面（PASS）**：`/`、`/new`、`/console`、`/submit`、`/review` 均 200 且含预期中文。
- **Wiki MCP（PASS）**：`initialize` 成功，`tools/list` = 21，`wiki_search`（参数 `q`）返回结果。
- **Z-AgentHub MCP（PASS）**：`/healthz` OK，`/mcp` initialize，注册 21 个 `mcp__zwiki__*`，经 Hub 调 `mcp__zwiki__wiki_search` 成功。
- **本地模型与 OpenAI 网关（PASS）**：relay `/v1/models` 列出 `qwen3-0.6b`，chat completion 返回文本。
- **三条使用路径（PASS）**：`--open-tool studio|submitter|review` 分别打开 Studio / 提交台 / 审核台窗口；Web 首页与手机版可访问；外部智能体走 Hub MCP 与网关。
- **命令行双入口（PASS）**：`zWiki 控制中心.exe --headless --status --json` 自动委托给 `zWiki-ctl.exe` 并转发 stdout，与直接调用 `zWiki-ctl.exe` 返回同一 JSON（4/4 服务、模型就绪）。

完整套件结果：`VERIFY OK passed=16/16`（隔离 runtime 中的 `verify_v060_install.py`）。

### 4. 截图与视觉验收

- `screenshots\v06\control_center.png` — 最终安装版控制中心（1236×939 PrintWindow 单窗口抓取）：4/4 服务运行中、模型已就绪（609.8 MB）、三种使用方式卡片、日志面板与底部按钮全部可见。
- `screenshots\v06\installer_prompt.png` — SFX 真实中文安装确认框。
- `screenshots\v06\icons_sheet.png` — 12 套程序图标总览（940×726）。
- `screenshots\v06\web_home_installed.png` — 最终安装版 Wiki 首页（Edge 无头截图，1440×1050）：演示数据卡片、MCP 与 Hub 已配置、Z-AgentHub RAG 协同、待审核队列。

### 5. 本轮发现并修复的问题

- 控制中心 GUI 回调调用了未赋值的 `ui.start_all_bg` / `ui.open_path`，导致下载完成后不自动启动、目录按钮报错 → 改为直接调用本地函数。
- 图标 ICO 含 256px PNG 压缩帧，LCL 的 FPImage 读取报 `Bitmap with unknown compression (268435456)`，三个桌面工具启动即退 → 改为 16–128px 标准 DIB 帧，重新编译 Pascal 工具后三者均正常打开窗口。
- 覆盖升级时旧控制中心窗口占用 EXE 导致 `Copy-Item` 失败并卡在 `install.cmd` 的 `pause` → 安装/卸载脚本增加按安装目录关闭旧窗口；`install.cmd` 改为写 `%TEMP%\zWiki-LF-install.log`，失败时弹消息框并返回原错误码。
- 窗口版控制中心委托 `zWiki-ctl.exe` 时未转发 stdout，管道捕获为空 → 显式把当前 stdout/stderr fd 传给子进程，实测两种调用返回相同 JSON。
- 默认 pip 源超时导致构建失败 → 构建脚本优先使用清华镜像并保留默认源回退。

### 6. 其它门禁

- `python -m py_compile` 通过（控制中心、模型下载器、Wiki 源码）。
- `git diff --check` 通过；`THIRD_PARTY_NOTICES.md` 更新 Windows 安装包/便携包组件清单（含 llama.cpp、Z-AgentHub、嵌入 Python 3.12）。
- Z-AgentHub 仓库仅作为只读源码快照打包，未做任何修改。
## v0.7.0 — English + 中文全链路双语、现代化 UI 与 MCP 全景整备（2026-12-27）

### 1. 构建与产物

- `dist\zWiki-LF-Setup-0.7.0.exe`：7zS SFX + 纯 LZMA2 payload，约 49.8 MB；SFX 标题/确认框/解压提示/取消提示为中英双语；安装到 `%LOCALAPPDATA%\Programs\zWiki-LF`，免管理员。
- `dist\zWiki-LF-Portable-0.7.0.zip`：约 67.7 MB，解压即用（`portable.flag`）。
- `install_manifest.json`：版本 `0.7.0`，约 1852 个文件 / 147.8 MB；含 Wiki 服务（中英双语模板/CSS/JS、中英文 demo 数据、双语 MCP）、三款已重构的 LCL 桌面工具、Z-AgentHub 只读源码快照、嵌入 Python 3.12 + LingoFuse、llama.cpp 运行时、PyInstaller 6.22（Python 3.14）构建的双语控制中心 GUI/CLI 与全套图标。
- 安装/卸载/构建脚本统一 UTF-8 BOM（`install.ps1`、`uninstall.ps1`、`build_installer.ps1`），Windows PowerShell 5.1 可直接解析中文提示；`build_installer.ps1` 的 LingoFuse 探测已忽略 import 期间的非路径日志行。

### 2. 代码级验证

- `wiki_lf_service.py --selftest` → `SELFTEST OK passed=114/114`。
- `check_web_v07.py`（双语 Web/MCP 检查）→ `SUMMARY fails=0`：覆盖 zh/en 首页、编辑页、维护台、提交页、审核台、`/api/demo`、`/llms.txt`、21 个 MCP 工具描述与中英文搜索。
- 服务启动双语 demo：未指定 `--demo-lang` 时依次 `load_demo(zh-CN)` + `load_demo(en)`，两者幂等；显式 `--demo-lang en|zh-CN` 仅加载指定语言；升级安装由 `install.json` 的 `demo_bilingual_loaded` 标志补触发一次。
- 真实 Edge CDP 手机视口（390×844，DPR=2）检查：`/`（zh）、`/?lang=en`、`/new?lang=en` 均 `innerWidth=390 scrollWidth=390 overflow=False`。

### 3. 真实安装 / 升级与端到端验证（安装版）

- **真实 SFX 首次安装**：从 `zWiki-LF-Setup-0.7.0.exe` 静默安装到 `%LOCALAPPDATA%\Programs\zWiki-LF`；首次运行控制中心自动下载 `Qwen3-0.6B-Q8_0.gguf`（639,446,688 字节）并启动 Wiki(8790) / Z-AgentHub(19261) / llama.cpp(18081) / OpenAI 网关(19161)。
- **真实就地升级**：在 4/4 服务运行中的旧安装上再次运行 SFX `-y -gm2`；安装器自动停止旧服务、替换文件、重启控制中心；升级后自动补齐英文 demo 数据（`/api/demo?lang=en`: `loaded=true`, `pages_present=10/10`, `submissions_present=6/6`）。
- **`verify_v070_install.py` → `VERIFY OK passed=28/28`**：
  - Wiki `/api/health` 返回 `version=0.7.0`，演示数据已载入；
  - Web：`/`、`/?lang=en`、`/new`、`/new?lang=en`、`/console`、`/console?lang=en`、`/submit?lang=en`、`/review?lang=en` 全部 200 且含对应语言内容；`/api/demo?lang=en` 返回英文演示状态；
  - `/llms.txt`：`Accept-Language: en` 返回英文（`Chinese demo dataset`），`zh-CN` 返回中文默认；
  - Wiki MCP：initialize 成功；`tools/list` 返回 21 个工具；英文 `wiki_search` 描述不含中文；`wiki_search` 英文查询 `onboarding` 命中，中文查询 `部署` 命中；
  - Z-AgentHub MCP：`/healthz` ok；initialize 成功；注册 21 个 `mcp__zwiki__*` 工具；经 Hub 调用 `mcp__zwiki__wiki_search` 成功；
  - 本地模型：relay `/v1/models` 列出 `qwen3-0.6b`；`/v1/chat/completions` 返回非空文本；
  - 安装版桌面工具：`zWiki Studio.exe` / `zWiki 提交台.exe` / `zWiki 审核台.exe` 以 `--auto --lang=en` 全部成功（Studio 打开并保存 Home；提交台创建 pending #7；审核台加载 #7）；
  - `zWiki-ctl.exe --headless --status --json` 报告 4/4 服务 `ok=true`，模型 `ok=true`。

### 4. 真实截图（18 张，`docs\screenshots\v07\`）

- 安装：`installer_prompt.png`（真实 SFX 中英双语确认框，487×265）；`icons_sheet.png`（12 套品牌图标总览）。
- Web（真实 Edge，1440×1050）：`web_home_zh.png`、`web_home_en.png`、`web_page_en.png`、`web_console_en.png`、`web_editor_en.png`。首页手机访问地址中的内网 IP 已替换为 `<LAN-IP>`。
- 手机（真实 Edge CDP 390×844 DPR2 输出 780×1688）：`web_mobile_zh.png`、`web_mobile_en.png`、`web_mobile_editor_en.png`；均零横向溢出。
- 控制中心（真实安装版 PrintWindow，1256×959）：`control_center_zh.png`、`control_center_en.png`，4/4 服务运行、模型就绪、三种使用方式与中英切换可见；手机地址 IP 已脱敏为 `<LAN-IP>`。
- 桌面工具（真实安装版 `--auto` 自抓窗口）：`studio_zh.png`、`studio_en.png`、`submitter_zh.png`、`submitter_en.png`、`review_zh.png`、`review_en.png`。
- 原始未脱敏截图仅保存在测试机本地临时目录，不在仓库内。

### 5. 本轮发现并修复的问题

- `build_installer.ps1` / `install.ps1` 被编辑器保存为无 BOM UTF-8，Windows PowerShell 5.1 按系统 ANSI 解析中文导致语法错误、安装失败 → 三个 PS1 统一保存 UTF-8 BOM，并在 rebuild 后重新实测 SFX 安装。
- 首次安装 `install.ps1` 因 BOM 缺失弹出 `zWiki-LF Setup` 错误框 → 修复 BOM 后真实安装通过；升级脚本会先关闭占用旧 EXE 的控制中心窗口。
- 控制中心升级后仅在 `demo_bilingual_loaded` 缺失时才带 `--demo` 启动服务，导致旧版升级用户拿不到英文 demo → 新增 `demo_bilingual_loaded` 迁移标记，升级实测自动补齐英文 demo。
- `build_installer.ps1` 自动探测 LingoFuse 包时把 import 日志行当作路径 → 改为从 stdout 中挑选存在的目录，并支持 `-LingoFusePython` 显式传参。
- Web 顶栏 1440 宽度下 `New page` 被裁切 → 缩小搜索框、导航与间距；搜索框 `padding` 被后置通用 `input[type=search]` 规则覆盖导致放大镜图标压住占位文字 → 提高 `.topsearch input[type="search"]` 选择器优先级；英文占位符缩短为 `Search wiki…`。
- Pascal 三工具在 TSpeedButton 方案下 `TabOrder` 报错且按钮背景不可见 → 回到原生 TButton + 共享 `Wiki.UiKit.pas` 样式；修改 LFM 后清空 `demos\pascal\Temp\dcu` 再全量重建通过。

### 6. 其它门禁

- 三款桌面工具由 `build_demo.ps1 -ZCoreDir <zCore>\src -LazBuild <Lazarus>\lazbuild.exe` 编译通过（`BUILD_OK`），图标资源已嵌入。
- 安装器构建使用完整 Python 3.14 + PyInstaller 6.22.3 + Pillow 13.0.0；`zWiki 控制中心.exe`（windowed）与 `zWiki-ctl.exe`（console）均构建完成。
- Z-AgentHub 仓库仅只读快照打包，未修改；本机 `%LOCALAPPDATA%\zWiki-LF` 测试数据与原始截图临时目录不进入仓库。

## v0.9.0 验证记录（2026-12-27）

- **环境**：Windows x64（CPU）；最终安装包与便携包内置运行时 Python 3.12.7；未修改第三方引擎源码。
- **能力实测（最终打包运行时）**：`DocConverter().capabilities()` 返回 `engine=markitdown`、`markitdown=true`；`highlight_capabilities()` 返回 `engine=pygments`、`version=2.21.1`、`native_lexers=98`、`fallback_tokenizer=true`；`all_format_summary()` 返回 `total=424`、`code_extensions=284`、`lingofuse_extensions=113`、`languages=110`，分组 `office=41`、`ebook=6`、`text=21`、`data=62`、`web=10`、`code=284`。
- **自动化测试**：最终打包运行时执行 `tests/test_formats_highlight_import.py` → 7/7 OK（25.9 s）；执行 `tests/test_webimport.py` → 5/5 OK（27.4 s，含 ResourceWarning 但无失败）；带真实 Notepad++ 语言模型与 LingoFuse 语言目录执行覆盖校验通过（Notepad++ 95 语言/243 后缀、LingoFuse 113 扩展名缺 0）。说明：本轮未以 `--selftest` 作为通过证据（该自测在本地 mock HTTP 环节长时间阻塞，已停止进程），改用专项测试与打包运行时实测。
- **服务实测**：用最终打包运行时启动 8790 服务，`GET /api/health` 返回 `version=0.9.0`、`status=ok`、`documents=9`、`pages=25`、`mcp_http=true`、`search_engine=fts5-trigram`；LingoFuse 日志出现 `Server 'Wiki' started on ipc:wiki`。
- **最终截图（17 张，`docs/screenshots/v09/`）**：`import_zh.png`、`import_formats_zh.png`、`import_catalog_zh.png`、`import_upload_zh.png`、`import_preview_zh.png`、`wiki_code_highlight_zh.png`、`wiki_parts_zh.png`、`import_en.png`、`import_upload_en.png`、`import_preview_en.png`、`import_zh_dark.png`、`import_mobile_zh.png`、`import_mobile_formats_zh.png`、`import_mobile_preview_zh.png`、`import_mobile_upload_zh.png`、`import_mobile_en.png`、`wiki_code_highlight_mobile_zh.png`。全部由真实 Edge CDP 在最终打包运行时拍摄：桌面 1440×1050、手机 390×844（`innerWidth=scrollWidth` 零横向溢出）；中英文静态文案与动态任务进度完整本地化，顶栏搜索提示 `ZSearch` / `可被 ZSearch 检索` 在修复旧绝对定位覆盖后完整显示，预览区示例路径已改为相对占位 `docs/handbook`。
- **门禁**：`check_submit_privacy.ps1` 扫描 115 个文本文件 → 0 违规；`check_md_layout.ps1` 检查 8 个 Markdown 文档 → 0 违规；`git diff --check` 通过（关键文件统一 LF；PowerShell 脚本保留 UTF-8 BOM）。
- **最终安装包（2026-12-27）**：`zWiki-LF-Setup-0.9.0.exe` 105,903,187 B，SHA-256 `E8005638A198F16E5A1F575F7E26234DBAFD9AE081A3BAD7C7F7F5126726EE7E`；`zWiki-LF-Portable-0.9.0.zip` 163,278,873 B，SHA-256 `6881435635F8636C50301B48509C6A8B9C96C91BDC1BAC14D8629C5B505CEE92`。安装包内嵌入运行时的 `Lib/site-packages/lingofuse` 为正确的包目录（12 文件 / 254,567 B），`Pygments 2.21.1` 已随包安装。

## v0.10.0 验证记录（2026-12-27）

- **环境**：Windows x64（CPU），Python 3.14、Node v22.23.2、真实 Microsoft Edge（无头 CDP 端口 9333），演示服务运行在 `127.0.0.1:8790`（独立临时数据目录，不污染仓库 `data/`）。
- **功能范围**：图片/视频/音频/整文件上传；上传模式 `archive`（整文件原样存档）与 `split`（媒体生成可播放 Wiki 页面；文档/文本/配置/源码走现有转换、分卷与高亮）；已存档条目再拆分；SHA-256 去重；SQLite `library_items` + FTS5 trigram `library_fts` + 内容寻址 blob；`/media/library/<sha>` 支持 `Range`（206/416）、`HEAD`、`?download=1`；SVG 沙箱 CSP；全站搜索混排；编辑器媒体选择器插入 `!image/!video/!audio`；中英双语；桌面/手机响应式。
- **自动化测试**：`python -m unittest discover -s tests -p 'test_*.py'` → `Ran 24 tests ... OK`（约 62 s，含 `tests/test_library.py` 12 项）；`python wiki_lf_service.py --selftest` → `SELFTEST OK passed=120/120`（新增 6 项媒体库检查；selftest 清空本机 `rag`/`agenthub` 配置实现隔离）；改动 Python 文件 `py_compile` 全部通过。
- **真实浏览器验收**：无头 Edge 执行 `cdp_shot_v10.mjs`，桌面 1440px 与手机 390×844@2x 共 23 个检查点全部 `overflow:false`；视频元素 `readyState=4, duration=10.026667, controls=true`；编辑器媒体选择器加载 6 个演示条目，点击「产品演示视频」后插入 `!video[产品演示视频](/media/library/<sha>)` 并关闭弹窗；无 JS 异常。
- **演示数据与截图**：上传 6 个演示条目（2 张图片、1 张架构图、1 个 MP4 视频拆分生成 `/wiki/产品演示视频`、1 个 TXT 操作指南拆分生成 `/wiki/操作指南`、1 个 ZIP 整文件归档）后拍摄 25 张真实截图保存于 `docs/screenshots/v10/`，附 `browser_report.json`。样例图片由 PowerShell `System.Drawing` 生成渐变图（非 AI 生成），示例视频来自公开测试素材 `w3schools.com/html/mov_bbb.mp4`。
- **本轮修复的真实缺陷**：① `library.html` 使用 `libstats.items` 与字典 `.items()` 方法冲突导致统计条显示内置方法，改为下标访问；② v0.10 英文翻译误写入 `JS_MESSAGES` 导致 `/library?lang=en` 仍为中文，改为服务端 `MESSAGES["en"].update(...)` 并验证 `translate('en','媒体与文件库') == 'Media & File Library'`；③ 视频重复拆分导致修订号递增，增加幂等判断保持 revision 不变；④ 文档拆分后 `library_items.page_slug` 为空，新增 `sync_document_links()` 按 `doc_sources` 的 filename/SHA-256 回填页面链接；⑤ 手机端 6 格统计条第 5 格右侧留空，已在 560px 以下让第 5 格跨两列。
- **打包运行时复核**：最终安装包构建后，用 `installer\stage\payload\runtime\python\python.exe wiki_lf_service.py --selftest` 运行 → `SELFTEST OK passed=120/120`；包内 `VERSION=0.10.0`、`src/zwikilf/__init__.py` 与 `config/service.json` 均为 0.10.0，包含 `library.py`、`library.html` 与 `docs/screenshots/v10/`。
- **门禁**：隐私门禁 116 个文本文件 → 0 违规；Markdown 版式门禁 20 个文档 → 0 违规；`git diff --check` 通过；工作区干净。
- **最终安装包（2026-12-27）**：`zWiki-LF-Setup-0.10.0.exe` 120,062,113 B，SHA-256 `3357358F43440302E71CAB11E430006F32E18C4E81DF97C03554FF511D51F13F`；`zWiki-LF-Portable-0.10.0.zip` 176,786,672 B，SHA-256 `E7564B99C49E6362DCA76E6ADC98FE6F8671F9EECE98E30540869ED03903B582`。
