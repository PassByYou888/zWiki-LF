# -*- coding: utf-8 -*-
"""Native Model Context Protocol (MCP) server for zWiki-LF.

Transport matrix
----------------
* **Streamable HTTP**: ``POST /mcp`` on the Flask web service (single JSON-RPC
  request -> single JSON response; notifications -> HTTP 202 empty body).
* **stdio**: ``python wiki_mcp.py --stdio`` (newline-delimited JSON-RPC 2.0).

Both transports share :class:`WikiMCPCore`, so every MCP client (Z-AgentHub,
LM Studio, Claude Desktop, custom scripts) sees the same tools, schemas and
error envelope. No third-party MCP SDK is required: only the Python stdlib.

Protocol version: ``2025-06-18``.
"""

from __future__ import annotations

import copy
import json
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import __version__, config as cfgmod
from .proto import ProtocolError

MCP_PROTOCOL_VERSION = "2025-06-18"
MCP_SERVER_VERSION = __version__
JSONRPC_PARSE_ERROR = -32700
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_INTERNAL_ERROR = -32603
JSONRPC_UNAUTHORIZED = -32001

# Tool names allowed to mutate the Wiki when mcp.allow_writes is false.
READ_ONLY_TOOLS = {
    "wiki_status",
    "wiki_list_pages",
    "wiki_get_page",
    "wiki_search",
    "wiki_history",
    "wiki_diff",
    "wiki_recent",
    "wiki_submissions",
    "wiki_submission",
    "wiki_demo_status",
    "wiki_import_capabilities",
    "wiki_import_job",
    "wiki_rag_status",
    "wiki_rag_search",
    "wiki_rag_ask",
    "wiki_library_capabilities",
    "wiki_library_list",
    "wiki_library_get",
}


def _obj(properties: Optional[Dict[str, Any]] = None,
         required: Optional[List[str]] = None,
         additional: bool = False) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": properties or {},
        "required": list(required or []),
        "additionalProperties": bool(additional),
    }


def _p(desc: str, **extra: Any) -> Dict[str, Any]:
    item: Dict[str, Any] = {"description": desc}
    item.update(extra)
    return item


def _ann(title: str, *, read_only: bool = False, destructive: bool = False,
         idempotent: bool = False) -> Dict[str, Any]:
    return {
        "title": title,
        "readOnlyHint": bool(read_only),
        "destructiveHint": bool(destructive),
        "idempotentHint": bool(idempotent),
        "openWorldHint": False,
    }


