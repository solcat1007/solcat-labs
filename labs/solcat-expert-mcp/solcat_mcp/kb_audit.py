#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOLCAT KB Audit — 产生式知识库静态一致性审计器
==============================================
零依赖静态分析 SOLCAT 专家系统知识库 (kb.json)，执行 7 项形式化一致性检查：
  1. DUP_RULE_ID            重复规则 ID
  2. EMPTY_RULE             空前提或空动作规则
  3. CF_OUT_OF_RANGE        规则或动作 CF 越界 / 零强度失效
  4. CONTRADICTORY_PREMISE  单条规则内部条件自相矛盾（永不可触发死规则）
  5. RULE_CYCLE             规则-事实依赖有向图存在循环推导环
  6. SHADOWED_RULE          完全同前提的重复断言或同优先级歧义冲突
  7. UNCONSUMED_FACT        非终端中间结论未被任何下游规则消费

支持输出格式：text / json / markdown / mermaid
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

EGG_BANNER = r"""
  ____   ___  _     ____    _  _____   _  _____
 / ___| / _ \| |   / ___|  / \|_   _| | |/ / __ )
 \___ \| | | | |  | |     / _ \ | |   | ' /|  _ \
  ___) | |_| | |__| |___ / ___ \| |   | . \| |_) |
 |____/ \___/|_____\____/_/   \_\_|   |_|\_\____/
   SOLCAT KB AUDIT v1.0 · 产生式规则静态验证器
   "未经校验的知识库，只是猜想的堆砌。"
"""

TERMINAL_PREFIXES = (
    "建议", "故障原因", "诊断", "结论", "推荐", "风险", "方案", "定性", "评估", "步骤", "提示", "等级"
)


@dataclass
class Finding:
    severity: str       # "ERROR" | "WARN" | "INFO"
    code: str
    rule_id: str
    message: str


@dataclass
class AuditReport:
    kb_name: str
    rule_count: int
    input_facts: List[str]
    derived_facts: List[str]
    max_chain_depth: int
    avg_cf: float
    findings: List[Finding]

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "ERROR")

    @property
    def warn_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "WARN")

    @property
    def passed(self) -> bool:
        return self.error_count == 0


def _is_terminal_key(key: str, action_type: str = "assert") -> bool:
    if action_type == "recommend":
        return True
    return any(key.startswith(p) or (":" in key) for p in TERMINAL_PREFIXES)


def _check_contradictory_conditions(conditions: List[Dict[str, Any]]) -> Optional[str]:
    """检测同一条规则内部是否存在明显互斥的前提条件。"""
    eq_vals: Dict[str, Set[str]] = defaultdict(set)
    neq_vals: Dict[str, Set[str]] = defaultdict(set)
    lower_bounds: Dict[str, List[Tuple[float, bool]]] = defaultdict(list)  # (val, strict)
    upper_bounds: Dict[str, List[Tuple[float, bool]]] = defaultdict(list)

    for c in conditions:
        key = str(c.get("key", "")).strip()
        op = str(c.get("op", "==")).strip()
        neg = bool(c.get("negate", False))
        val = c.get("value")
        if not key:
            continue

        eff_op = op
        if neg:
            invert = {"==": "!=", "!=": "==", ">": "<=", ">=": "<", "<": ">=", "<=": ">"}
            eff_op = invert.get(op, f"!{op}")

        sval = json.dumps(val, ensure_ascii=False, sort_keys=True)
        if eff_op == "==":
            eq_vals[key].add(sval)
        elif eff_op == "!=":
            neq_vals[key].add(sval)

        if isinstance(val, (int, float)) and not isinstance(val, bool):
            fval = float(val)
            if eff_op == ">":
                lower_bounds[key].append((fval, True))
            elif eff_op == ">=":
                lower_bounds[key].append((fval, False))
            elif eff_op == "<":
                upper_bounds[key].append((fval, True))
            elif eff_op == "<=":
                upper_bounds[key].append((fval, False))
            elif eff_op == "==":
                lower_bounds[key].append((fval, False))
                upper_bounds[key].append((fval, False))

    for key, vals in eq_vals.items():
        if len(vals) > 1:
            return f"事实键 '{key}' 同时要求等于多个互斥值: {sorted(vals)}"
        only = next(iter(vals))
        if only in neq_vals.get(key, set()):
            return f"事实键 '{key}' 同时要求 == {only} 且 != {only}"

    for key in set(lower_bounds.keys()) & set(upper_bounds.keys()):
        max_lo, lo_strict = max(lower_bounds[key], key=lambda x: (x[0], x[1]))
        min_hi, hi_strict = min(upper_bounds[key], key=lambda x: (x[0], not x[1]))
        if max_lo > min_hi or (max_lo == min_hi and (lo_strict or hi_strict)):
            return f"事实键 '{key}' 数值区间为空集（下界 {max_lo} 与上界 {min_hi} 互斥）"

    return None


