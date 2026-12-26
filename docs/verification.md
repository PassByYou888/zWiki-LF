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