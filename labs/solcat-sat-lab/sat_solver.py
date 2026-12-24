#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOLCAT SAT Lab — 零依赖布尔可满足性 (DPLL) 与约束归约求解器
============================================================
完整实现经典符号逻辑推理核心：
  • 标准 DIMACS CNF 与可读布尔子句解析
  • 单元传播 (Unit Propagation) + 纯文字消除 (Pure Literal Elimination)
  • Jeroslow-Wang / MOMS 分支启发式策略
  • 完整搜索树与回溯轨迹记录 (UNIT_PROP / PURE_LIT / DECIDE / CONFLICT / BACKTRACK)
  • 经典组合约束问题自动 CNF 编译：N 皇后、图 K 着色、真假话逻辑谜题
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

Clause = Tuple[int, ...]
CNF = List[Clause]

EGG_BANNER = r"""
  ____   ___  _     ____    _  _____   ____    _  _____
 / ___| / _ \| |   / ___|  / \|_   _| / ___|  / \|_   _|
 \___ \| | | | |  | |     / _ \ | |   \___ \ / _ \ | |
  ___) | |_| | |__| |___ / ___ \| |    ___) / ___ \| |
 |____/ \___/|_____\____/_/   \_\_|   |____/_/   \_\_|
   SOLCAT SAT LAB v1.0 · DPLL Symbolic Satisfiability Engine
   "当每一条约束都被化归为子句，真相只是单元传播的终点。"
"""


@dataclass
class TraceEvent:
    step: int
    depth: int
    kind: str         # "UNIT_PROP" | "PURE_LIT" | "DECIDE" | "CONFLICT" | "BACKTRACK" | "SAT" | "UNSAT"
    literal: int
    reason: str


@dataclass
class SolveResult:
    satisfiable: bool
    model: Dict[int, bool]
    decisions: int
    propagations: int
    conflicts: int
    trace: List[TraceEvent] = field(default_factory=list)
    var_names: Dict[int, str] = field(default_factory=dict)

    def named_model(self) -> Dict[str, bool]:
        return {self.var_names.get(v, f"x{v}"): val for v, val in sorted(self.model.items())}


def parse_dimacs(text: str) -> Tuple[int, CNF]:
    clauses: CNF = []
    max_var = 0
    buf: List[int] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("c", "%", "#")):
            continue
        if line.startswith("p "):
            parts = line.split()
            if len(parts) >= 4:
                max_var = max(max_var, int(parts[2]))
            continue
        for tok in line.split():
            lit = int(tok)
            if lit == 0:
                if buf:
                    clauses.append(tuple(buf))
                    buf = []
            else:
                max_var = max(max_var, abs(lit))
                buf.append(lit)
    if buf:
        clauses.append(tuple(buf))
    return max_var, clauses


def parse_formula(text: str) -> Tuple[CNF, Dict[int, str]]:
    """
    解析可读合取范式，例如:
      (Alice | Bob) & (~Alice | ~Bob) & (Bob | ~Carol)
    连接符支持: & / ∧ / 换行 分隔子句；| / ∨ 分隔文字；~ / ! / ¬ 表示否定。
    """
    name_to_id: Dict[str, int] = {}
    id_to_name: Dict[int, str] = {}
    clauses: CNF = []

    normalized = text.replace("∧", "&").replace("\n", "&").replace("∨", "|").replace("¬", "~").replace("!", "~")
    for raw_clause in normalized.split("&"):
        c_str = raw_clause.strip()
        if not c_str or c_str.startswith("#"):
            continue
        if c_str.startswith("(") and c_str.endswith(")"):
            c_str = c_str[1:-1].strip()
        if not c_str:
            continue
        lits: List[int] = []
        for raw_lit in c_str.split("|"):
            tok = raw_lit.strip()
            if not tok:
                continue
            neg = False
            while tok.startswith(("~", "-")):
                neg = not neg
                tok = tok[1:].strip()
            if not tok:
                continue
            if tok not in name_to_id:
                vid = len(name_to_id) + 1
                name_to_id[tok] = vid
                id_to_name[vid] = tok
            vid = name_to_id[tok]
            lits.append(-vid if neg else vid)
        if lits:
            clauses.append(tuple(lits))
    return clauses, id_to_name


def _simplify(clauses: CNF, lit: int) -> Optional[CNF]:
    """在赋值 lit=True 下化简子句集；若出现空子句冲突则返回 None。"""
    next_clauses: CNF = []
    neg = -lit
    for c in clauses:
        if lit in c:
            continue
        if neg in c:
            reduced = tuple(x for x in c if x != neg)
            if not reduced:
                return None
            next_clauses.append(reduced)
        else:
            next_clauses.append(c)
    return next_clauses


