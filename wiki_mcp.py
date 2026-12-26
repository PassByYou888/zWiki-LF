# -*- coding: utf-8 -*-
"""zWiki-LF native MCP command line entry.

The HTTP (Streamable HTTP) MCP endpoint is mounted by the main service at
``POST http://<host>:<port>/mcp``. This entry provides the stdio transport
and tool discovery helpers::

    python wiki_mcp.py --stdio                       # newline-delimited JSON-RPC 2.0
    python wiki_mcp.py --info                        # service + MCP summary
    python wiki_mcp.py --list-tools                  # tools/list JSON
    python wiki_mcp.py --stdio --config <path>

For Z-AgentHub / LM Studio / other MCP clients, use either the HTTP endpoint
(``/mcp``) or spawn ``python wiki_mcp.py --stdio`` as a stdio MCP server.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="wiki_mcp",
        description="zWiki-LF native MCP server (stdio transport; HTTP endpoint is served by wiki_lf_service.py at /mcp)",
    )
    ap.add_argument("--config", default=None, help="path to service.json / override config")
    ap.add_argument("--stdio", action="store_true", help="serve MCP over stdio (newline-delimited JSON-RPC 2.0)")
    ap.add_argument("--info", action="store_true", help="print service + MCP summary as JSON")
    ap.add_argument("--list-tools", action="store_true", help="print MCP tools/list JSON")
    ap.add_argument("--server-name", default=None, help="override mcp.server_name")
    args = ap.parse_args(argv)

    from zwikilf import config as cfgmod
    from zwikilf.mcp import WikiMCPCore, stdio_main

    cfg = cfgmod.load_config(args.config)
    if args.server_name:
        mcp_cfg = dict(cfg.get("mcp") or {})
        mcp_cfg["server_name"] = args.server_name
        cfg["mcp"] = mcp_cfg
    cfgmod.ensure_runtime_dirs(cfg)

    if args.list_tools:
        core = WikiMCPCore(None, cfg)
        print(json.dumps({"tools": core.tools()}, ensure_ascii=False, indent=2))
        return 0

    from zwikilf.service import WikiService

    svc = WikiService(cfg)
    core = WikiMCPCore(svc, cfg)

    if args.info:
        from zwikilf.mcp import MCP_PROTOCOL_VERSION, MCP_SERVER_VERSION
        print(json.dumps({
            "server_name": core.server_name,
            "server_version": MCP_SERVER_VERSION,
            "protocol_version": MCP_PROTOCOL_VERSION,
            "token_required": core.token_required,
            "allow_writes": core.allow_writes,
            "tools": core.tool_names(),
            "tool_count": len(core.tool_names()),
            "http_endpoint": "http://%s:%s/mcp" % (
                "127.0.0.1" if str(cfg.get("host")) in ("0.0.0.0", "::", "") else cfg.get("host", "127.0.0.1"),
                cfg.get("port", 8790)),
            "stdio_command": "python wiki_mcp.py --stdio",
            "service": svc.info(),
        }, ensure_ascii=False, indent=2))
        return 0

    if args.stdio:
        try:
            return stdio_main(core)
        except BrokenPipeError:
            return 0
        except KeyboardInterrupt:
            return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())