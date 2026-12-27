# zWiki-LF Windows 安装程序与三种使用方式（v0.10.0）

zWiki-LF 安装程序把「Wiki 服务器 + 桌面编辑/提交/审核工具 + Z-AgentHub MCP 中枢 + 本地大模型运行时」打成一个包：安装后点一下「下载模型」，就可以在**不联网、不配置 API Key** 的情况下使用本地 Qwen3-0.6B 模型，并通过 MCP 让外部 AI 智能体读写 Wiki。

## 1. 安装包里有什么

- **zWiki 控制中心**（`zWiki 控制中心.exe`）：图形界面总控，一键启动/停止、下载模型、复制 MCP 配置、打开三种使用入口（窗口程序，无控制台弹窗）。
- **zWiki 命令行工具**（`zWiki-ctl.exe`）：控制中心的命令行孪生，`--headless --status/--setup/--start-all/--stop --json`，供脚本、CI 与排错同步调用；窗口版带无界面参数时自动委托给它。
- **zWiki-LF 服务器**（`app\` + `runtime\python\`）：Flask Web UI、SQLite 存储、LingoFuse `ipc:wiki` 服务、原生 MCP（HTTP `POST /mcp` 与 stdio，30 个工具）。内置文档导入中心（424 种格式、LingoFuse 与 Notepad++ 全部源代码后缀、超大文本分卷）、媒体与文件库（任意图片/视频/整文件上传，整文件存档或拆分为知识库，手机/电脑搜索播放下载）与 Pygments 高亮运行时，安装后离线即可导入与高亮。
- **zWiki Studio 编辑器**（`zWiki Studio.exe`）：Lazarus/LCL 桌面编辑器，通过 LingoFuse 读写页面。
- **zWiki 提交台 / 审核台**（`zWiki 提交台.exe` / `zWiki 审核台.exe`）：外部工具流提交与人工审核工作台。
- **Z-AgentHub**（`runtime\Z-AgentHub\src\`）：MCP 中枢（聚合 Wiki 工具）与 OpenAI 兼容网关，随控制中心一键启动。
- **llama.cpp + 本地模型运行时**（`runtime\llama\`、用户目录 `models\`）：推理引擎随包；`Qwen3-0.6B-Q8_0.gguf`（约 610 MB）首次运行按需下载。
- **LingoFuse 运行时与 Python 包**（`LingoFuse64.dll` 等 4 个 DLL、`runtime\python\Lib\site-packages\lingofuse\`）：服务与桌面工具的跨语言通信层。

所有程序（控制中心、Studio、提交台、审核台、安装程序、服务器/Web/MCP 图标）都带统一品牌图标；Web 端带 PNG/ICO favicon、`manifest.webmanifest` 与 `apple-touch-icon`，可「添加到主屏幕」。

## 2. 系统要求与默认端口

- Windows 10/11 x64，建议 4 GB 以上内存、1 GB 以上空闲磁盘（含模型约 700 MB）。
- **无需管理员权限**：默认安装到当前用户目录 `%LOCALAPPDATA%\Programs\zWiki-LF`，用户数据在 `%LOCALAPPDATA%\zWiki-LF`。
- 默认端口（全部只监听本机，除 Wiki Web 按需监听局域网）：

- **zWiki-LF**：`http://127.0.0.1:8790/`（默认监听 `0.0.0.0`，手机可访问）— Web UI、在线编辑、`/mcp`、`/console`、`/submit`、`/api/health`。
- **Z-AgentHub**：`http://127.0.0.1:19261/` — MCP 中枢、`/healthz`、聚合 `mcp__zwiki__*` 工具。
- **llama.cpp**：`http://127.0.0.1:18081/` — 本地大模型推理（`/health`、`/v1`）。
- **OpenAI 兼容网关（relay）**：`http://127.0.0.1:19161/` — `/health`、`/v1/models`、`/v1/chat/completions`。

首次启动会在用户数据目录的 `config\install.json` 随机生成 Wiki MCP 与 Hub 令牌，并写入 `config\service.json`、`config\z_agenthub.json`；令牌只保存在本机，不在界面之外打印。