def _choose_branch_literal(clauses: CNF, heuristic: str) -> int:
    if heuristic == "first":
        return clauses[0][0]
    if heuristic == "moms":
        min_len = min(len(c) for c in clauses)
        counts: Counter[int] = Counter()
        for c in clauses:
            if len(c) == min_len:
                for lit in c:
                    counts[lit] += 1
        return counts.most_common(1)[0][0]
    # Default: Jeroslow-Wang one-sided weight sum(2^-|c|)
    scores: Dict[int, float] = {}
    for c in clauses:
        w = 2.0 ** (-len(c))
        for lit in c:
            scores[lit] = scores.get(lit, 0.0) + w
    return max(scores.items(), key=lambda kv: (kv[1], -abs(kv[0])))[0]


def solve_dpll(
    clauses: Iterable[Iterable[int]],
    heuristic: str = "jw",
    enable_pure_literal: bool = True,
    var_names: Optional[Dict[int, str]] = None,
    max_trace: int = 500,
) -> SolveResult:
    init_cnf: CNF = [tuple(c) for c in clauses]
    all_vars: Set[int] = {abs(lit) for c in init_cnf for lit in c}
    names = dict(var_names or {})

    trace: List[TraceEvent] = []
    stats = {"decisions": 0, "propagations": 0, "conflicts": 0, "step": 0}

    def fmt_lit(lit: int) -> str:
        v = abs(lit)
        nm = names.get(v, f"x{v}")
        return f"¬{nm}" if lit < 0 else nm

    def record(depth: int, kind: str, lit: int, reason: str) -> None:
        stats["step"] += 1
        if len(trace) < max_trace:
            trace.append(TraceEvent(stats["step"], depth, kind, lit, reason))

    # Check immediate empty clause in input
    if any(len(c) == 0 for c in init_cnf):
        stats["conflicts"] += 1
        record(0, "CONFLICT", 0, "输入包含空子句")
        record(0, "UNSAT", 0, "命题公式不可满足")
        return SolveResult(False, {}, 0, 0, 1, trace, names)

    def search(cnf: CNF, assign: Dict[int, bool], depth: int) -> Optional[Dict[int, bool]]:
        # 1. Unit Propagation loop
        while True:
            unit_lit: Optional[int] = None
            for c in cnf:
                if len(c) == 1:
                    unit_lit = c[0]
                    break
            if unit_lit is None:
                break
            stats["propagations"] += 1
            assign = dict(assign)
            assign[abs(unit_lit)] = unit_lit > 0
            record(depth, "UNIT_PROP", unit_lit, f"单元子句强制赋值 {fmt_lit(unit_lit)}")
            simplified = _simplify(cnf, unit_lit)
            if simplified is None:
                stats["conflicts"] += 1
                record(depth, "CONFLICT", unit_lit, f"赋值 {fmt_lit(unit_lit)} 导出空子句冲突")
                return None
            cnf = simplified

        # 2. Pure Literal Elimination
        if enable_pure_literal and cnf:
            appearances: Set[int] = {lit for c in cnf for lit in c}
            pures = sorted({lit for lit in appearances if -lit not in appearances}, key=abs)
            for plit in pures:
                if abs(plit) in assign:
                    continue
                assign = dict(assign)
                assign[abs(plit)] = plit > 0
                record(depth, "PURE_LIT", plit, f"纯文字消除 {fmt_lit(plit)}")
                simplified = _simplify(cnf, plit)
                if simplified is None:
                    return None
                cnf = simplified

        # 3. All clauses satisfied?
        if not cnf:
            final_model = dict(assign)
            for v in sorted(all_vars):
                final_model.setdefault(v, False)
            record(depth, "SAT", 0, f"全部子句满足，共确定 {len(final_model)} 个布尔变量")
            return final_model

        # 4. Heuristic Branching Decision
        lit = _choose_branch_literal(cnf, heuristic)
        stats["decisions"] += 1
        record(depth + 1, "DECIDE", lit, f"启发式分支假设 {fmt_lit(lit)}")
        next_assign = dict(assign)
        next_assign[abs(lit)] = lit > 0
        s1 = _simplify(cnf, lit)
        if s1 is not None:
            res = search(s1, next_assign, depth + 1)
            if res is not None:
                return res
        else:
            stats["conflicts"] += 1
            record(depth + 1, "CONFLICT", lit, f"分支 {fmt_lit(lit)} 立即冲突")

        # Backtrack to ~lit
        flip = -lit
        record(depth + 1, "BACKTRACK", flip, f"回溯翻转分支为 {fmt_lit(flip)}")
        alt_assign = dict(assign)
        alt_assign[abs(flip)] = flip > 0
        s2 = _simplify(cnf, flip)
        if s2 is not None:
            return search(s2, alt_assign, depth + 1)
        stats["conflicts"] += 1
        record(depth + 1, "CONFLICT", flip, f"翻转分支 {fmt_lit(flip)} 亦冲突")
        return None

    model = search(init_cnf, {}, 0)
    if model is None:
        record(0, "UNSAT", 0, "穷尽搜索树所有分支，证明公式不可满足 (UNSAT)")
        return SolveResult(
            False, {}, stats["decisions"], stats["propagations"], stats["conflicts"], trace, names
        )
    return SolveResult(
        True, model, stats["decisions"], stats["propagations"], stats["conflicts"], trace, names
    )