def build_tool_specs() -> List[Dict[str, Any]]:
    """Return the MCP tools/list entries (task-oriented, Chinese descriptions)."""
    tags_schema = {
        "oneOf": [
            {"type": "string", "description": "逗号分隔的标签，例如：指南, LingoFuse"},
            {"type": "array", "items": {"type": "string"}, "description": "标签数组"},
        ],
        "description": "标签：逗号分隔字符串或字符串数组",
    }
    return [
        {
            "name": "wiki_status",
            "description": "查看 zWiki-LF 服务状态：健康检查、页面/修订/审核统计、演示数据模式、RAG 配置与 MCP 信息。",
            "inputSchema": _obj({}),
            "annotations": _ann("Wiki 服务状态", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_list_pages",
            "description": "列出 Wiki 页面（可按分类、标签筛选，支持分页与排序）。",
            "inputSchema": _obj({
                "category": _p("分类过滤，例如 general / docs / python / lingofuse", type="string"),
                "tag": _p("标签过滤（精确匹配某个标签）", type="string"),
                "limit": _p("返回数量上限，默认 50，最大 500", type="integer", minimum=1, maximum=500),
                "offset": _p("翻页偏移，默认 0", type="integer", minimum=0),
                "sort": _p("排序：updated（最近更新，默认）或 title（标题）", type="string", enum=["updated", "title"]),
            }),
            "annotations": _ann("列出 Wiki 页面", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_get_page",
            "description": "按 slug 或标题读取一个 Wiki 页面全文，包含元数据、标签、反链、摘要，可选择带修订历史。",
            "inputSchema": _obj({
                "slug": _p("页面 slug 或标题（例如：首页）", type="string"),
                "with_history": _p("是否附带修订历史列表", type="boolean"),
            }, required=["slug"]),
            "annotations": _ann("读取 Wiki 页面", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_search",
            "description": "在 Wiki 页面的标题、正文、摘要与标签中搜索关键词，返回命中页面与摘要片段。",
            "inputSchema": _obj({
                "q": _p("搜索关键词", type="string"),
                "limit": _p("返回条数上限，默认 20，最大 100", type="integer", minimum=1, maximum=100),
            }, required=["q"]),
            "annotations": _ann("搜索 Wiki 页面", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_history",
            "description": "查看指定页面的全部修订记录（版本号、作者、来源、摘要、时间与大小）。",
            "inputSchema": _obj({
                "slug": _p("页面 slug 或标题", type="string"),
            }, required=["slug"]),
            "annotations": _ann("查看页面修订历史", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_diff",
            "description": "对比指定页面两个修订版本的 unified diff（默认对比上一版与当前版）。",
            "inputSchema": _obj({
                "slug": _p("页面 slug 或标题", type="string"),
                "from_rev": _p("起始修订号；省略时取 to_rev 的上一版", type="integer", minimum=1),
                "to_rev": _p("目标修订号；省略时为当前版本", type="integer", minimum=1),
            }, required=["slug"]),
            "annotations": _ann("对比页面修订", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_recent",
            "description": "查看最近活动流（新建、编辑、审核、提交、RAG 同步等），可按活动类型过滤。",
            "inputSchema": _obj({
                "limit": _p("返回条数上限，默认 30，最大 200", type="integer", minimum=1, maximum=200),
                "kind": _p("活动类型过滤，例如 create/update/approve/submit/rag_push", type="string"),
            }),
            "annotations": _ann("查看最近活动", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_submissions",
            "description": "查看外部提交流审核队列（待审核 / 已批准 / 已驳回 / 全部）以及各状态计数。",
            "inputSchema": _obj({
                "status": _p("状态：pending（默认）/ approved / rejected / all", type="string", enum=["pending", "approved", "rejected", "all"]),
                "limit": _p("返回条数上限，默认 100，最大 500", type="integer", minimum=1, maximum=500),
            }),
            "annotations": _ann("查看审核队列", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_submission",
            "description": "查看单条外部提交的完整详情（正文、来源、原链接、去重键、审核结果等）。",
            "inputSchema": _obj({
                "id": _p("提交编号", type="integer", minimum=1),
            }, required=["id"]),
            "annotations": _ann("查看提交详情", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_demo_status",
            "description": "查看内置中文演示数据的载入状态（演示页面与示例提交的已载入数量）。",
            "inputSchema": _obj({}),
            "annotations": _ann("查看演示数据状态", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_save_page",
            "description": "新建或更新一个 Wiki 页面，自动生成新的修订版本。适合助手直接维护知识页、修订现有正文。",
            "inputSchema": _obj({
                "title": _p("页面标题（新建必填；更新已有页面时可传现有标题）", type="string"),
                "content": _p("Markdown 正文", type="string"),
                "slug": _p("指定已有页面 slug；省略时按标题定位或生成", type="string"),
                "summary": _p("一句话摘要", type="string"),
                "author": _p("作者署名，默认 mcp-client", type="string"),
                "category": _p("分类，默认 general", type="string"),
                "tags": tags_schema,
                "comment": _p("修订说明，例如 MCP 更新", type="string"),
                "force": _p("是否强制覆盖受保护页面，默认 false", type="boolean"),
            }, required=["title", "content"]),
            "annotations": _ann("新建或编辑页面"),
        },
        {
            "name": "wiki_delete_page",
            "description": "删除一个 Wiki 页面及其全部修订历史（不可恢复，请谨慎调用）。",
            "inputSchema": _obj({
                "slug": _p("页面 slug 或标题", type="string"),
                "actor": _p("操作者署名，默认 mcp-client", type="string"),
            }, required=["slug"]),
            "annotations": _ann("删除页面", destructive=True),
        },
        {
            "name": "wiki_revert_page",
            "description": "把页面回退到指定历史修订，生成一条新的当前修订（保留完整历史，可再次回退）。",
            "inputSchema": _obj({
                "slug": _p("页面 slug 或标题", type="string"),
                "rev": _p("要恢复到的修订号", type="integer", minimum=1),
                "actor": _p("操作者署名，默认 mcp-client", type="string"),
            }, required=["slug", "rev"]),
            "annotations": _ann("回退页面修订"),
        },
        {
            "name": "wiki_submit",
            "description": "外部工具流（爬虫、远程系统、其他 Agent）提交一条内容进入审核队列，批准后建页或追加到已有页面。",
            "inputSchema": _obj({
                "title": _p("条目标题", type="string"),
                "content": _p("Markdown 正文", type="string"),
                "source": _p("来源工具名，默认 mcp-client", type="string"),
                "author": _p("提交者署名，默认 mcp-client", type="string"),
                "summary": _p("一句话摘要", type="string"),
                "category": _p("分类，默认 general", type="string"),
                "tags": tags_schema,
                "url": _p("原始链接", type="string"),
                "dedupe_key": _p("去重键；省略且提供 url 时自动用 url 去重", type="string"),
                "target_slug": _p("目标页面 slug（可选）", type="string"),
                "attach_mode": _p("批准入库方式：auto / append / replace", type="string", enum=["auto", "append", "replace"]),
            }, required=["title", "content"]),
            "annotations": _ann("提交外部条目到审核队列"),
        },
        {
            "name": "wiki_ingest",
            "description": "批量把多条外部内容提交到审核队列（爬虫批次、远程系统回传），单次最多 200 条。",
            "inputSchema": _obj({
                "items": _p("条目数组；每项支持 title/content/source/author/summary/category/tags/url/dedupe_key/target_slug/attach_mode", type="array", items={"type": "object"}),
                "source": _p("默认来源工具名，默认 mcp-client", type="string"),
                "author": _p("默认提交者，默认 mcp-client", type="string"),
                "category": _p("默认分类，默认 general", type="string"),
                "tags": tags_schema,
            }, required=["items"]),
            "annotations": _ann("批量提交外部条目"),
        },
        {
            "name": "wiki_review",
            "description": "审核一条待审核提交：approve 批准入库（自动建页或追加到已有页面）或 reject 驳回。",
            "inputSchema": _obj({
                "id": _p("提交编号", type="integer", minimum=1),
                "action": _p("审核动作：approve 或 reject", type="string", enum=["approve", "reject"]),
                "reviewer": _p("审核人署名，默认 mcp-reviewer", type="string"),
                "note": _p("审核备注", type="string"),
            }, required=["id", "action"]),
            "annotations": _ann("审核外部提交"),
        },
        {
            "name": "wiki_demo_load",
            "description": "载入内置中文演示数据：load 只补充缺少的演示内容；reset 会清空当前库并只保留演示数据。",
            "inputSchema": _obj({
                "action": _p("load（加入，默认）或 reset（重置为演示数据）", type="string", enum=["load", "reset"]),
                "actor": _p("操作者署名，默认 mcp-demo", type="string"),
            }),
            "annotations": _ann("载入演示数据", destructive=True),
        },
        {
            "name": "wiki_import_web",
            "description": "用 Z 系爬虫/镜像能力把指定网址的网页搬到 Wiki：下载图片、视频、音频、样式等全部资源到本地并重写为本地地址，生成 Markdown 页面。include_links=false 时清除所有超链接；include_links=true 时按 depth(1-3) 下载链接页面，无法下载的链接自动移除。也支持传入爬虫已抓到的 html 走同一条本地化路线。",
            "inputSchema": _obj({
                "url": _p("要导入的网页地址（http/https）", type="string"),
                "title": _p("页面标题，可选，留空用网页标题", type="string"),
                "include_links": _p("是否保留并下载链接页面，默认 false", type="boolean"),
                "depth": _p("链接深度 1-3，默认 1（仅 include_links=true 时生效）", type="integer", minimum=1, maximum=3),
                "max_pages": _p("最多下载页面数，默认 12", type="integer", minimum=1, maximum=30),
                "category": _p("目标分类，默认 web", type="string"),
                "tags": tags_schema,
                "author": _p("操作者署名，默认 zWiki WebImport", type="string"),
                "review": _p("是否进入审核队列（默认 false 直接发布）", type="boolean"),
                "html": _p("可选：由爬虫提供的网页 HTML（提供后不再请求该 url 的页面本身）", type="string"),
                "timeout_s": _p("单个请求超时秒数，默认 20", type="number"),
                "max_asset_mb": _p("单个资源大小上限 MB，默认 80", type="number"),
            }, required=["url"]),
            "annotations": _ann("网页镜像导入 Wiki"),
        },
        {
            "name": "wiki_import_capabilities",
            "description": "查看文档一键导入中心能力：424 种格式、6 大格式组、LingoFuse 与 Notepad++ 全部源代码后缀、语法高亮引擎与统计。",
            "inputSchema": _obj({}),
            "annotations": _ann("查看文档导入能力", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_import_docs",
            "description": "一键导入目录或文件到 Wiki：支持 Office、其他与不常见办公格式、纯文本/超大文本、JSON/XML/HTML/H5/配置、LingoFuse 全部语言与 Notepad++ 全部源代码后缀；源代码自动高亮，超大文件自动分卷为多个 Wiki 页面。",
            "inputSchema": _obj({
                "roots": {
                    "oneOf": [
                        {"type": "string", "description": "一个或多个路径：换行/分号分隔"},
                        {"type": "array", "items": {"type": "string"}, "description": "路径数组（文件、目录、整盘或 UNC 共享）"},
                    ],
                    "description": "要导入的文件、目录、整盘或网络共享路径",
                },
                "paths": _p("roots 的别名，路径数组或换行分隔字符串", type="array", items={"type": "string"}),
                "root": _p("单个文件或目录路径", type="string"),
                "groups": _p("格式组过滤：office / ebook / text / data / web / code，或 @code 等组标记；省略=全部", type="array", items={"type": "string"}),
                "exts": _p("扩展名或格式键过滤，如 .pdf,.py,makefile；省略=全部", type="array", items={"type": "string"}),
                "mode": _p("publish（直接发布，默认）或 review（进入审核队列）", type="string", enum=["publish", "review"]),
                "category": _p("目标分类；auto（默认）会按格式自动识别源代码→code，其余→docs", type="string"),
                "tags": tags_schema,
                "recursive": _p("是否递归扫描子目录，默认 true", type="boolean"),
                "max_files": _p("最多处理文件数，默认 2000", type="integer", minimum=1, maximum=100000),
                "max_file_mb": _p("单文件上限 MB，默认 64", type="number", minimum=0.1, maximum=2048),
                "author": _p("操作者署名，默认 mcp-doc-import", type="string"),
                "wait_seconds": _p("等待任务完成秒数，0（默认）立即返回任务 ID", type="number", minimum=0, maximum=600),
            }),
            "annotations": _ann("一键导入文档与源代码目录"),
        },
        {
            "name": "wiki_import_job",
            "description": "查询文档导入任务进度与结果（发现/导入/更新/跳过/失败统计）；可指定 wait_seconds 等待任务完成。",
            "inputSchema": _obj({
                "job_id": _p("导入任务 ID", type="integer", minimum=1),
                "wait_seconds": _p("等待完成秒数，默认 0 立即返回", type="number", minimum=0, maximum=600),
            }, required=["job_id"]),
            "annotations": _ann("查询文档导入任务", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_rag_status",
            "description": "查看与 Z-AgentHub RAG / Weaver 的协同状态（未配置时返回独立运行模式）。",
            "inputSchema": _obj({
                "probe": _p("是否探测 Z-AgentHub（默认 true）", type="boolean"),
            }),
            "annotations": _ann("查看 RAG 协同状态", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_rag_sync",
            "description": "把单个 Wiki 页面推送到 Z-AgentHub RAG，或触发 Weaver 全量/增量同步（需要先配置 rag.base_url 与令牌）。",
            "inputSchema": _obj({
                "slug": _p("只推送单个页面时填写页面 slug；省略则触发 Weaver 同步", type="string"),
                "full": _p("是否触发 Weaver 全量同步，默认 false", type="boolean"),
                "category": _p("Weaver 同步的分类过滤", type="string"),
                "max_pages": _p("Weaver 单次最大同步页面数，默认 2000", type="integer", minimum=1, maximum=2000),
                "actor": _p("操作者署名，默认 mcp-client", type="string"),
            }),
            "annotations": _ann("同步 Wiki 到 RAG"),
        },
        {
            "name": "wiki_rag_search",
            "description": "调用 Z-AgentHub RAG 做混合检索，返回相关文档片段与来源。",
            "inputSchema": _obj({
                "query": _p("检索问题或关键词", type="string"),
                "top_k": _p("返回条数，默认 5，最大 50", type="integer", minimum=1, maximum=50),
                "alpha": _p("混合检索权重 0.0-1.0（可选）", type="number", minimum=0, maximum=1),
                "hybrid": _p("是否启用混合检索（可选）", type="boolean"),
            }, required=["query"]),
            "annotations": _ann("检索 RAG 知识库", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_rag_ask",
            "description": "调用 Z-AgentHub RAG 回答问题并返回答案与引用来源（需要 Hub 配置对话模型）。",
            "inputSchema": _obj({
                "question": _p("要向 RAG 提问的问题", type="string"),
                "top_k": _p("引用片段数量，默认 5，最大 50", type="integer", minimum=1, maximum=50),
            }, required=["question"]),
            "annotations": _ann("向 RAG 提问", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_library_capabilities",
            "description": "查看媒体与文件库能力与统计：图片/视频/音频/文档/压缩包/其他数量、总占用、单文件上限（默认 2048 MB）、两种模式（archive 整文件存档 / split 拆分为知识库）、SHA-256 内容寻址存储与 HTTP Range 播放支持。",
            "inputSchema": _obj({}),
            "annotations": _ann("查看媒体库能力", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_library_list",
            "description": "浏览或搜索媒体与文件库：按关键词、类型（image/video/audio/document/archive/other）、分类、标签、关联 Wiki 页面过滤，支持分页与排序。",
            "inputSchema": _obj({
                "q": _p("搜索关键词（标题 / 文件名 / 标签 / 说明）", type="string"),
                "kind": _p("类型过滤：image / video / audio / document / archive / other", type="string", enum=["image", "video", "audio", "document", "archive", "other"]),
                "category": _p("分类过滤，例如 media / docs / code", type="string"),
                "tag": _p("标签过滤", type="string"),
                "page_slug": _p("按关联 Wiki 页面 slug 过滤", type="string"),
                "sort": _p("排序：newest（默认）/ oldest / title / largest", type="string", enum=["newest", "oldest", "title", "largest"]),
                "limit": _p("返回数量上限，默认 20，最大 500", type="integer", minimum=1, maximum=500),
                "offset": _p("翻页偏移，默认 0", type="integer", minimum=0),
            }),
            "annotations": _ann("浏览与搜索媒体库", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_library_get",
            "description": "按媒体库条目 ID 或 SHA-256 查看单个文件详情（标题、文件名、类型、MIME、大小、标签、摘要、页面关联、嵌入 Markdown、播放与下载 URL）。",
            "inputSchema": _obj({
                "id": _p("媒体库条目 ID 或 64 位 SHA-256", type="string"),
            }, required=["id"]),
            "annotations": _ann("查看媒体库文件详情", read_only=True, idempotent=True),
        },
        {
            "name": "wiki_library_submit",
            "description": "把服务器本机路径（文件或目录）提交到媒体与文件库，必须明确 mode：archive = 整文件原样存档（支持任意格式与任意视频）；split = 拆分为知识库（图片/视频/音频生成可播放 Wiki 页面，文档/文本/源代码由转换引擎分卷成 Wiki 页面）。按 SHA-256 去重。",
            "inputSchema": _obj({
                "paths": {
                    "oneOf": [
                        {"type": "string", "description": "一个或多个路径：换行/分号分隔"},
                        {"type": "array", "items": {"type": "string"}, "description": "文件或目录路径数组"},
                    ],
                    "description": "要入库的文件、目录或视频路径（服务器本机可访问）",
                },
                "path": _p("单个文件或目录路径（paths 的别名）", type="string"),
                "mode": _p("入库方式：archive（整文件存档，默认）或 split（拆分为知识库）", type="string", enum=["archive", "split"]),
                "title": _p("标题（仅单文件时生效；留空取文件名）", type="string"),
                "summary": _p("说明 / 备注（进入搜索索引）", type="string"),
                "category": _p("分类；auto（默认）存档→media，文档拆分→code / docs", type="string"),
                "tags": tags_schema,
                "author": _p("操作者署名，默认 mcp-library", type="string"),
                "recursive": _p("目录是否递归，默认 true", type="boolean"),
                "max_files": _p("单次最多处理文件数（默认取服务配置，通常 100）", type="integer", minimum=1, maximum=2000),
                "wait_seconds": _p("文档拆分时等待转换任务完成的秒数，0（默认）立即返回", type="number", minimum=0, maximum=600),
            }, required=["paths"]),
            "annotations": _ann("提交图片/视频/文件到媒体库"),
        },
        {
            "name": "wiki_library_split",
            "description": "把已经整文件存档在媒体库中的条目拆分为知识库：图片/视频/音频生成可播放 Wiki 页面；支持的文档/文本/源代码交给转换引擎分卷入库。",
            "inputSchema": _obj({
                "id": _p("媒体库条目 ID 或 SHA-256", type="string"),
                "title": _p("Wiki 页面标题（可选）", type="string"),
                "summary": _p("页面摘要（可选）", type="string"),
                "category": _p("目标分类；auto（默认）按类型自动识别", type="string"),
                "tags": tags_schema,
                "author": _p("操作者署名，默认 mcp-library", type="string"),
            }, required=["id"]),
            "annotations": _ann("把存档文件拆分为知识库"),
        },
    ]


EN_TOOL_META: Dict[str, Dict[str, Any]] = {
    "wiki_import_capabilities": {
        "title": "Document import capabilities",
        "description": "Inspect the one-click document import center: 424 formats, 6 format groups, all LingoFuse and Notepad++ source suffixes, syntax highlighting engine, limits and stats.",
        "params": {},
    },
    "wiki_import_docs": {
        "title": "One-click import documents/folders",
        "description": "Import files or directories into Wiki in one click: Office and less-common office formats, plain/large text, JSON/XML/HTML/H5/config, all LingoFuse languages and all Notepad++ source suffixes. Source code is syntax-highlighted; very large files are split into linked Wiki pages.",
        "params": {
            "roots": "Files, folders, drive roots or UNC paths to import",
            "paths": "Alias of roots",
            "root": "Single file or folder path",
            "groups": "Format groups: office / ebook / text / data / web / code, or @code style tokens; empty = all",
            "exts": "Extension or format-key filter, e.g. .pdf, .py, makefile; empty = all",
            "mode": "publish (default) or review",
            "category": "Target category; auto (default) sends source code to code and other formats to docs",
            "tags": "Tags (comma-separated string or array)",
            "recursive": "Recursively scan subfolders (default true)",
            "max_files": "Maximum files per job (default 2000)",
            "max_file_mb": "Maximum file size in MB (default 64)",
            "author": "Operator signature",
            "wait_seconds": "Seconds to wait for completion; 0 returns the job ID immediately",
        },
    },
    "wiki_import_job": {
        "title": "Document import job progress",
        "description": "Inspect a document import job's progress and result counts; optionally wait up to wait_seconds for completion.",
        "params": {
            "job_id": "Import job ID",
            "wait_seconds": "Seconds to wait for completion; 0 returns immediately",
        },
    },
    "wiki_status": {
        "title": "Wiki service status",
        "description": "Inspect zWiki-LF service status: health checks, page/revision/review statistics, demo data mode, RAG configuration, and MCP information.",
        "params": {},
    },
    "wiki_list_pages": {
        "title": "List Wiki pages",
        "description": "List Wiki pages with optional category and tag filters, pagination, and sorting.",
        "params": {
            "category": "Category filter, e.g. general / docs / python / lingofuse",
            "tag": "Exact tag filter",
            "limit": "Maximum items to return (default 50, max 500)",
            "offset": "Pagination offset (default 0)",
            "sort": "Sort order: updated (default) or title",
        },
    },
    "wiki_get_page": {
        "title": "Read a Wiki page",
        "description": "Read a Wiki page by slug or title, including metadata, tags, backlinks, summary, and optional revision history.",
        "params": {
            "slug": "Page slug or title (for example: home or Home)",
            "with_history": "Include the revision history list",
        },
    },
    "wiki_search": {
        "title": "Search Wiki pages",
        "description": "Search titles, content, summaries, and tags; returns matching pages with highlighted snippets.",
        "params": {
            "q": "Search keywords",
            "limit": "Maximum results (default 20, max 100)",
        },
    },
    "wiki_history": {
        "title": "View page revision history",
        "description": "Show every revision of a page (revision number, author, source, summary, timestamp, and size).",
        "params": {"slug": "Page slug or title"},
    },
    "wiki_diff": {
        "title": "Compare page revisions",
        "description": "Return a unified diff between two revisions of a page (defaults to the previous revision vs. current).",
        "params": {
            "slug": "Page slug or title",
            "from_rev": "Starting revision; defaults to the revision before to_rev",
            "to_rev": "Target revision; defaults to the current revision",
        },
    },
    "wiki_recent": {
        "title": "View recent activity",
        "description": "View the recent activity stream (create, update, review, submit, RAG sync, etc.) with an optional kind filter.",
        "params": {
            "limit": "Maximum items (default 30, max 200)",
            "kind": "Activity kind filter, e.g. create/update/approve/submit/rag_push",
        },
    },
    "wiki_submissions": {
        "title": "View review queue",
        "description": "List the external submission review queue (pending / approved / rejected / all) with per-status counts.",
        "params": {
            "status": "Status: pending (default) / approved / rejected / all",
            "limit": "Maximum items (default 100, max 500)",
        },
    },
    "wiki_submission": {
        "title": "View submission details",
        "description": "Read one external submission in full (content, source, URL, dedupe key, review result, etc.).",
        "params": {"id": "Submission ID"},
    },
    "wiki_demo_status": {
        "title": "Inspect demo data status",
        "description": "Check whether the built-in demo dataset (Chinese or English) is loaded and how many demo pages and sample submissions are present.",
        "params": {"lang": "Demo pack language: zh-CN (default) or en"},
    },
    "wiki_save_page": {
        "title": "Create or edit a page",
        "description": "Create or update a Wiki page and automatically create a new revision. Ideal for assistants maintaining knowledge pages.",
        "params": {
            "title": "Page title (required when creating; may repeat the current title when updating)",
            "content": "Markdown content",
            "slug": "Existing page slug; when omitted, resolved by title or generated",
            "summary": "One-line summary",
            "author": "Author name (default mcp-client)",
            "category": "Category (default general)",
            "tags": "Tags: comma-separated string or array of strings",
            "comment": "Revision note, e.g. MCP update",
            "force": "Overwrite a protected page (default false)",
        },
    },
    "wiki_delete_page": {
        "title": "Delete a page",
        "description": "Delete a Wiki page and all of its revisions (irreversible — use with care).",
        "params": {
            "slug": "Page slug or title",
            "actor": "Actor name (default mcp-client)",
        },
    },
    "wiki_revert_page": {
        "title": "Revert a page revision",
        "description": "Restore a page to a historical revision by creating a new current revision (history is preserved; you can revert again).",
        "params": {
            "slug": "Page slug or title",
            "rev": "Revision number to restore",
            "actor": "Actor name (default mcp-client)",
        },
    },
    "wiki_submit": {
        "title": "Submit an external item",
        "description": "Submit one item from an external pipeline (crawler, remote system, another agent) into the review queue; on approval it creates a page or appends to an existing page.",
        "params": {
            "title": "Item title",
            "content": "Markdown content",
            "source": "Source tool name (default mcp-client)",
            "author": "Author name (default mcp-client)",
            "summary": "One-line summary",
            "category": "Category (default general)",
            "tags": "Tags: comma-separated string or array of strings",
            "url": "Original URL",
            "dedupe_key": "Dedupe key; when omitted and url is given, url is used",
            "target_slug": "Target page slug (optional)",
            "attach_mode": "Publish mode: auto / append / replace",
        },
    },
    "wiki_ingest": {
        "title": "Bulk submit external items",
        "description": "Submit multiple external items into the review queue in one call (crawler batches, remote sync); up to 200 items per call.",
        "params": {
            "items": "Array of items; each supports title/content/source/author/summary/category/tags/url/dedupe_key/target_slug/attach_mode",
            "source": "Default source tool (default mcp-client)",
            "author": "Default author (default mcp-client)",
            "category": "Default category (default general)",
            "tags": "Default tags: comma-separated string or array of strings",
        },
    },
    "wiki_review": {
        "title": "Review an external submission",
        "description": "Review a pending submission: approve publishes it (new page or append), reject marks it rejected.",
        "params": {
            "id": "Submission ID",
            "action": "Review action: approve or reject",
            "reviewer": "Reviewer name (default mcp-reviewer)",
            "note": "Review note",
        },
    },
    "wiki_demo_load": {
        "title": "Load demo data",
        "description": "Load built-in demo data: load adds only missing demo content; reset clears the current database and keeps only demo data. Supports Chinese and English demo packs.",
        "params": {
            "action": "load (add, default) or reset (replace with demo data)",
            "actor": "Actor name (default mcp-demo)",
            "lang": "Demo pack language: zh-CN (default) or en",
        },
    },
    "wiki_rag_status": {
        "title": "Check RAG cooperation status",
        "description": "Check cooperation status with Z-AgentHub RAG / Weaver (returns standalone mode when not configured).",
        "params": {"probe": "Probe Z-AgentHub (default true)"},
    },
    "wiki_rag_sync": {
        "title": "Sync Wiki to RAG",
        "description": "Push one Wiki page to Z-AgentHub RAG, or trigger a full/incremental Weaver sync (requires rag.base_url and token).",
        "params": {
            "slug": "Page slug to push one page; omit to trigger Weaver sync",
            "full": "Trigger a full Weaver sync (default false)",
            "category": "Category filter for Weaver sync",
            "max_pages": "Maximum pages for Weaver sync (default 2000)",
            "actor": "Actor name (default mcp-client)",
        },
    },
    "wiki_rag_search": {
        "title": "Search the RAG knowledge base",
        "description": "Run hybrid retrieval against Z-AgentHub RAG and return relevant snippets with sources.",
        "params": {
            "query": "Question or keywords to retrieve",
            "top_k": "Number of snippets (default 5, max 50)",
            "alpha": "Hybrid weight 0.0-1.0 (optional)",
            "hybrid": "Enable hybrid retrieval (optional)",
        },
    },
    "wiki_rag_ask": {
        "title": "Ask RAG a question",
        "description": "Ask Z-AgentHub RAG a question and return the answer with cited sources (requires a chat model configured in the Hub).",
        "params": {
            "question": "Question for RAG",
            "top_k": "Number of cited snippets (default 5, max 50)",
        },
    },
    "wiki_library_capabilities": {
        "title": "Media & file library capabilities",
        "description": "Inspect media & file library capabilities and stats: counts of images / videos / audio / documents / archives / other, total storage, max file size (default 2048 MB), two modes (archive whole file / split into wiki pages), SHA-256 content-addressed storage and HTTP Range playback.",
        "params": {},
    },
    "wiki_library_list": {
        "title": "Browse & search media library",
        "description": "Browse or search the media & file library by keyword, kind (image/video/audio/document/archive/other), category, tag or linked Wiki page, with pagination and sorting.",
        "params": {
            "q": "Search keyword (title / filename / tags / description)",
            "kind": "Kind filter: image / video / audio / document / archive / other",
            "category": "Category filter, e.g. media / docs / code",
            "tag": "Tag filter",
            "page_slug": "Linked Wiki page slug filter",
            "sort": "Sort: newest (default) / oldest / title / largest",
            "limit": "Maximum items to return (default 20, max 500)",
            "offset": "Pagination offset (default 0)",
        },
    },
    "wiki_library_get": {
        "title": "Get media library item",
        "description": "Get one library item by ID or SHA-256 (title, filename, kind, MIME, size, tags, summary, linked page, embed Markdown, playback and download URLs).",
        "params": {
            "id": "Library item ID or 64-char SHA-256",
        },
    },
    "wiki_library_submit": {
        "title": "Submit media / files to library",
        "description": "Submit server-local files or folders to the media & file library with an explicit mode: archive = whole-file archive (store files unchanged; any format, including any video); split = split into the knowledge base (images/videos/audio become a playable Wiki page; documents, text and source code are converted/chunked into Wiki pages). Deduplicated by SHA-256.",
        "params": {
            "paths": "File, folder or video path(s) accessible on the server",
            "path": "Single path (alias of paths)",
            "mode": "archive (whole-file archive, default) or split (split into wiki pages)",
            "title": "Title (single file only; defaults to filename)",
            "summary": "Description / note (searchable)",
            "category": "Category; auto (default): archive → media, docs split → code / docs",
            "tags": "Tags (comma-separated string or array)",
            "author": "Operator signature (default mcp-library)",
            "recursive": "Recurse into folders (default true)",
            "max_files": "Maximum files per call (default from server config, usually 100)",
            "wait_seconds": "Seconds to wait for document conversion jobs; 0 returns immediately",
        },
    },
    "wiki_library_split": {
        "title": "Split archived file into knowledge base",
        "description": "Split an already archived library item into the knowledge base: images/videos/audio become a playable Wiki page; supported documents, text and source code go through the converter and are auto-chunked into Wiki pages.",
        "params": {
            "id": "Library item ID or SHA-256",
            "title": "Wiki page title (optional)",
            "summary": "Page summary (optional)",
            "category": "Target category; auto (default) detects by kind",
            "tags": "Tags (comma-separated string or array)",
            "author": "Operator signature (default mcp-library)",
        },
    },
}


def _norm_mcp_lang(lang: Any) -> str:
    raw = str(lang or "bilingual").strip().lower().replace("_", "-")
    if raw.startswith("en"):
        return "en"
    if raw.startswith("zh"):
        return "zh"
    return "bilingual"


def localize_tool_specs(specs: List[Dict[str, Any]], lang: Any = None) -> List[Dict[str, Any]]:
    """Return tool specs localized for ``en``, ``zh`` or ``bilingual`` (default)."""
    mode = _norm_mcp_lang(lang)
    out = copy.deepcopy(specs)
    for tool in out:
        meta = EN_TOOL_META.get(tool.get("name"))
        if not meta:
            continue
        en_desc = meta.get("description") or ""
        zh_desc = tool.get("description") or ""
        if mode == "en":
            tool["description"] = en_desc
        elif mode == "bilingual":
            tool["description"] = en_desc + "\n\n中文：" + zh_desc
        ann = tool.get("annotations")
        if isinstance(ann, dict):
            en_title = meta.get("title") or ""
            zh_title = ann.get("title") or ""
            if mode == "en":
                ann["title"] = en_title
            elif mode == "bilingual":
                ann["title"] = en_title + " / " + zh_title
        props = tool.get("inputSchema", {}).get("properties")
        if isinstance(props, dict):
            for pname, pmeta in meta.get("params", {}).items():
                prop = props.get(pname)
                if not isinstance(prop, dict):
                    continue
                zh_pdesc = prop.get("description") or ""
                if mode == "en":
                    prop["description"] = pmeta
                elif mode == "bilingual":
                    prop["description"] = pmeta + " / " + zh_pdesc
                alts = prop.get("oneOf")
                if isinstance(alts, list):
                    for alt in alts:
                        if not isinstance(alt, dict) or not alt.get("description"):
                            continue
                        alt_type = alt.get("type")
                        if alt_type == "string" and pname == "tags":
                            en_alt = "Comma-separated tags, e.g. guide, LingoFuse"
                        elif alt_type == "array" and pname == "tags":
                            en_alt = "Array of tags"
                        else:
                            en_alt = ""
                        if not en_alt:
                            continue
                        if mode == "en":
                            alt["description"] = en_alt
                        elif mode == "bilingual":
                            alt["description"] = en_alt + " / " + (alt.get("description") or "")
            if tool.get("name") == "wiki_demo_load" and isinstance(props.get("lang"), dict):
                # The Chinese source spec may not have a lang property yet.
                pass
    # Ensure demo tools expose lang even when called against older specs.
    for tool in out:
        if tool.get("name") in ("wiki_demo_status", "wiki_demo_load"):
            props = tool.setdefault("inputSchema", {}).setdefault("properties", {})
            if "lang" not in props:
                desc_zh = "演示语言：zh-CN（默认）或 en"
                desc_en = "Demo language: zh-CN (default) or en"
                props["lang"] = {
                    "type": "string",
                    "enum": ["zh-CN", "en"],
                    "description": desc_en if mode == "en" else (desc_zh if mode == "zh" else desc_en + " / " + desc_zh),
                }
    return out

class WikiMCPCore:
    """JSON-RPC 2.0 / MCP dispatcher over a :class:`WikiService` instance."""

    def __init__(self, svc: Any, cfg: Dict[str, Any]) -> None:
        self.svc = svc
        self.cfg = cfg or {}
        self.settings = cfgmod.mcp_settings(self.cfg)
        self._tools = build_tool_specs()
        self._tool_map = {t["name"]: t for t in self._tools}
        self._handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {
            "wiki_status": self._tool_status,
            "wiki_list_pages": self._tool_list_pages,
            "wiki_get_page": self._tool_get_page,
            "wiki_search": self._tool_search,
            "wiki_history": self._tool_history,
            "wiki_diff": self._tool_diff,
            "wiki_recent": self._tool_recent,
            "wiki_submissions": self._tool_submissions,
            "wiki_submission": self._tool_submission,
            "wiki_demo_status": self._tool_demo_status,
            "wiki_save_page": self._tool_save_page,
            "wiki_delete_page": self._tool_delete_page,
            "wiki_revert_page": self._tool_revert_page,
            "wiki_submit": self._tool_submit,
            "wiki_ingest": self._tool_ingest,
            "wiki_review": self._tool_review,
            "wiki_demo_load": self._tool_demo_load,
            "wiki_import_web": self._tool_import_web,
            "wiki_import_capabilities": self._tool_import_capabilities,
            "wiki_import_docs": self._tool_import_docs,
            "wiki_import_job": self._tool_import_job,
            "wiki_rag_status": self._tool_rag_status,
            "wiki_rag_sync": self._tool_rag_sync,
            "wiki_rag_search": self._tool_rag_search,
            "wiki_rag_ask": self._tool_rag_ask,
            "wiki_library_capabilities": self._tool_library_capabilities,
            "wiki_library_list": self._tool_library_list,
            "wiki_library_get": self._tool_library_get,
            "wiki_library_submit": self._tool_library_submit,
            "wiki_library_split": self._tool_library_split,
        }
        self._lock = threading.Lock()
        self._counts = {"requests": 0, "tool_calls": 0, "errors": 0, "by_tool": {}}

    # ------------------------------------------------------------- metadata
    @property
    def server_name(self) -> str:
        return str(self.settings.get("server_name") or "zwiki-lf-mcp")

    @property
    def token(self) -> str:
        return str(self.settings.get("token") or "")

    @property
    def token_required(self) -> bool:
        return bool(self.token)

    @property
    def allow_writes(self) -> bool:
        return bool(self.settings.get("allow_writes", True))

    def tools(self, lang: Any = None) -> List[Dict[str, Any]]:
        """Return MCP tool specs. ``lang`` may be en, zh*, or bilingual (default)."""
        return localize_tool_specs(self._tools, lang)

    def tool_names(self) -> List[str]:
        return [t["name"] for t in self._tools]

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            counts = copy.deepcopy(self._counts)
        return counts

    def public_info(self, endpoint_url: str = "") -> Dict[str, Any]:
        return {
            "enabled": bool(self.settings.get("http_enabled", True)),
            "transport": ["http", "stdio"],
            "endpoint": endpoint_url or "/mcp",
            "stdio_command": "python wiki_mcp.py --stdio",
            "protocol_version": MCP_PROTOCOL_VERSION,
            "server_name": self.server_name,
            "server_version": MCP_SERVER_VERSION,
            "token_required": self.token_required,
            "allow_writes": self.allow_writes,
            "max_body_bytes": int(self.settings.get("max_body_bytes") or 0),
            "tools": self.tool_names(),
            "tool_count": len(self._tools),
            "languages": ["en", "zh-CN"],
            "default_language": "bilingual",
            "calls": self.stats(),
        }

    def auth_ok(self, headers: Any) -> bool:
        """Check Bearer / X-MCP-Token headers when a token is configured."""
        if not self.token:
            return True
        supplied = ""
        try:
            supplied = str(headers.get("Authorization") or "").strip()
            if supplied.lower().startswith("bearer "):
                supplied = supplied[7:].strip()
            if not supplied:
                supplied = str(headers.get("X-MCP-Token") or "").strip()
        except Exception:  # noqa: BLE001
            supplied = ""
        return bool(supplied) and supplied == self.token

    # -------------------------------------------------------- JSON-RPC layer
    @staticmethod
    def rpc_result(request_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def rpc_error(request_id: Any, code: int, message: str,
                  data: Optional[Any] = None) -> Dict[str, Any]:
        err: Dict[str, Any] = {"code": int(code), "message": str(message)}
        if data is not None:
            err["data"] = data
        return {"jsonrpc": "2.0", "id": request_id, "error": err}

    def _initialize_result(self, params: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
                "prompts": {"listChanged": False},
            },
            "serverInfo": {
                "name": self.server_name,
                "version": MCP_SERVER_VERSION,
            },
            "instructions": (
                "EN: zWiki-LF MCP server (bilingual EN/ZH). Read with wiki_list_pages / wiki_get_page / wiki_search, "
                "maintain pages with wiki_save_page, submit external content with wiki_submit / wiki_ingest, "
                "review with wiki_submissions / wiki_review, manage built-in Chinese and English demo data with "
                "wiki_demo_status / wiki_demo_load, and cooperate with Z-AgentHub RAG via wiki_rag_*. "
                "Pass params.lang ('en', 'zh' or 'bilingual') to tools/list for localized tool descriptions.\n\n"
                "ZH: zWiki-LF MCP 服务：用 wiki_list_pages/wiki_get_page/wiki_search 阅读 Wiki，"
                "用 wiki_save_page 维护页面，用 wiki_submit/wiki_ingest 提交外部内容到审核队列，"
                "用 wiki_submissions/wiki_review 审核，用 wiki_demo_status/wiki_demo_load 管理中文与英文演示数据，"
                "用 wiki_rag_* 与 Z-AgentHub RAG 协同；tools/list 可传 params.lang（en / zh / bilingual）切换工具描述语言。"
            ),
        }

    def handle(self, message: Any) -> Optional[Dict[str, Any]]:
        """Handle one JSON-RPC message. Returns None for notifications."""
        if not isinstance(message, dict):
            with self._lock:
                self._counts["errors"] += 1
            return self.rpc_error(None, JSONRPC_INVALID_REQUEST, "request must be a JSON object")
        request_id = message.get("id")
        has_id = "id" in message
        if message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            if has_id:
                with self._lock:
                    self._counts["errors"] += 1
                return self.rpc_error(request_id, JSONRPC_INVALID_REQUEST,
                                      "invalid JSON-RPC 2.0 request: jsonrpc must be '2.0' and method a string")
            return None
        method = str(message.get("method") or "")
        params = message.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            if not has_id:
                return None
            with self._lock:
                self._counts["errors"] += 1
            return self.rpc_error(request_id, JSONRPC_INVALID_PARAMS, "params must be a JSON object")

        with self._lock:
            self._counts["requests"] += 1

        if method.startswith("notifications/"):
            return None

        if method == "initialize":
            return self.rpc_result(request_id, self._initialize_result(params))
        if method == "ping":
            return self.rpc_result(request_id, {})
        if method == "tools/list":
            tl = params.get("lang")
            if not tl and isinstance(params.get("_meta"), dict):
                tl = params["_meta"].get("lang")
            return self.rpc_result(request_id, {"tools": self.tools(tl)})
        if method == "tools/call":
            if not has_id:
                return None
            return self._handle_tools_call(request_id, params)
        if method == "resources/list":
            return self.rpc_result(request_id, {"resources": []})
        if method == "prompts/list":
            return self.rpc_result(request_id, {"prompts": []})
        if not has_id:
            return None
        with self._lock:
            self._counts["errors"] += 1
        return self.rpc_error(request_id, JSONRPC_METHOD_NOT_FOUND,
                              "method not found: %s" % method)

    def _tool_envelope(self, payload: Dict[str, Any], is_error: bool = False) -> Dict[str, Any]:
        text = json.dumps(payload, ensure_ascii=False, allow_nan=False, default=str)
        return {
            "content": [{"type": "text", "text": text}],
            "structuredContent": payload,
            "isError": bool(is_error),
        }

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Execute one tool and return an MCP CallToolResult envelope."""
        tool_name = str(name or "").strip()
        args = arguments if isinstance(arguments, dict) else {}
        if tool_name not in self._handlers:
            with self._lock:
                self._counts["tool_calls"] += 1
                self._counts["errors"] += 1
            return self._tool_envelope(
                {"ok": False, "error": {"code": "UNKNOWN_TOOL",
                                        "message": "unknown tool: %s (call tools/list to discover tools)" % tool_name}},
                is_error=True)
        if not self.allow_writes and tool_name not in READ_ONLY_TOOLS:
            with self._lock:
                self._counts["tool_calls"] += 1
                self._counts["errors"] += 1
            return self._tool_envelope(
                {"ok": False, "error": {"code": "FORBIDDEN",
                                        "message": "mcp.allow_writes=false：当前 MCP 服务只开放只读工具"}},
                is_error=True)
        try:
            data = self._handlers[tool_name](args)
            with self._lock:
                self._counts["tool_calls"] += 1
                by_tool = self._counts["by_tool"]
                by_tool[tool_name] = int(by_tool.get(tool_name) or 0) + 1
            return self._tool_envelope({"ok": True, "data": data})
        except ProtocolError as exc:
            with self._lock:
                self._counts["tool_calls"] += 1
                self._counts["errors"] += 1
            payload: Dict[str, Any] = {"ok": False, "error": {"code": exc.code, "message": exc.message}}
            if exc.detail:
                payload["error"]["detail"] = exc.detail
            return self._tool_envelope(payload, is_error=True)
        except (TypeError, ValueError, KeyError) as exc:
            with self._lock:
                self._counts["tool_calls"] += 1
                self._counts["errors"] += 1
            return self._tool_envelope(
                {"ok": False, "error": {"code": "INVALID_ARGUMENT",
                                        "message": "参数不合法：%s" % exc}},
                is_error=True)
        except Exception as exc:  # noqa: BLE001 - tool errors must stay inside MCP envelope
            with self._lock:
                self._counts["tool_calls"] += 1
                self._counts["errors"] += 1
            return self._tool_envelope(
                {"ok": False, "error": {"code": "INTERNAL",
                                        "message": "%s: %s" % (type(exc).__name__, exc)}},
                is_error=True)

    def _handle_tools_call(self, request_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or not name.strip():
            with self._lock:
                self._counts["errors"] += 1
            return self.rpc_error(request_id, JSONRPC_INVALID_PARAMS,
                                  "tools/call requires a non-empty 'name'")
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            with self._lock:
                self._counts["errors"] += 1
            return self.rpc_error(request_id, JSONRPC_INVALID_PARAMS,
                                  "tools/call 'arguments' must be a JSON object")
        return self.rpc_result(request_id, self.call_tool(name, arguments))

    # ------------------------------------------------------ argument helpers
    @staticmethod
    def _req_str(args: Dict[str, Any], key: str) -> str:
        val = args.get(key)
        if val is None:
            raise ProtocolError("INVALID_ARGUMENT", "%s is required" % key)
        text = str(val).strip()
        if not text:
            raise ProtocolError("INVALID_ARGUMENT", "%s is required" % key)
        return text

    @staticmethod
    def _opt_str(args: Dict[str, Any], key: str, default: str = "") -> str:
        val = args.get(key)
        if val is None:
            return default
        return str(val).strip()

    @staticmethod
    def _opt_int(args: Dict[str, Any], key: str, default: int,
                 minimum: Optional[int] = None, maximum: Optional[int] = None) -> int:
        val = args.get(key)
        if val is None or val == "":
            out = int(default)
        elif isinstance(val, bool):
            raise ProtocolError("INVALID_ARGUMENT", "%s must be an integer" % key)
        else:
            try:
                out = int(val)
            except (TypeError, ValueError) as exc:
                raise ProtocolError("INVALID_ARGUMENT", "%s must be an integer" % key) from exc
        if minimum is not None and out < minimum:
            raise ProtocolError("INVALID_ARGUMENT", "%s must be >= %d" % (key, minimum))
        if maximum is not None and out > maximum:
            out = maximum
        return out

    @staticmethod
    def _opt_float(args: Dict[str, Any], key: str) -> Optional[float]:
        val = args.get(key)
        if val is None or val == "":
            return None
        try:
            return float(val)
        except (TypeError, ValueError) as exc:
            raise ProtocolError("INVALID_ARGUMENT", "%s must be a number" % key) from exc

    @staticmethod
    def _opt_bool(args: Dict[str, Any], key: str, default: bool = False) -> bool:
        val = args.get(key)
        if val is None:
            return default
        if isinstance(val, bool):
            return val
        return str(val).strip().lower() in ("1", "true", "yes", "on", "y")

    # ------------------------------------------------------------ tool impls
    def _tool_status(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "service": cfgmod.SERVICE_NAME,
            "version": __version__,
            "health": self.svc.health(),
            "stats": self.svc.stats(),
            "demo": self.svc.demo_status(),
            "rag": self.svc.rag_status(probe=False),
            "mcp": {
                "server_name": self.server_name,
                "protocol_version": MCP_PROTOCOL_VERSION,
                "tool_count": len(self._tools),
                "token_required": self.token_required,
                "allow_writes": self.allow_writes,
                "calls": self.stats(),
            },
        }

    def _tool_list_pages(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.list_pages(
            category=self._opt_str(args, "category"),
            tag=self._opt_str(args, "tag"),
            limit=self._opt_int(args, "limit", 50, minimum=1, maximum=500),
            offset=self._opt_int(args, "offset", 0, minimum=0),
            sort=self._opt_str(args, "sort", "updated") or "updated",
        )

    def _tool_get_page(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.get_page(self._req_str(args, "slug"),
                                 with_history=self._opt_bool(args, "with_history", False))

    def _tool_search(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.search(self._req_str(args, "q"),
                               limit=self._opt_int(args, "limit", 20, minimum=1, maximum=100))

    def _tool_history(self, args: Dict[str, Any]) -> Dict[str, Any]:
        slug = self._req_str(args, "slug")
        page = self.svc.get_page(slug)
        return {"slug": page["slug"], "title": page["title"], "history": self.svc.history(slug)}

    def _tool_diff(self, args: Dict[str, Any]) -> Dict[str, Any]:
        slug = self._req_str(args, "slug")
        from_rev = args.get("from_rev")
        to_rev = args.get("to_rev")
        return self.svc.diff(
            slug,
            self._opt_int(args, "from_rev", 0, minimum=1) if from_rev not in (None, "") else None,
            self._opt_int(args, "to_rev", 0, minimum=1) if to_rev not in (None, "") else None,
        )

    def _tool_recent(self, args: Dict[str, Any]) -> Dict[str, Any]:
        items = self.svc.recent(limit=self._opt_int(args, "limit", 30, minimum=1, maximum=200),
                                kind=self._opt_str(args, "kind"))
        return {"items": items, "total": len(items)}

    def _tool_submissions(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.list_submissions(
            status=self._opt_str(args, "status", "pending") or "pending",
            limit=self._opt_int(args, "limit", 100, minimum=1, maximum=500),
        )

    def _tool_submission(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.get_submission(self._opt_int(args, "id", 0, minimum=1))

    def _tool_demo_status(self, args: Dict[str, Any]) -> Dict[str, Any]:
        dlang = self._opt_str(args, "lang", "zh-CN") or "zh-CN"
        return self.svc.demo_status(lang="en" if str(dlang).lower().startswith("en") else "zh-CN")

    def _tool_save_page(self, args: Dict[str, Any]) -> Dict[str, Any]:
        title = self._req_str(args, "title")
        if "content" not in args or args.get("content") is None:
            raise ProtocolError("INVALID_ARGUMENT", "content is required")
        return self.svc.save_page(
            title=title,
            content=args.get("content") if isinstance(args.get("content"), str) else str(args.get("content")),
            summary=self._opt_str(args, "summary"),
            author=self._opt_str(args, "author", "mcp-client") or "mcp-client",
            tags=args.get("tags") or "",
            category=self._opt_str(args, "category", "general") or "general",
            comment=self._opt_str(args, "comment", "MCP save") or "MCP save",
            source="mcp",
            slug=self._opt_str(args, "slug"),
            force=self._opt_bool(args, "force", False),
        )

    def _tool_delete_page(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.delete_page(self._req_str(args, "slug"),
                                    actor=self._opt_str(args, "actor", "mcp-client") or "mcp-client",
                                    source="mcp")

    def _tool_revert_page(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.revert_page(self._req_str(args, "slug"),
                                    self._opt_int(args, "rev", 0, minimum=1),
                                    actor=self._opt_str(args, "actor", "mcp-client") or "mcp-client",
                                    source="mcp")

    def _tool_submit(self, args: Dict[str, Any]) -> Dict[str, Any]:
        title = self._req_str(args, "title")
        if "content" not in args or args.get("content") is None:
            raise ProtocolError("INVALID_ARGUMENT", "content is required")
        return self.svc.submit(
            title=title,
            content=args.get("content") if isinstance(args.get("content"), str) else str(args.get("content")),
            source=self._opt_str(args, "source", "mcp-client") or "mcp-client",
            author=self._opt_str(args, "author", "mcp-client") or "mcp-client",
            summary=self._opt_str(args, "summary"),
            category=self._opt_str(args, "category", "general") or "general",
            tags=args.get("tags") or "",
            url=self._opt_str(args, "url"),
            dedupe_key=self._opt_str(args, "dedupe_key"),
            target_slug=self._opt_str(args, "target_slug"),
            attach_mode=self._opt_str(args, "attach_mode", "auto") or "auto",
        )

    def _tool_ingest(self, args: Dict[str, Any]) -> Dict[str, Any]:
        items = args.get("items")
        if not isinstance(items, list):
            raise ProtocolError("INVALID_ARGUMENT", "items must be a list")
        return self.svc.ingest(
            items,
            source=self._opt_str(args, "source", "mcp-client") or "mcp-client",
            author=self._opt_str(args, "author", "mcp-client") or "mcp-client",
            default_category=self._opt_str(args, "category", "general") or "general",
            default_tags=args.get("tags") or "",
        )

    def _tool_review(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.review(
            self._opt_int(args, "id", 0, minimum=1),
            self._req_str(args, "action"),
            reviewer=self._opt_str(args, "reviewer", "mcp-reviewer") or "mcp-reviewer",
            note=self._opt_str(args, "note"),
        )

    def _tool_demo_load(self, args: Dict[str, Any]) -> Dict[str, Any]:
        action = (self._opt_str(args, "action", "load") or "load").lower()
        if action not in ("load", "append", "add", "reset", "use", "replace"):
            raise ProtocolError("INVALID_ARGUMENT", "action must be load or reset")
        dlang = self._opt_str(args, "lang", "zh-CN") or "zh-CN"
        return self.svc.load_demo(reset=action in ("reset", "use", "replace"),
                                  actor=self._opt_str(args, "actor", "mcp-demo") or "mcp-demo",
                                  lang="en" if str(dlang).lower().startswith("en") else "zh-CN")

    def _tool_import_web(self, args: Dict[str, Any]) -> Dict[str, Any]:
        url = self._req_str(args, "url")
        include_links = self._opt_bool(args, "include_links", False)
        depth = self._opt_int(args, "depth", 1 if include_links else 0, 0, 3)
        return self.svc.webimport.import_url(
            url,
            title=self._opt_str(args, "title", ""),
            depth=depth, include_links=include_links,
            max_pages=self._opt_int(args, "max_pages", 12, 1, 30),
            category=self._opt_str(args, "category", "web") or "web",
            tags=args.get("tags") or "",
            author=self._opt_str(args, "author", "zWiki WebImport") or "zWiki WebImport",
            review=self._opt_bool(args, "review", False),
            html=self._opt_str(args, "html", ""),
            timeout_s=float(self._opt_int(args, "timeout_s", 20, 3, 90)),
            max_asset_mb=float(self._opt_int(args, "max_asset_mb", 80, 1, 1024)),
        )

    def _tool_import_capabilities(self, args: Dict[str, Any]) -> Dict[str, Any]:
        caps = dict(self.svc.docs.capabilities())
        caps["stats"] = self.svc.docs.stats()
        return caps

    def _tool_import_docs(self, args: Dict[str, Any]) -> Dict[str, Any]:
        roots_raw = args.get("roots")
        if roots_raw is None:
            roots_raw = args.get("paths")
        if roots_raw is None:
            roots_raw = args.get("root")
        if isinstance(roots_raw, str):
            roots = [x.strip() for x in roots_raw.replace(";", "\n").splitlines() if x.strip()]
        elif isinstance(roots_raw, list):
            roots = [str(x).strip() for x in roots_raw if str(x).strip()]
        else:
            roots = []
        groups = args.get("groups")
        if isinstance(groups, str):
            groups = [x.strip() for x in groups.replace(";", ",").split(",") if x.strip()]
        exts = args.get("exts") or args.get("include_exts") or groups or None
        if isinstance(exts, str):
            exts = [x.strip() for x in exts.replace(";", ",").split(",") if x.strip()]
        mode = (self._opt_str(args, "mode", "publish") or "publish").lower()
        try:
            max_mb = float(args.get("max_file_mb") if args.get("max_file_mb") is not None else 64)
        except (TypeError, ValueError):
            max_mb = 64.0
        max_mb = max(0.1, min(max_mb, 2048.0))
        job = self.svc.docs.create_job(
            roots=roots, mode=mode,
            category=self._opt_str(args, "category", "auto") or "auto",
            tags=args.get("tags") or "",
            include_exts=exts,
            recursive=self._opt_bool(args, "recursive", True),
            max_files=self._opt_int(args, "max_files", 2000, 1, 100000),
            max_file_mb=max_mb,
            author=self._opt_str(args, "author", "mcp-doc-import") or "mcp-doc-import",
        )
        wait = float(args.get("wait_seconds") or 0)
        if wait > 0:
            job = self.svc.docs.wait_job(int(job["id"]), timeout=min(wait, 600.0))
        return job

    def _tool_import_job(self, args: Dict[str, Any]) -> Dict[str, Any]:
        raw = args.get("job_id")
        try:
            jid = int(raw)
        except (TypeError, ValueError):
            jid = 0
        if jid <= 0:
            raise ProtocolError("INVALID_ARGUMENT", "job_id is required")
        job = self.svc.docs.get_job(jid)
        wait = float(args.get("wait_seconds") or 0)
        if wait > 0 and job.get("status") in ("queued", "running"):
            job = self.svc.docs.wait_job(jid, timeout=min(wait, 600.0))
        return job

    def _tool_rag_status(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.rag_status(probe=self._opt_bool(args, "probe", True))

    def _tool_rag_sync(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.rag_sync(
            slug=self._opt_str(args, "slug"),
            full=self._opt_bool(args, "full", False),
            category=self._opt_str(args, "category"),
            max_pages=self._opt_int(args, "max_pages", 2000, minimum=1, maximum=2000),
            actor=self._opt_str(args, "actor", "mcp-client") or "mcp-client",
        )

    def _tool_rag_search(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.rag_search(
            self._req_str(args, "query"),
            top_k=self._opt_int(args, "top_k", 5, minimum=1, maximum=50),
            alpha=self._opt_float(args, "alpha"),
            hybrid=self._opt_bool(args, "hybrid", False) if args.get("hybrid") is not None else None,
        )

    def _tool_rag_ask(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.rag_ask(
            self._req_str(args, "question"),
            top_k=self._opt_int(args, "top_k", 5, minimum=1, maximum=50),
        )

    # ---------------------------------------------------- media & file library
    def _tool_library_capabilities(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        caps = dict(self.svc.library.capabilities())
        caps["stats"] = self.svc.library.stats()
        return caps

    def _tool_library_list(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self.svc.library.list_items(
            q=self._opt_str(args, "q"),
            kind=self._opt_str(args, "kind"),
            category=self._opt_str(args, "category"),
            tag=self._opt_str(args, "tag"),
            page_slug=self._opt_str(args, "page_slug"),
            sort=self._opt_str(args, "sort", "newest") or "newest",
            limit=self._opt_int(args, "limit", 20, minimum=1, maximum=500),
            offset=self._opt_int(args, "offset", 0, minimum=0),
        )

    def _tool_library_get(self, args: Dict[str, Any]) -> Dict[str, Any]:
        ref = self._opt_str(args, "id") or self._opt_str(args, "sha256")
        if not ref:
            raise ProtocolError("INVALID_ARGUMENT", "id is required")
        return self.svc.library.get_item(ref)

    def _tool_library_submit(self, args: Dict[str, Any]) -> Dict[str, Any]:
        raw = args.get("paths")
        if raw is None:
            raw = args.get("path")
        if isinstance(raw, str):
            paths = [x.strip() for x in raw.replace(";", "\n").splitlines() if x.strip()]
        elif isinstance(raw, list):
            paths = [str(x).strip() for x in raw if str(x).strip()]
        else:
            paths = []
        if not paths:
            raise ProtocolError("INVALID_ARGUMENT", "paths is required")
        return self.svc.library.submit_paths(
            paths, mode=self._opt_str(args, "mode", "archive") or "archive",
            title=self._opt_str(args, "title"), summary=self._opt_str(args, "summary"),
            tags=args.get("tags") or "", category=self._opt_str(args, "category", "auto") or "auto",
            author=self._opt_str(args, "author", "mcp-library") or "mcp-library",
            source="mcp", recursive=self._opt_bool(args, "recursive", True),
            max_files=self._opt_int(args, "max_files", 0, minimum=0, maximum=2000) or None,
            wait_seconds=float(self._opt_float(args, "wait_seconds") or 0.0),
        )

    def _tool_library_split(self, args: Dict[str, Any]) -> Dict[str, Any]:
        ref = self._opt_str(args, "id") or self._opt_str(args, "sha256")
        if not ref:
            raise ProtocolError("INVALID_ARGUMENT", "id is required")
        return self.svc.library.split_existing(
            ref, author=self._opt_str(args, "author", "mcp-library") or "mcp-library",
            category=self._opt_str(args, "category", "auto") or "auto",
            tags=args.get("tags") or "", title=self._opt_str(args, "title"),
            summary=self._opt_str(args, "summary"),
        )


def stdio_main(core: WikiMCPCore, stdin: Any = None, stdout: Any = None, stderr: Any = None) -> int:
    """Line-delimited JSON-RPC loop for ``wiki_mcp.py --stdio``."""
    import sys

    inp = stdin or sys.stdin
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    for raw in inp:
        line = raw.lstrip("\ufeff").strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except Exception as exc:  # noqa: BLE001
            response: Optional[Dict[str, Any]] = WikiMCPCore.rpc_error(
                None, JSONRPC_PARSE_ERROR, "parse error: %s" % exc)
        else:
            try:
                response = core.handle(message)
            except Exception as exc:  # noqa: BLE001
                response = WikiMCPCore.rpc_error(
                    None, JSONRPC_INTERNAL_ERROR, "internal error: %s: %s" % (type(exc).__name__, exc))
        if response is None:
            continue
        out.write(json.dumps(response, ensure_ascii=False, allow_nan=False) + "\n")
        out.flush()
    try:
        err.write("[zwiki-mcp] stdio EOF, bye\n")
        err.flush()
    except Exception:  # noqa: BLE001
        pass
    return 0