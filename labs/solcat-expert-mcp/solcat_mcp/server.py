#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOLCAT Expert MCP Server — 零依赖产生式推理引擎 MCP 服务端
==========================================================
遵循 Model Context Protocol (JSON-RPC 2.0 over stdio)，零第三方运行时依赖，
将 SOLCAT 确定性正向/反向链推理、MYCIN 确定性因子合成与 7 项知识库静态形式化审计
直接暴露给 Claude Code / Cursor / Antigravity 等 AI Agent，消除大模型在严格规则与数值置信度计算上的幻觉。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import (
    ConflictStrategy,
    Fact,
    InferenceEngine,
    KnowledgeBase,
)
from .kb_audit import audit_kb, format_report

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "solcat-expert-mcp", "version": "1.0.0"}

EGG_BANNER = r"""
  ____   ___  _     ____    _  _____   __  __  ____ ____
 / ___| / _ \| |   / ___|  / \|_   _| |  \/  |/ ___|  _ \
 \___ \| | | | |  | |     / _ \ | |   | |\/| | |   | |_) |
  ___) | |_| | |__| |___ / ___ \| |   | |  | | |___|  __/
 |____/ \___/|_____\____/_/   \_\_|   |_|  |_|\____|_|
   SOLCAT EXPERT MCP SERVER v1.0 · Zero-Hallucination Symbolic Reasoning
   "让大模型负责理解语言，让推理机负责严密演绎。"
"""

KBS_DIR = Path(__file__).resolve().parent / "kbs"


def _builtin_kb_paths(extra_dir: Optional[str] = None) -> Dict[str, Path]:
    found: Dict[str, Path] = {}
    if KBS_DIR.is_dir():
        for p in sorted(KBS_DIR.glob("*.json")):
            found[p.stem] = p
    if extra_dir:
        ed = Path(extra_dir)
        if ed.is_file() and ed.suffix == ".json":
            found[ed.stem] = ed
        elif ed.is_dir():
            for p in sorted(ed.glob("*.json")):
                found[p.stem] = p
            # Support solcat-expert-matrix layout: experts/<slug>/kb.json (or root/experts/<slug>/kb.json)
            for p in sorted(ed.glob("*/kb.json")):
                found.setdefault(p.parent.name, p)
            experts_sub = ed / "experts"
            if experts_sub.is_dir():
                for p in sorted(experts_sub.glob("*/kb.json")):
                    found.setdefault(p.parent.name, p)
    return found


def _resolve_kb(kb_id_or_path: Optional[str] = None, kb_json: Optional[Dict[str, Any]] = None) -> tuple[KnowledgeBase, Dict[str, Any]]:
    if kb_json is not None:
        raw_str = json.dumps(kb_json, ensure_ascii=False)
        return KnowledgeBase.from_json(raw_str), kb_json

    if not kb_id_or_path:
        kb_id_or_path = "computer_diagnosis"

    candidate = Path(kb_id_or_path)
    if candidate.is_file():
        raw_text = candidate.read_text(encoding="utf-8")
        return KnowledgeBase.from_json(raw_text), json.loads(raw_text)

    builtins = _builtin_kb_paths(os.environ.get("SOLCAT_KB_DIR"))
    if kb_id_or_path in builtins:
        raw_text = builtins[kb_id_or_path].read_text(encoding="utf-8")
        return KnowledgeBase.from_json(raw_text), json.loads(raw_text)

    raise ValueError(f"未找到知识库 '{kb_id_or_path}'。可用内置库: {sorted(builtins.keys())}")


TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "name": "list_knowledge_bases",
        "description": "列出可用的 SOLCAT 产生式知识库及其规则数、输入事实键与支持的操作符。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kb_dir": {
                    "type": "string",
                    "description": "可选：额外扫描的外部 kb.json 目录或文件路径",
                }
            },
        },
    },
    {
        "name": "forward_infer",
        "description": "在指定 SOLCAT 知识库上执行确定性正向链推理与 MYCIN 置信度合成，返回结论、建议及逐步触发轨迹。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kb": {
                    "type": "string",
                    "description": "内置知识库 ID（如 computer_diagnosis / devops_triage）或本地 kb.json 路径",
                },
                "kb_json": {
                    "type": "object",
                    "description": "可选：直接传入内联的 kb.json 对象（优先于 kb 参数）",
                },
                "facts": {
                    "type": "object",
                    "description": "观测事实键值对，如 {\"网络连接\": \"已连接\", \"能ping通IP\": \"是\", \"能打开网页\": \"否\"}；值也可为 {\"value\": ..., \"cf\": 0.9}",
                },
                "strategy": {
                    "type": "string",
                    "enum": ["priority", "specificity", "recency"],
                    "description": "冲突消解策略（默认 priority）",
                },
            },
            "required": ["facts"],
        },
    },
    {
        "name": "backward_prove",
        "description": "执行目标驱动的反向链 DFS 推理（带循环检测），验证给定事实能否证明目标结论键。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kb": {"type": "string", "description": "内置知识库 ID 或本地 kb.json 路径"},
                "kb_json": {"type": "object", "description": "可选：内联 kb.json 对象"},
                "goal_key": {"type": "string", "description": "待证明的目标事实/结论键，如 '故障原因' 或 '诊断'"},
                "facts": {"type": "object", "description": "已知初始事实键值对"},
            },
            "required": ["goal_key", "facts"],
        },
    },
    {
        "name": "explain_conclusion",
        "description": "执行推理并针对某个特定结论键或规则 ID 输出完整因果解释（why / how）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kb": {"type": "string"},
                "kb_json": {"type": "object"},
                "facts": {"type": "object", "description": "观测事实键值对"},
                "why_key": {"type": "string", "description": "可选：查询为什么得出该事实键"},
                "how_rule_id": {"type": "string", "description": "可选：查询某条规则 ID 的触发详情"},
            },
            "required": ["facts"],
        },
    },
    {
        "name": "audit_knowledge_base",
        "description": "对知识库执行 7 项形式化静态一致性审计（循环依赖环、矛盾死规则、CF 越界、同优先级歧义等）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kb": {"type": "string", "description": "内置知识库 ID 或本地 kb.json 路径"},
                "kb_json": {"type": "object", "description": "可选：内联 kb.json 对象"},
                "format": {
                    "type": "string",
                    "enum": ["json", "markdown", "mermaid", "text"],
                    "description": "审计报告输出格式（默认 json）",
                },
            },
        },
    },
]


def _parse_input_facts(facts_dict: Dict[str, Any]) -> List[Fact]:
    out: List[Fact] = []
    for k, raw in (facts_dict or {}).items():
        if isinstance(raw, dict) and "value" in raw:
            out.append(Fact(str(k), raw["value"], cf=float(raw.get("cf", 1.0))))
        else:
            out.append(Fact(str(k), raw, cf=1.0))
    return out


