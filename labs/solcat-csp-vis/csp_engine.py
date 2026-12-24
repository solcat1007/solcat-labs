#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOLCAT CSP Vis — 零依赖有限域约束满足问题 (CSP) 求解引擎
完整实现：
1. Mackworth AC-3 弧相容队列传播与候选域剪枝轨迹记录
2. MRV (最小剩余值) + Degree (最大度打破平局) 变量选择启发式
3. LCV (最少约束值) 取值排序启发式
4. MAC (搜索中维护弧相容) vs 朴素回溯搜索树节点数对拍基准
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

SOLCAT_ASCII = r"""
   ____   ___  _     ____    _  _____
  / ___| / _ \| |   / ___|  / \|_   _|
  \___ \| | | | |  | |     / _ \ | |
   ___) | |_| | |__| |___ / ___ \| |
  |____/ \___/|_____\____/_/   \_\_|   :: CSP AC-3 & MAC SOLVER v1.0 ::
"""

Value = object
Predicate = Callable[[Value, Value], bool]


class CSP:
    """通用二元有限域约束满足问题模型"""

    def __init__(
        self,
        problem_id: str,
        name: str,
        variables: Sequence[str],
        domains: Dict[str, Sequence[Value]],
    ) -> None:
        self.id = problem_id
        self.name = name
        self.variables: List[str] = list(variables)
        self.initial_domains: Dict[str, List[Value]] = {v: list(domains[v]) for v in self.variables}
        self.neighbors: Dict[str, Set[str]] = {v: set() for v in self.variables}
        self.constraints: Dict[Tuple[str, str], List[Predicate]] = {}

    def add_constraint(self, u: str, v: str, pred_uv: Predicate, pred_vu: Optional[Predicate] = None) -> None:
        if u == v:
            return
        self.neighbors[u].add(v)
        self.neighbors[v].add(u)
        self.constraints.setdefault((u, v), []).append(pred_uv)
        rev = pred_vu if pred_vu is not None else (lambda b, a, f=pred_uv: f(a, b))
        self.constraints.setdefault((v, u), []).append(rev)

    def add_not_equal(self, u: str, v: str) -> None:
        self.add_constraint(u, v, lambda a, b: a != b, lambda b, a: b != a)

    def pair_consistent(self, u: str, val_u: Value, v: str, val_v: Value) -> bool:
        for pred in self.constraints.get((u, v), ()):
            if not pred(val_u, val_v):
                return False
        return True

    def is_locally_consistent(self, var: str, val: Value, assignment: Dict[str, Value]) -> bool:
        for nb in self.neighbors[var]:
            if nb in assignment and not self.pair_consistent(var, val, nb, assignment[nb]):
                return False
        return True

    def ac3(
        self,
        domains: Dict[str, List[Value]],
        initial_queue: Optional[Sequence[Tuple[str, str]]] = None,
        record_trace: bool = False,
    ) -> Tuple[bool, int, List[str]]:
        """
        Mackworth AC-3 弧相容传播，原地原地修剪 domains 副本。
        返回: (是否相容未空域, 累计剪除候选值数量, 剪枝日志)
        """
        q: deque[Tuple[str, str]] = deque(
            initial_queue
            if initial_queue is not None
            else [(u, v) for u in self.variables for v in self.neighbors[u]]
        )
        in_queue = set(q)
        pruned_count = 0
        trace: List[str] = []

        while q:
            xi, xj = q.popleft()
            in_queue.discard((xi, xj))
            removed: List[Value] = []
            dom_j = domains[xj]
            for x in list(domains[xi]):
                if not any(self.pair_consistent(xi, x, xj, y) for y in dom_j):
                    domains[xi].remove(x)
                    removed.append(x)
                    pruned_count += 1
            if removed:
                if record_trace and len(trace) < 40:
                    trace.append(f"AC-3 弧 ({xi} -> {xj}): 剪除 {xi} 候选值 {removed} -> 剩余 {domains[xi]}")
                if not domains[xi]:
                    return False, pruned_count, trace
                for xk in self.neighbors[xi]:
                    if xk != xj and (xk, xi) not in in_queue:
                        q.append((xk, xi))
                        in_queue.add((xk, xi))

        return True, pruned_count, trace

    def verify_solution(self, assignment: Dict[str, Value]) -> bool:
        if set(assignment.keys()) != set(self.variables):
            return False
        for u in self.variables:
            if assignment[u] not in self.initial_domains[u]:
                return False
            for v in self.neighbors[u]:
                if not self.pair_consistent(u, assignment[u], v, assignment[v]):
                    return False
        return True

    def solve(
        self,
        use_ac3_preprocess: bool = True,
        use_mrv: bool = True,
        use_lcv: bool = True,
        use_mac: bool = True,
        node_budget: int = 100000,
    ) -> dict:
        domains: Dict[str, List[Value]] = {v: list(d) for v, d in self.initial_domains.items()}
        initial_total_vals = sum(len(d) for d in domains.values())
        pre_pruned = 0
        trace: List[str] = []

        if use_ac3_preprocess:
            ok, pre_pruned, trace = self.ac3(domains, record_trace=True)
            if not ok:
                return {
                    "satisfiable": False,
                    "solution": None,
                    "nodes_expanded": 0,
                    "backtracks": 0,
                    "ac3_initial_pruned": pre_pruned,
                    "initial_domain_sum": initial_total_vals,
                    "post_ac3_domain_sum": sum(len(d) for d in domains.values()),
                    "trace": trace,
                }

        post_ac3_vals = sum(len(d) for d in domains.values())
        nodes_expanded = 0
        backtracks = 0

        def select_unassigned(assignment: Dict[str, Value], cur_doms: Dict[str, List[Value]]) -> str:
            unassigned = [v for v in self.variables if v not in assignment]
            if not use_mrv:
                return unassigned[0]
            # MRV 优先选剩余候选最少；平局时按未赋值邻居度最大 (Degree Heuristic)
            return min(
                unassigned,
                key=lambda v: (
                    len(cur_doms[v]),
                    -sum(1 for nb in self.neighbors[v] if nb not in assignment),
                ),
            )

        def order_values(var: str, assignment: Dict[str, Value], cur_doms: Dict[str, List[Value]]) -> List[Value]:
            vals = list(cur_doms[var])
            if not use_lcv or len(vals) <= 1:
                return vals

            def conflict_score(val: Value) -> int:
                eliminated = 0
                for nb in self.neighbors[var]:
                    if nb not in assignment:
                        for y in cur_doms[nb]:
                            if not self.pair_consistent(var, val, nb, y):
                                eliminated += 1
                return eliminated

            vals.sort(key=conflict_score)
            return vals

        # 将已被 AC-3 收敛为单元素域的变量自动填入初始赋值以检查一致性
        def search(assignment: Dict[str, Value], cur_doms: Dict[str, List[Value]]) -> Optional[Dict[str, Value]]:
            nonlocal nodes_expanded, backtracks
            if len(assignment) == len(self.variables):
                return dict(assignment)
            if nodes_expanded >= node_budget:
                return None

            var = select_unassigned(assignment, cur_doms)
            nodes_expanded += 1

            for val in order_values(var, assignment, cur_doms):
                if not self.is_locally_consistent(var, val, assignment):
                    continue
                assignment[var] = val
                next_doms = {k: list(v) for k, v in cur_doms.items()}
                next_doms[var] = [val]

                consistent = True
                if use_mac:
                    arcs = [(nb, var) for nb in self.neighbors[var] if nb not in assignment]
                    consistent, _, _ = self.ac3(next_doms, initial_queue=arcs, record_trace=False)

                if consistent:
                    res = search(assignment, next_doms)
                    if res is not None:
                        return res

                del assignment[var]
                backtracks += 1

            return None

        sol = search({}, domains)
        return {
            "satisfiable": sol is not None,
            "solution": sol,
            "nodes_expanded": nodes_expanded,
            "backtracks": backtracks,
            "ac3_initial_pruned": pre_pruned,
            "initial_domain_sum": initial_total_vals,
            "post_ac3_domain_sum": post_ac3_vals,
            "trace": trace,
        }