## 3. 安装与首次运行

1. 双击 `zWiki-LF-Setup-0.10.0.exe`（便携版解压 `zWiki-LF-Portable-0.10.0.zip` 即用）。7-Zip 自解压窗口显示中英双语提示；安装脚本会把程序复制到 `%LOCALAPPDATA%\Programs\zWiki-LF`，创建开始菜单 `zWiki-LF` 文件夹、桌面快捷方式与卸载项（HKCU，无需管理员）。
2. 安装完成后自动打开 **zWiki 控制中心** 并进入首次运行流程：自动下载模型 → 启动 Wiki / Z-AgentHub / 本地模型 / 网关 → 打开 Wiki 首页。
3. **下载模型**：控制中心左侧显示 `Qwen3-0.6B-Q8_0.gguf` 的下载进度、已下载字节和校验状态；主源为 ModelScope，失败自动回退 hf-mirror；支持 `.part` 断点续传与文件大小校验（639,446,688 字节）。模型未下载完成时，控制中心仍会启动 Wiki 与 Z-AgentHub（本地模型与网关延后启动），网页浏览、编辑、审核与部分 MCP 功能照常可用。
4. 下载完成后，控制中心顶部四张状态卡（Wiki、本地模型、Z-AgentHub、OpenAI 网关）应全部为运行中。

卸载：在开始菜单打开「卸载 zWiki-LF」，或运行安装目录的 `uninstall.ps1`；默认保留用户数据，只有勾选/参数 `-PurgeUserData` 才会删除 `%LOCALAPPDATA%\zWiki-LF`。

## 4. 三种使用方式

### 方式一：图形界面 + Wiki 内置编辑器

- 控制中心右侧「三种使用方式」→「zWiki Studio 编辑器」打开 `zWiki Studio.exe`；在桌面程序里编辑页面、查看修订。
- 也可以直接在浏览器打开 Wiki 首页（控制中心按钮「打开 Wiki 首页」/ 桌面快捷方式「打开 zWiki 网页版」），点「编辑」或「新建页面」使用**内置在线编辑器**：Markdown 工具栏、实时预览、草稿自动保存与恢复、版本冲突保护；手机浏览器同样可以编辑（顶部「编辑 / 预览」切换、底部固定保存栏）。
- 入口：开始菜单 `zWiki Studio 编辑器`；或控制中心「打开 Wiki 首页」→ 任意页面「编辑本页」。

### 方式二：Web UI 编辑工具（桌面 / 手机）

- 维护台：`http://127.0.0.1:8790/console` —— 选择「Z-AgentHub 工具 / 本机 Wiki MCP」，查看工具 schema、填 JSON 参数调用、查看结果与耗时；桌面和手机浏览器均可用。
- 外部提交页：`http://127.0.0.1:8790/submit` —— 填表单（来源工具、标题、分类、标签、去重键、入库方式、Markdown 正文）并实时预览，提交后进入审核队列。
- 审核台：网页 `/review` 或桌面 `zWiki 审核台.exe`；批准后建页或合并，驳回只改状态。
- 手机访问：手机与电脑连同一 Wi-Fi，控制中心点「复制手机地址」（形如 `http://<局域网 IP>:8790/`）在手机浏览器打开；如打不开，在 Windows 防火墙放行 TCP 8790。**注意**：Web 表单默认没有账号登录，只建议在可信局域网使用；公网暴露前请配置 `admin_token` / `submit_token` 或前置反向代理鉴权。

### 方式三：外部 AI 智能体（MCP）

- 控制中心点「复制 MCP 配置 JSON」，得到可直接粘贴到支持 MCP 的客户端/智能体的配置：
  - `zWiki-LF-Hub`：经 Z-AgentHub 聚合调用（`http://127.0.0.1:19261/mcp`，Bearer Hub 管理令牌，自动包含 `mcp__zwiki__*`）。
  - `zWiki-LF-Direct`：直连 Wiki 原生 MCP（`http://127.0.0.1:8790/mcp`，Bearer Wiki MCP 令牌，30 个工具，含 `wiki_import_capabilities` / `wiki_import_docs` / `wiki_import_job` 导入工具与 `wiki_library_capabilities` / `wiki_library_list` / `wiki_library_get` / `wiki_library_submit` / `wiki_library_split` 媒体库工具）。