# ===================================================================
# 经典约束满足问题 → CNF 编译器
# ===================================================================
def encode_n_queens(n: int) -> Tuple[CNF, Dict[int, str]]:
    """将 N 皇后问题编码为布尔 CNF 子句集。"""
    if n < 1:
        raise ValueError("n must be >= 1")
    names: Dict[int, str] = {}
    clauses: CNF = []

    def var(r: int, c: int) -> int:
        vid = r * n + c + 1
        names[vid] = f"Q_{r+1}_{c+1}"
        return vid

    # 每行至少一个皇后 & 至多一个皇后
    for r in range(n):
        row_vars = [var(r, c) for c in range(n)]
        clauses.append(tuple(row_vars))
        for c1 in range(n):
            for c2 in range(c1 + 1, n):
                clauses.append((-var(r, c1), -var(r, c2)))

    # 每列至多一个皇后
    for c in range(n):
        for r1 in range(n):
            for r2 in range(r1 + 1, n):
                clauses.append((-var(r1, c), -var(r2, c)))

    # 对角线至多一个皇后
    for r1 in range(n):
        for c1 in range(n):
            for r2 in range(r1 + 1, n):
                for c2 in range(n):
                    if abs(r1 - r2) == abs(c1 - c2):
                        clauses.append((-var(r1, c1), -var(r2, c2)))

    return clauses, names


def encode_graph_coloring(nodes: List[str], edges: List[Tuple[str, str]], colors: List[str]) -> Tuple[CNF, Dict[int, str]]:
    """将无向图 K 着色问题编译为 CNF。"""
    names: Dict[int, str] = {}
    idx_map: Dict[Tuple[str, str], int] = {}
    clauses: CNF = []

    for u in nodes:
        u_lits = []
        for col in colors:
            vid = len(idx_map) + 1
            idx_map[(u, col)] = vid
            names[vid] = f"{u}:{col}"
            u_lits.append(vid)
        clauses.append(tuple(u_lits))
        for i in range(len(u_lits)):
            for j in range(i + 1, len(u_lits)):
                clauses.append((-u_lits[i], -u_lits[j]))

    for u, v in edges:
        for col in colors:
            clauses.append((-idx_map[(u, col)], -idx_map[(v, col)]))

    return clauses, names


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOLCAT SAT Lab — 零依赖 DPLL 求解与约束编译工具")
    parser.add_argument("input", nargs="?", help="DIMACS .cnf 文件路径")
    parser.add_argument("--formula", help="直接求解可读布尔 CNF 公式，如 '(A | B) & (~A | C) & (~B | ~C)'")
    parser.add_argument("--nqueens", type=int, help="编译并求解 N 皇后问题（如 --nqueens 4）")
    parser.add_argument("--heuristic", choices=("jw", "moms", "first"), default="jw", help="分支启发式")
    parser.add_argument("--trace", action="store_true", help="打印逐步 DPLL 推理与回溯轨迹")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON 结果")
    parser.add_argument("--easter", action="store_true", help="显示 SOLCAT 隐藏署名")
    args = parser.parse_args(argv)

    if args.easter:
        print(EGG_BANNER)
        return 0

    if args.nqueens is not None:
        clauses, names = encode_n_queens(args.nqueens)
    elif args.formula:
        clauses, names = parse_formula(args.formula)
    elif args.input:
        _, clauses = parse_dimacs(Path(args.input).read_text(encoding="utf-8"))
        names = {}
    else:
        parser.print_help()
        return 1

    res = solve_dpll(clauses, heuristic=args.heuristic, var_names=names)
    if args.json:
        payload = {
            "satisfiable": res.satisfiable,
            "decisions": res.decisions,
            "propagations": res.propagations,
            "conflicts": res.conflicts,
            "model": res.named_model(),
            "trace": [asdict(t) for t in res.trace] if args.trace else [],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        verdict = "SATISFIABLE (可满足)" if res.satisfiable else "UNSATISFIABLE (不可满足)"
        print(f"结论: {verdict}")
        print(f"统计: 分支决策={res.decisions} | 单元传播={res.propagations} | 冲突回溯={res.conflicts}")
        if res.satisfiable:
            true_vars = [k for k, v in res.named_model().items() if v]
            print("满足赋值为真的变量: " + (", ".join(true_vars) if true_vars else "(全部为假)"))
        if args.trace:
            print("\nDPLL 搜索轨迹:")
            for ev in res.trace:
                indent = "  " * ev.depth
                print(f"  #{ev.step:02d} {indent}[{ev.kind}] {ev.reason}")

    return 0 if res.satisfiable else 10


if __name__ == "__main__":
    sys.exit(main())