def audit_kb(data: Dict[str, Any]) -> AuditReport:
    kb_name = str(data.get("name", "未命名知识库"))
    rules = data.get("rules", [])
    if not isinstance(rules, list):
        raise ValueError("知识库 JSON 格式错误：'rules' 必须为数组")

    findings: List[Finding] = []
    seen_ids: Set[str] = set()
    cond_keys_all: Set[str] = set()
    act_keys_all: Set[str] = set()
    non_terminal_produced: Dict[str, List[str]] = defaultdict(list)

    # Rule dependency graph: producers_of[fact_key] -> [rule_id], consumers_of[fact_key] -> [rule_id]
    producers_of: Dict[str, List[str]] = defaultdict(list)
    rule_cond_keys: Dict[str, Set[str]] = {}
    premise_signatures: Dict[Tuple[Tuple[str, str, str, bool], ...], List[Dict[str, Any]]] = defaultdict(list)

    cfs: List[float] = []

    for idx, r in enumerate(rules):
        rid = str(r.get("id", f"#idx-{idx}")).strip() or f"#idx-{idx}"
        conds = r.get("conditions") or []
        acts = r.get("actions") or []
        cf = r.get("cf", 1.0)
        enabled = r.get("enabled", True)

        if rid in seen_ids:
            findings.append(Finding("ERROR", "DUP_RULE_ID", rid, f"重复的规则 ID '{rid}'"))
        seen_ids.add(rid)

        if not enabled:
            findings.append(Finding("INFO", "DISABLED_RULE", rid, "规则处于禁用状态 (enabled=false)"))

        if not conds or not acts:
            findings.append(Finding("ERROR", "EMPTY_RULE", rid, "规则缺少前提条件 (conditions) 或结论动作 (actions)"))

        try:
            cf_val = float(cf)
            cfs.append(cf_val)
            if not (-1.0 <= cf_val <= 1.0):
                findings.append(Finding("ERROR", "CF_OUT_OF_RANGE", rid, f"规则 CF={cf_val} 超出合法区间 [-1.0, 1.0]"))
            elif abs(cf_val) < 1e-9:
                findings.append(Finding("WARN", "ZERO_CF_RULE", rid, "规则 CF=0，触发后不会产生任何有效置信度"))
        except (TypeError, ValueError):
            findings.append(Finding("ERROR", "CF_OUT_OF_RANGE", rid, f"规则 CF='{cf}' 不是合法数值"))

        for a in acts:
            acf = a.get("cf", 1.0)
            try:
                acf_val = float(acf)
                if not (-1.0 <= acf_val <= 1.0):
                    findings.append(Finding("ERROR", "CF_OUT_OF_RANGE", rid, f"动作 '{a.get('key')}' 的 CF={acf_val} 超出 [-1.0, 1.0]"))
            except (TypeError, ValueError):
                findings.append(Finding("ERROR", "CF_OUT_OF_RANGE", rid, f"动作 CF='{acf}' 不是合法数值"))

        contra = _check_contradictory_conditions(conds)
        if contra:
            findings.append(Finding("ERROR", "CONTRADICTORY_PREMISE", rid, f"永真死规则（前提自相矛盾）：{contra}"))

        r_ckeys: Set[str] = set()
        sig_items = []
        for c in conds:
            k = str(c.get("key", "")).strip()
            if k:
                cond_keys_all.add(k)
                r_ckeys.add(k)
                sig_items.append((
                    k,
                    str(c.get("op", "==")),
                    json.dumps(c.get("value"), ensure_ascii=False, sort_keys=True),
                    bool(c.get("negate", False)),
                ))
        rule_cond_keys[rid] = r_ckeys
        if sig_items:
            premise_signatures[tuple(sorted(set(sig_items)))].append(r)

        for a in acts:
            ak = str(a.get("key", "")).strip()
            atype = str(a.get("action_type", "assert")).strip()
            if ak:
                act_keys_all.add(ak)
                producers_of[ak].append(rid)
                if not _is_terminal_key(ak, atype):
                    non_terminal_produced[ak].append(rid)

    # 5. Shadowed / duplicate premise detection (ignore auxiliary bucket keys like 分级 / recommend)
    def _primary_actions(rule_obj: Dict[str, Any]) -> Set[Tuple[str, str]]:
        out: Set[Tuple[str, str]] = set()
        for a in (rule_obj.get("actions") or []):
            ak = str(a.get("key", "")).strip()
            at = str(a.get("action_type", "assert")).strip()
            if not ak or at == "recommend" or ak in ("分级", "彩蛋") or ak.startswith("建议"):
                continue
            out.add((ak, json.dumps(a.get("value"), ensure_ascii=False, sort_keys=True)))
        return out

    for sig, group in premise_signatures.items():
        if len(group) < 2:
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                r1, r2 = group[i], group[j]
                id1, id2 = str(r1.get("id")), str(r2.get("id"))
                a1 = _primary_actions(r1)
                a2 = _primary_actions(r2)
                if a1 & a2:
                    findings.append(Finding("WARN", "SHADOWED_RULE", f"{id1},{id2}", f"规则 {id1} 与 {id2} 前提完全相同且重复断言相同结论"))
                elif r1.get("priority", 0) == r2.get("priority", 0):
                    k1 = {k for k, _ in a1}
                    k2 = {k for k, _ in a2}
                    if k1 & k2:
                        findings.append(Finding("WARN", "SHADOWED_RULE", f"{id1},{id2}", f"规则 {id1} 与 {id2} 前提相同、优先级相同，但对 {sorted(k1 & k2)} 给出不同结论"))

    # 6. Build Rule -> Rule adjacency & detect cycles + max chain depth
    adj: Dict[str, Set[str]] = defaultdict(set)
    all_rids = [str(r.get("id", f"#idx-{i}")) for i, r in enumerate(rules)]
    for rid, ckeys in rule_cond_keys.items():
        for ck in ckeys:
            for prod_rid in producers_of.get(ck, []):
                adj[prod_rid].add(rid)  # prod_rid must fire before rid

    # Cycle detection (3-color DFS)
    WHITE, GRAY, BLACK = 0, 1, 2
    color: Dict[str, int] = {rid: WHITE for rid in all_rids}
    stack: List[str] = []
    reported_cycles: Set[Tuple[str, ...]] = set()

    def dfs(u: str) -> None:
        color[u] = GRAY
        stack.append(u)
        for v in sorted(adj.get(u, ())):
            if color.get(v, WHITE) == GRAY:
                idx = stack.index(v)
                cyc = stack[idx:] + [v]
                canon = tuple(cyc)
                if canon not in reported_cycles:
                    reported_cycles.add(canon)
                    findings.append(Finding("ERROR", "RULE_CYCLE", v, "检测到规则循环依赖环: " + " -> ".join(cyc)))
            elif color.get(v, WHITE) == WHITE:
                dfs(v)
        stack.pop()
        color[u] = BLACK

    for rid in all_rids:
        if color[rid] == WHITE:
            dfs(rid)

    # Longest DAG chain depth (memoized on acyclic edges)
    memo_depth: Dict[str, int] = {}
    visiting: Set[str] = set()

    def depth(u: str) -> int:
        if u in memo_depth:
            return memo_depth[u]
        if u in visiting:
            return 0
        visiting.add(u)
        best = 1
        for v in adj.get(u, ()):
            best = max(best, 1 + depth(v))
        visiting.remove(u)
        memo_depth[u] = best
        return best

    max_depth = max((depth(rid) for rid in all_rids), default=0)

    # 7. Unconsumed non-terminal facts
    for fk, rids in sorted(non_terminal_produced.items()):
        if fk not in cond_keys_all:
            findings.append(Finding(
                "INFO",
                "UNCONSUMED_FACT",
                ",".join(rids),
                f"中间事实 '{fk}' 由规则 {rids} 产生，但未被任何下游规则引用"
            ))

    input_facts = sorted(cond_keys_all - act_keys_all)
    derived_facts = sorted(act_keys_all)
    avg_cf = round(sum(cfs) / len(cfs), 4) if cfs else 0.0

    return AuditReport(
        kb_name=kb_name,
        rule_count=len(rules),
        input_facts=input_facts,
        derived_facts=derived_facts,
        max_chain_depth=max_depth,
        avg_cf=avg_cf,
        findings=findings,
    )