- 本地 OpenAI 兼容调用：网关地址 `http://127.0.0.1:19161/v1`，模型别名 `qwen3-0.6b`；控制中心「复制模型调用示例」给出 `curl` 示例。
- 打开 Z-AgentHub 控制台可查看已发现的工具与调用记录。
- 也可以让外部爬虫/远程脚本通过 LingoFuse、HTTP `/api/submit` 或 MCP `wiki_submit_item` 提交到审核队列，批审后入库。

## 5. 控制中心命令行（自动化 / 排错）

`zWiki 控制中心.exe` 是纯窗口程序（不弹出黑色控制台窗口）。安装目录同时提供命令行孪生程序 `zWiki-ctl.exe`，参数与行为完全一致，带控制台子系统、可直接同步捕获 stdout/JSON：

- 直接调用 `zWiki-ctl.exe`：推荐用于脚本、CI、排错。
- 调用 `zWiki 控制中心.exe --headless ...`：窗口程序会自动把无界面参数委托给同目录的 `zWiki-ctl.exe` 并等待其退出，返回值与输出保持一致。

```powershell
# 查看状态（JSON）
"$env:LOCALAPPDATA\Programs\zWiki-LF\zWiki-ctl.exe" --headless --status --json
# 初始化配置并确保模型已下载、启动全部服务
"...\zWiki-ctl.exe" --headless --setup --download-model --json
# 停止全部后台服务
"...\zWiki-ctl.exe" --headless --stop --json
# 只下载模型 / 只启动服务
"...\zWiki-ctl.exe" --download-model
"...\zWiki-ctl.exe" --start-all
# 快捷入口（开始菜单快捷方式内部使用；GUI 程序直接处理）
"...\zWiki 控制中心.exe" --open-web
"...\zWiki 控制中心.exe" --open-tool studio|submitter|review
# 自定义安装根与用户数据目录（便携 / 隔离测试）
"...\zWiki-ctl.exe" --install-root "$env:LOCALAPPDATA\Programs\zWiki-LF" --user-dir "$env:LOCALAPPDATA\zWiki-LF-data" --headless --status
```

`zWiki 控制中心.exe --headless --status` 等写法同样有效（自动委托）。`--headless --setup --download-model` 在模型未下载时同步下载，完成后启动服务并输出 JSON（包含各服务状态与地址）。关闭控制中心窗口不会停止后台服务；要全部退出请点「停止全部并退出」或执行 `--headless --stop`。

## 6. 便携包（ZIP）

`zWiki-LF-Portable-0.7.0.zip` 解压即用：根目录带 `portable.flag`，控制中心自动把配置、数据库、日志与模型放在解压目录的 `userdata\` 下，不写 `%LOCALAPPDATA%`，也不创建快捷方式/注册表项。直接运行 `zWiki 控制中心.exe --first-run` 即可。

## 7. 文件布局

```
安装目录\
  zWiki 控制中心.exe          # 图形总控（窗口子系统，无控制台弹窗）
  zWiki-ctl.exe               # 命令行孪生（控制台子系统，--headless 自动化）
  zWiki Studio.exe / zWiki 提交台.exe / zWiki 审核台.exe
  install.ps1 / install.cmd   # 安装脚本（SFX 解压后调用）
  uninstall.ps1               # 卸载脚本
  assets\icons\               # 全套 ICO/PNG 图标
  app\                        # Wiki 服务源码、Web 模板、配置模板、文档
  runtime\python\             # 嵌入 Python 3.12 + Flask / markdown-it-py / lingofuse
  runtime\llama\              # llama-server.exe 与 DLL
  runtime\Z-AgentHub\src\     # Z-AgentHub 源码快照
  docs\                       # 本说明与其它文档
  VERSION / install_manifest.json / LICENSES\

