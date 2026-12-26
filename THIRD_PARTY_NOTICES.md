# Third-Party Notices

Original code and documentation in zWiki-LF (`wiki_lf_service.py`, `wiki_cli.py`, `src/zwikilf/`, `web/`, `clients/pascal/Wiki.*.pas`, `demos/pascal/`, `scripts/`, `docs/`, `tests/`) are released under the MIT License; see `LICENSE`. The service/client skeleton follows the conventions of the author's earlier zCrawl-LF / zCaption-LF projects; the Pascal client, demo kit and review workbench were rewritten for a wiki with revisions and an external submission queue.

## 1. Third-party source included in the repository

- **LingoFuse Pascal bindings `clients/pascal/lingofuse_import.pas` and `clients/pascal/lingofuse_helper.pas`**: from the LingoFuse project, MIT License, Copyright (c) 2026 老张 (Lao Zhang). Unmodified; full license text in `LICENSES/lingofuse-MIT.txt`.
- **`clients/pascal/WikiDemo.Kit.pas` and the code under `demos/pascal/`**: original work for this project.

## 2. Runtime dependencies (not bundled)

- **Flask** — BSD-3-Clause, Copyright (c) Pallets, https://github.com/pallets/flask. Installed with `pip install -r requirements/runtime.txt`; license text in `LICENSES/Flask-BSD-3-Clause.txt`.
- **Werkzeug** — BSD-3-Clause, Copyright (c) Pallets, https://github.com/pallets/werkzeug. Installed with Flask; same BSD-3-Clause terms as Flask.
- **markdown-it-py** — MIT License, Copyright (c) Executable Book Project, https://github.com/executablebooks/markdown-it-py. Installed with `pip install -r requirements/runtime.txt`; license text in `LICENSES/markdown-it-py-MIT.txt`.
- **LingoFuse Python binding** — the `lingofuse` package is imported from a local LingoFuse Python installation (MIT, Copyright (c) 2026 老张) and is not bundled here; it is optional for `--web-only` runs.

## 3. Binaries and runtime not distributed in the repository

- **LingoFuse native runtime**: `LingoFuse64.dll`, `z_ipc_64.dll`, `mimalloc64.dll`, `mimalloc-redirect.dll`. They are copied from a local LingoFuse distribution into `deploy/`; they are not committed to Git. LingoFuse is MIT; mimalloc is MIT (https://github.com/microsoft/mimalloc).
- **Pascal toolchain**: Lazarus and Free Pascal Compiler (GPL/LGPL with linking exception) are not distributed here. The Z core library units referenced through the compiler configuration are not redistributed here either.
- **SQLite**: used through the Python standard library `sqlite3` module (public domain).

## 4. Test data

- The self test and smoke test use only synthetic pages and sample submissions written in the test scripts, plus five small seed pages created by the service on first start (`首页`, `使用指南`, `外部提交流`, `LingoFuse 提交流指南`, `zCrawl-LF 爬虫回传示例`). No third-party content is redistributed in this repository.

## 5. Windows installer / portable bundle (v0.6.0+)

The Windows setup (`zWiki-LF-Setup-*.exe`) and portable ZIP bundle the following components at build time; they are not committed to Git:

- **Python 3.12 embeddable runtime** (PSF License) plus Flask / Werkzeug / Jinja2 / MarkupSafe / itsdangerous / click / blinker (BSD-3-Clause / MIT) and markdown-it-py / mdurl (MIT), installed into `runtime\python\Lib\site-packages`. Python's license is included at `runtime\python\LICENSE.txt`.
- **LingoFuse Python package and native runtime DLLs** (`LingoFuse64.dll`, `z_ipc_64.dll`, `mimalloc64.dll`, `mimalloc-redirect.dll`) — MIT (mimalloc MIT), copied into `app\deploy`, the desktop tool directory and `runtime\python\Lib\site-packages\lingofuse`.
- **llama.cpp** `llama-server.exe` + required DLLs — MIT; LLVM OpenMP runtime under LLVM OpenMP License (license files included in `runtime\llama`).
- **Z-AgentHub source snapshot** — bundled as the MCP hub and OpenAI-compatible relay; its LICENSE is copied to `LICENSES\Z-AgentHub\LICENSE`.
- **Qwen3-0.6B-GGUF (`Qwen3-0.6B-Q8_0.gguf`)** — not bundled; downloaded on first run from ModelScope (primary) or hf-mirror (fallback) into `%LOCALAPPDATA%\zWiki-LF\models` and size-checked against 639,446,688 bytes. Qwen3-0.6B is distributed under its model license (Apache-2.0).
- **7-Zip SFX module** — used only inside the setup executable (LGPL / BSD-3-Clause per 7-Zip license); source at https://www.7-zip.org/.