def to_mermaid(data: Dict[str, Any]) -> str:
    lines = ["flowchart LR"]
    rules = data.get("rules", [])
    node_ids: Dict[str, str] = {}

    def nid(prefix: str, label: str) -> str:
        key = f"{prefix}:{label}"
        if key not in node_ids:
            safe = f"N{len(node_ids) + 1}"
            clean = label.replace('"', "'")
            if prefix == "R":
                lines.append(f'  {safe}[["{clean}"]]')
            else:
                lines.append(f'  {safe}("{clean}")')
            node_ids[key] = safe
        return node_ids[key]

    for i, r in enumerate(rules):
        rid = str(r.get("id", f"R{i+1}"))
        r_node = nid("R", f"{rid} (CF={r.get('cf', 1.0)})")
        for c in {str(x.get("key", "")) for x in (r.get("conditions") or []) if x.get("key")}:
            f_node = nid("F", c)
            lines.append(f"  {f_node} --> {r_node}")
        for a in {str(x.get("key", "")) for x in (r.get("actions") or []) if x.get("key")}:
            f_node = nid("F", a)
            lines.append(f"  {r_node} --> {f_node}")
    return "\n".join(lines)


def format_report(report: AuditReport, data: Dict[str, Any], fmt: str = "text") -> str:
    if fmt == "json":
        payload = asdict(report)
        payload["passed"] = report.passed
        payload["error_count"] = report.error_count
        payload["warn_count"] = report.warn_count
        return json.dumps(payload, ensure_ascii=False, indent=2)

    if fmt == "mermaid":
        return to_mermaid(data)

    if fmt == "markdown":
        status = "PASS" if report.passed else "FAIL"
        out = [
            f"## 知识库审计报告：{report.kb_name} (`{status}`)",
            "",
            f"- **规则总数**：`{report.rule_count}` | **最大推理链深**：`{report.max_chain_depth}` | **平均 CF**：`{report.avg_cf:.3f}`",
            f"- **外部输入事实**：`{len(report.input_facts)}` 项 | **推导结论键**：`{len(report.derived_facts)}` 项",
            f"- **错误 (ERROR)**：`{report.error_count}` | **警告 (WARN)**：`{report.warn_count}`",
            "",
        ]
        if report.findings:
            out.extend(["| 级别 | 代码 | 规则 | 说明 |", "| :--- | :--- | :--- | :--- |"])
            for f in report.findings:
                out.append(f"| `{f.severity}` | `{f.code}` | `{f.rule_id}` | {f.message} |")
        else:
            out.append("未发现任何一致性缺陷。")
        return "\n".join(out)

    # Default text format
    verdict = "PASS (0 错误)" if report.passed else f"FAIL ({report.error_count} 个错误)"
    lines = [
        "=" * 60,
        f"  SOLCAT 知识库静态审计：{report.kb_name}",
        "=" * 60,
        f"  审计结论     : {verdict}",
        f"  规则数量     : {report.rule_count}",
        f"  最大推理链深 : {report.max_chain_depth}",
        f"  平均规则 CF  : {report.avg_cf:.3f}",
        f"  输入事实键   : {len(report.input_facts)} 项",
        f"  输出结论键   : {len(report.derived_facts)} 项",
        f"  发现项统计   : {report.error_count} ERROR / {report.warn_count} WARN",
        "-" * 60,
    ]
    if not report.findings:
        lines.append("  [OK] 全部 7 项形式化一致性检查通过。")
    else:
        for f in report.findings:
            lines.append(f"  [{f.severity:<5}] {f.code:<21} ({f.rule_id}) {f.message}")
    lines.append("=" * 60)
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOLCAT 产生式知识库静态一致性审计器")
    parser.add_argument("kb", nargs="?", help="待审计的 kb.json 文件路径")
    parser.add_argument("-f", "--format", choices=("text", "json", "markdown", "mermaid"), default="text", help="输出格式")
    parser.add_argument("--strict", action="store_true", help="将 WARN 也视为非零退出码")
    parser.add_argument("--easter", action="store_true", help="显示 SOLCAT 隐藏署名")
    args = parser.parse_args(argv)

    if args.easter:
        print(EGG_BANNER)
        return 0

    if not args.kb:
        parser.print_help()
        return 1

    path = Path(args.kb)
    with path.open(encoding="utf-8") as f:
        data = json.load(f)

    report = audit_kb(data)
    print(format_report(report, data, fmt=args.format))

    if report.error_count > 0:
        return 2
    if args.strict and report.warn_count > 0:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