%LOCALAPPDATA%\zWiki-LF\
  config\install.json         # 自动生成的令牌与端口
  config\service.json         # Wiki 服务配置（已写入 MCP/Hub 令牌与端口）
  config\z_agenthub.json      # Z-AgentHub 配置（登记 zWiki MCP、本地模型）
  data\                       # SQLite 数据库
  logs\                       # wiki_service / agenthub / llama_server / relay 日志
  models\Qwen3-0.6B-Q8_0.gguf # 本地模型
  run\                        # PID 与运行状态
  hub_workspace\              # Z-AgentHub 工作目录
```

## 8. 常见问题

- **状态卡显示「未运行」**：点「刷新」；或先看 `logs\wiki_service.log` / `agenthub.log` / `llama_server.log`，再执行 `--headless --status --json` 查看端口与进程。端口被占用时用 `--user-dir` 隔离测试，或修改用户目录 `config\install.json` 里的端口后重启。
- **模型下载失败**：控制中心会自动重试并回退备源；网络受限时可手动把 `Qwen3-0.6B-Q8_0.gguf`（639,446,688 字节）放到 `%LOCALAPPDATA%\zWiki-LF\models\`，再点「校验 / 下载」。下载脚本支持 `--url` 自定义镜像与 `--ca-file` 指定 CA。
- **手机打不开**：确认与电脑同一 Wi-Fi，地址用控制中心「复制手机地址」里的局域网 IP，检查 Windows 防火墙放行 8790 端口。
- **MCP 客户端连不上**：确认 Wiki 与 Z-AgentHub 状态卡均为绿色；先试直连 `http://127.0.0.1:8790/mcp`（令牌见控制中心「复制 MCP 配置 JSON」），再试 Hub 地址 `http://127.0.0.1:19261/mcp`。
- **桌面工具提示缺少 DLL**：确认安装目录根下存在 `LingoFuse64.dll`、`z_ipc_64.dll`、`mimalloc64.dll`、`mimalloc-redirect.dll`（安装包已自带）。

## 9. 从源码重新构建安装包