def call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    args = arguments or {}

    if name == "list_knowledge_bases":
        paths = _builtin_kb_paths(args.get("kb_dir") or os.environ.get("SOLCAT_KB_DIR"))
        items = []
        for kid, p in paths.items():
            data = json.loads(p.read_text(encoding="utf-8"))
            rules = data.get("rules", [])
            cond_keys = sorted({c.get("key") for r in rules for c in (r.get("conditions") or []) if c.get("key")})
            act_keys = sorted({a.get("key") for r in rules for a in (r.get("actions") or []) if a.get("key")})
            items.append({
                "id": kid,
                "name": data.get("name", kid),
                "description": data.get("description", ""),
                "rule_count": len(rules),
                "input_fact_keys": cond_keys,
                "output_keys": act_keys,
                "path": str(p),
            })
        return {"knowledge_bases": items}

    if name == "forward_infer":
        kb, _ = _resolve_kb(args.get("kb"), args.get("kb_json"))
        strat_name = str(args.get("strategy", "priority")).lower()
        strat_map = {
            "priority": ConflictStrategy.PRIORITY,
            "specificity": ConflictStrategy.SPECIFICITY,
            "recency": ConflictStrategy.RECENCY,
        }
        eng = InferenceEngine(kb, strategy=strat_map.get(strat_name, ConflictStrategy.PRIORITY))
        input_facts = _parse_input_facts(args.get("facts") or {})
        input_keys = {f.key for f in input_facts}
        wm = eng.forward(input_facts)

        conclusions = []
        recommendations = []
        for k, fact in wm.items():
            if k in input_keys and fact.source == "user":
                continue
            entry = {"key": k, "value": fact.value, "cf": round(fact.cf, 4), "source": fact.source}
            if k.startswith("建议"):
                recommendations.append(entry)
            else:
                conclusions.append(entry)
        conclusions.sort(key=lambda x: -abs(x["cf"]))
        recommendations.sort(key=lambda x: -abs(x["cf"]))

        return {
            "kb_name": kb.name,
            "strategy": strat_name,
            "conclusions": conclusions,
            "recommendations": recommendations,
            "trace": eng.get_explanation().timeline(),
        }

    if name == "backward_prove":
        kb, _ = _resolve_kb(args.get("kb"), args.get("kb_json"))
        eng = InferenceEngine(kb)
        goal_key = str(args["goal_key"])
        ok, cf = eng.backward(goal_key, facts=_parse_input_facts(args.get("facts") or {}))
        return {
            "kb_name": kb.name,
            "goal_key": goal_key,
            "proved": bool(ok),
            "cf": round(float(cf), 4),
            "trace": eng.get_explanation().timeline(),
        }

    if name == "explain_conclusion":
        kb, _ = _resolve_kb(args.get("kb"), args.get("kb_json"))
        eng = InferenceEngine(kb)
        eng.forward(_parse_input_facts(args.get("facts") or {}))
        exp = eng.get_explanation()
        res: Dict[str, Any] = {"kb_name": kb.name, "timeline": exp.timeline()}
        if args.get("why_key"):
            res["why"] = exp.why(str(args["why_key"]))
        if args.get("how_rule_id"):
            res["how"] = exp.how(str(args["how_rule_id"]))
        return res

    if name == "audit_knowledge_base":
        _, raw_data = _resolve_kb(args.get("kb"), args.get("kb_json"))
        rep = audit_kb(raw_data)
        fmt = str(args.get("format", "json"))
        text = format_report(rep, raw_data, fmt=fmt)
        return json.loads(text) if fmt == "json" else {"format": fmt, "report": text, "passed": rep.passed}

    raise KeyError(f"未知的工具名称: {name}")


def handle_rpc_message(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """处理单条 JSON-RPC 2.0 消息；通知类消息（无 id）返回 None。"""
    method = msg.get("method", "")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if msg_id is None:
        return None

    if method == "initialize":
        client_proto = params.get("protocolVersion") or PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": client_proto,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS_SCHEMA}}

    if method == "tools/call":
        tname = params.get("name", "")
        targs = params.get("arguments") or {}
        try:
            payload = call_tool(tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except KeyError as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32602, "message": str(exc)},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": f"推理或审计异常: {exc}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio() -> int:
    """运行标准 MCP stdio 循环（同时兼容按行分隔 JSON-RPC 与 Content-Length 帧头）。"""
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer

    while True:
        first_line = stdin.readline()
        if not first_line:
            break
        stripped = first_line.strip()
        if not stripped:
            continue

        use_content_length = False
        if stripped.lower().startswith(b"content-length:"):
            use_content_length = True
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stdin.readline()
                if not hdr or hdr.strip() == b"":
                    break
            raw_body = stdin.read(length)
        else:
            raw_body = stripped

        try:
            req = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            out_bytes = json.dumps(err_resp, ensure_ascii=False).encode("utf-8")
            stdout.write(out_bytes + b"\n")
            stdout.flush()
            continue

        resp = handle_rpc_message(req)
        if resp is not None:
            out_bytes = json.dumps(resp, ensure_ascii=False).encode("utf-8")
            if use_content_length:
                header = f"Content-Length: {len(out_bytes)}\r\n\r\n".encode("ascii")
                stdout.write(header + out_bytes)
            else:
                stdout.write(out_bytes + b"\n")
            stdout.flush()

    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOLCAT Expert MCP Server (stdio JSON-RPC 2.0)")
    parser.add_argument("--kb-dir", help="附加扫描的知识库目录路径")
    parser.add_argument("--list-tools", action="store_true", help="打印全部 MCP 工具定义并退出")
    parser.add_argument("--easter", action="store_true", help="显示 SOLCAT 隐藏署名")
    args = parser.parse_args(argv)

    if args.easter:
        print(EGG_BANNER)
        return 0

    if args.kb_dir:
        os.environ["SOLCAT_KB_DIR"] = args.kb_dir

    if args.list_tools:
        print(json.dumps(TOOLS_SCHEMA, ensure_ascii=False, indent=2))
        return 0

    return serve_stdio()


if __name__ == "__main__":
    sys.exit(main())
