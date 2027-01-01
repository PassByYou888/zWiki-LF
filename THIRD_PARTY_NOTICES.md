# Third-Party Notices

zWiki-LF 的原创代码与文档（`wiki_lf_service.py`、`wiki_cli.py`、`wiki_mcp.py`、`src/zwikilf/`、`web/`、`clients/pascal/Wiki.*.pas`、`demos/pascal/`）以 MIT 许可证发布，见 `LICENSE`。

## 运行时依赖

- **Flask** — BSD-3-Clause，Copyright (c) Pallets，https://github.com/pallets/flask
- **Werkzeug** — BSD-3-Clause，Copyright (c) Pallets，https://github.com/pallets/werkzeug
- **markdown-it-py** — MIT，Copyright (c) Executable Book Project，https://github.com/executablebooks/markdown-it-py
- **PyInstaller**（打包工具，打包出的单文件可执行程序中包含其引导程序）— GPL-2.0 with Bootloader Exception，https://github.com/pyinstaller/pyinstaller

## 设计与主题

- `clients/pascal/zsuite/` 下的 ZSuite 设计令牌与扁平控件辅助单元来自 Z 系公共界面套件（MIT）。
- Pascal 工具链 Lazarus / Free Pascal Compiler（GPL/LGPL with linking exception）不随仓库分发。

## 内置数据库

- SQLite（含 FTS5 扩展，经 Python 标准库 `sqlite3` 使用）— Public Domain。