# ======================== Built-in Benchmark CSP Builders ========================

SUDOKU_HARD_GRID = (
    "003020600"
    "900305001"
    "001806400"
    "008102900"
    "700000008"
    "006708200"
    "002609500"
    "800203009"
    "005010300"
)

SUDOKU_EXPERT_GRID = (
    "800000000"
    "003600000"
    "070090200"
    "050007000"
    "000045700"
    "000100030"
    "001000068"
    "008500010"
    "090000400"
)


def build_sudoku_csp(grid_str: str = SUDOKU_HARD_GRID, pid: str = "sudoku_classic", title: str = "9x9 数独约束传播与回溯") -> CSP:
    cleaned = [ch for ch in grid_str if ch in "0123456789."]
    if len(cleaned) != 81:
        raise ValueError("数独盘面必须包含 81 个格子")
    vars_list: List[str] = []
    domains: Dict[str, List[int]] = {}
    for r in range(9):
        for c in range(9):
            vid = f"R{r+1}C{c+1}"
            vars_list.append(vid)
            ch = cleaned[r * 9 + c]
            if ch in "123456789":
                domains[vid] = [int(ch)]
            else:
                domains[vid] = list(range(1, 10))

    csp = CSP(pid, title, vars_list, domains)
    # 行、列、3x3 宫两两不等约束
    for i in range(81):
        r1, c1 = divmod(i, 9)
        for j in range(i + 1, 81):
            r2, c2 = divmod(j, 9)
            if r1 == r2 or c1 == c2 or (r1 // 3 == r2 // 3 and c1 // 3 == c2 // 3):
                csp.add_not_equal(vars_list[i], vars_list[j])
    return csp


def build_china_map_csp() -> CSP:
    provinces = ["陕西", "山西", "河南", "湖北", "安徽", "江西", "湖南", "重庆", "四川", "贵州"]
    colors = ["赭红", "青绿", "靛蓝", "藤黄"]
    csp = CSP("china_central_coloring", "中国十省区邻接地图四着色 CSP", provinces, {p: colors for p in provinces})
    borders = [
        ("陕西", "山西"), ("陕西", "河南"), ("陕西", "湖北"), ("陕西", "重庆"), ("陕西", "四川"),
        ("山西", "河南"),
        ("河南", "湖北"), ("河南", "安徽"),
        ("湖北", "安徽"), ("湖北", "江西"), ("湖北", "湖南"), ("湖北", "重庆"),
        ("安徽", "江西"),
        ("江西", "湖南"),
        ("湖南", "重庆"), ("湖南", "贵州"),
        ("重庆", "四川"), ("重庆", "贵州"),
        ("四川", "贵州"),
    ]
    for u, v in borders:
        csp.add_not_equal(u, v)
    return csp


def build_n_queens_csp(n: int = 8) -> CSP:
    vars_list = [f"Q{r+1}" for r in range(n)]
    domains = {v: list(range(1, n + 1)) for v in vars_list}
    csp = CSP(f"n_queens_{n}", f"{n} 皇后对角线与列互斥 CSP", vars_list, domains)
    for r1 in range(n):
        for r2 in range(r1 + 1, n):
            diff = r2 - r1
            csp.add_constraint(
                vars_list[r1],
                vars_list[r2],
                lambda c1, c2, d=diff: c1 != c2 and abs(int(c1) - int(c2)) != d,  # type: ignore[arg-type]
                lambda c2, c1, d=diff: c1 != c2 and abs(int(c1) - int(c2)) != d,  # type: ignore[arg-type]
            )
    return csp


def build_exam_schedule_csp() -> CSP:
    courses = ["编译原理", "人工智能", "操作系统", "分布式系统", "离散数学", "计算机网络", "数据库内核", "形式化方法"]
    slots = ["周一上午", "周一下午", "周二上午", "周二下午"]
    domains = {c: list(slots) for c in courses}
    # 教师/实验室硬性时段限制
    domains["编译原理"] = ["周一上午", "周二上午"]
    domains["操作系统"] = ["周一上午", "周一下午"]
    csp = CSP("exam_timetabling", "高校 8 门核心专业课无冲突排考 CSP", courses, domains)
    conflicts = [
        ("编译原理", "人工智能"), ("编译原理", "操作系统"), ("编译原理", "形式化方法"),
        ("人工智能", "离散数学"), ("人工智能", "形式化方法"),
        ("操作系统", "分布式系统"), ("操作系统", "计算机网络"), ("操作系统", "数据库内核"),
        ("分布式系统", "计算机网络"), ("分布式系统", "数据库内核"),
        ("离散数学", "形式化方法"), ("计算机网络", "数据库内核"),
    ]
    for u, v in conflicts:
        csp.add_not_equal(u, v)
    return csp


BUILTIN_CSPS: Dict[str, Callable[[], CSP]] = {
    "sudoku_classic": lambda: build_sudoku_csp(SUDOKU_HARD_GRID, "sudoku_classic", "经典 9x9 数独 (AC-3 直接收敛验证)"),
    "sudoku_hard": lambda: build_sudoku_csp(SUDOKU_EXPERT_GRID, "sudoku_hard", "高难 9x9 数独 (MRV + MAC 深度剪枝)"),
    "china_central_coloring": build_china_map_csp,
    "exam_timetabling": build_exam_schedule_csp,
    "n_queens_8": lambda: build_n_queens_csp(8),
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOLCAT 有限域约束满足 (CSP) AC-3 与 MRV+MAC 求解器")
    parser.add_argument("--easter", action="store_true", help="显示 SOLCAT 隐藏署名卡")
    parser.add_argument("--list", action="store_true", help="列出内置 CSP 基准问题")
    parser.add_argument("--problem", default="sudoku_hard", help="内置问题 ID")
    parser.add_argument("--compare", action="store_true", help="对拍朴素回溯 vs MRV+LCV+MAC 节点展开数")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if args.easter:
        print(SOLCAT_ASCII)
        print("  SOLCAT EASTER EGG PROTOCOL :: 先用弧相容剪去一切不可能，再让最小剩余值指引唯一的出路。")
        return 0

    if args.list:
        for pid, fn in BUILTIN_CSPS.items():
            inst = fn()
            arcs = sum(len(nbs) for nbs in inst.neighbors.values())
            print(f"{pid:24s} | 变量={len(inst.variables):2d} 有向弧={arcs:4d} | {inst.name}")
        return 0

    csp = BUILTIN_CSPS[args.problem]()
    smart = csp.solve(use_ac3_preprocess=True, use_mrv=True, use_lcv=True, use_mac=True)
    payload: Dict[str, object] = {"problem": csp.id, "name": csp.name, "mrv_mac": smart}

    if args.compare:
        naive = csp.solve(use_ac3_preprocess=False, use_mrv=False, use_lcv=False, use_mac=False, node_budget=25000)
        payload["naive_backtracking"] = {
            "satisfiable": naive["satisfiable"],
            "nodes_expanded": naive["nodes_expanded"],
            "backtracks": naive["backtracks"],
        }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"=== {csp.name} ===")
        print(
            f"MRV+LCV+MAC: 可满足={smart['satisfiable']} | AC-3 预剪除候选值={smart['ac3_initial_pruned']} "
            f"({smart['initial_domain_sum']} -> {smart['post_ac3_domain_sum']}) | 展开节点={smart['nodes_expanded']} | 回溯={smart['backtracks']}"
        )
        if args.compare and "naive_backtracking" in payload:
            nb = payload["naive_backtracking"]  # type: ignore[assignment]
            print(f"朴素顺序回溯: 展开节点={nb['nodes_expanded']} | 回溯={nb['backtracks']}")  # type: ignore[index]
    return 0


if __name__ == "__main__":
    sys.exit(main())