构建机需要：Python 3.14（含 PyInstaller 6.x、Pillow、pefile）、Lazarus/FPC + `windres`、7-Zip，以及本机的 LingoFuse DLL、Z-AgentChat 运行时（嵌入 Python 3.12 + llama.cpp）与 Z-AgentHub 源码目录。构建脚本不把 stage、构建缓存与 7z extra 提交进 Git：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File installer\build_installer.ps1
```

脚本会依次：生成图标（如缺失）→ 为 3 个 Pascal 工具生成 `appicon.res` 并编译、补图标 → 复制 Wiki 应用与嵌入 Python 依赖 → 复制 llama.cpp 与 Z-AgentHub 源码 → 用 PyInstaller 构建 `zWiki 控制中心.exe`（`--windowed`，无控制台）与命令行孪生 `zWiki-ctl.exe`（`--console`，无界面自动化）→ 取 `7zS.sfx` 安装器模块（`installer\tools\7zS.sfx`，缺失时用 `-SfxStubSource` 指定的现有 7zS 自解压 EXE 截取 stub；`7z.sfx` 仅解压、不执行安装脚本）、写入图标并拼接 `dist\zWiki-LF-Setup-0.7.0.exe` 与 `dist\zWiki-LF-Portable-0.7.0.zip`。可用参数：`-SkipPascal`（仅测试打包）、`-SkipPip`、`-OutputDir`、`-PythonRuntime`、`-LlamaRuntime`、`-ZAgentHubDir`、`-SfxStubSource`、`-SystemPython`、`-LingoFusePython` 等。v0.7.0 用完整 Python 3.14 + PyInstaller 6.22 构建 Tkinter 控制中心（例如 `-SystemPython <Python314>\python.exe`，并设置 `PYTHONPATH` 指向装有 PyInstaller/Pillow 的目录）；`install.ps1` / `uninstall.ps1` / `build_installer.ps1` 必须保留 UTF-8 BOM（Windows PowerShell 5.1 读取中文脚本所需）。未传参数时脚本会尝试从 PATH、`ZWIKI_*` 环境变量和同级仓库自动解析依赖；无法解析时用上述参数或 `ZWIKI_SYSTEM_PYTHON` / `ZWIKI_LAZBUILD` / `ZWIKI_WINRES` / `ZWIKI_SEVENZIP` 等环境变量显式指定。

v0.7.0 在 Windows x64 上实测（最终产物 `dist\zWiki-LF-Setup-0.7.0.exe` 约 49.8 MB、`dist\zWiki-LF-Portable-0.7.0.zip` 约 67.7 MB；完整数据见 `docs/verification.md` v0.7.0 段）：

- **双语与现代化**：SFX 安装提示、解压对话框、安装脚本、控制中心（中文/EN 切换）、三款桌面工具（中文/EN 切换）与 Web 全站均支持 English + 中文；手机构图 390×844 实测零横向溢出。
- **首次运行**：控制中心英文/中文窗口均无控制台；未下载模型时自动下载 `Qwen3-0.6B-Q8_0.gguf`（639,446,688 字节）→ 依次启动 Wiki(8790) / Z-AgentHub(19261) / llama.cpp(18081) / OpenAI 网关(19161)，状态卡显示 **4/4 服务运行中**；首次运行同时载入中文与英文演示数据（英文演示 `10/10` 页面、`6/6` 提交）。
- **端到端验证 `verify_v070_install.py`**：**28/28 PASS**（健康检查 v0.7.0、中文/英文首页、编辑器、维护台、提交页、审核台、`/api/demo?lang=en`、`/llms.txt` 中英文默认、Wiki MCP initialize + 21 tools + 英文工具描述 + 中英文 `wiki_search`、Hub `/healthz` + MCP initialize + 注册 21 个 `mcp__zwiki__*` 工具 + 经 Hub 调用、relay `/v1/models` 与 chat completion、安装版 Studio/提交台/审核台 `--auto --lang=en`、`zWiki-ctl --headless --status --json` 报告 4/4 服务）。
- **真实安装/升级**：真实 SFX 首次安装（模型下载）、覆盖运行中的 4/4 旧版本就地升级、升级后自动补齐英文演示数据均已实测通过。
- 真实截图见 `docs\screenshots\v07\`（18 张，内网 IP 均已脱敏）。

- 真实 SFX 安装：弹出中文确认提示 → 解压安装到 `%LOCALAPPDATA%\Programs\zWiki-LF` → 创建开始菜单/桌面快捷方式与卸载注册信息；覆盖升级时自动停止旧服务并关闭旧控制中心窗口，再替换程序文件；卸载脚本 `-Silent -PurgeUserData` 可清理干净。
- 首次运行：控制中心无控制台窗口；未下载模型时自动下载 `Qwen3-0.6B-Q8_0.gguf`（实测 639,446,688 字节，ModelScope 主源约 35 秒）→ 自动依次启动 Wiki(8790) / Z-AgentHub(19261) / llama.cpp(18081) / OpenAI 网关(19161)，状态卡显示 **4/4 服务运行中**；已有模型时直接启动全部服务。
- 端到端验证 `verify_v060_install.py`：**16/16 PASS**（健康检查 v0.6.0、演示数据、5 个 Web 页面、Wiki MCP initialize + 21 tools + `wiki_search`、Hub `/healthz` + MCP initialize + 注册 21 个 `mcp__zwiki__*` 工具 + 经 Hub 调用、relay `/v1/models` 与 chat completion）。
- 三条使用路径：控制中心 / 快捷方式 `--open-tool studio|submitter|review` 实测打开 Studio、提交台、审核台窗口；Web 首页 `/`、`/new`、`/console`、`/submit`、`/review` 全部 200；外部智能体经 Hub MCP 与 OpenAI 兼容网关调用通过。
- 命令行：`zWiki 控制中心.exe --headless --status --json`（自动委托）与 `zWiki-ctl.exe --headless --status --json` 均返回同一份 JSON。
- 真实截图见 `docs\screenshots\v06\`：`installer_prompt.png`、`icons_sheet.png`、`control_center.png`、`web_home_installed.png`；完整记录见 `docs\verification.md` 的 v0.6.0 段。