#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOLCAT Bayes Net — 零依赖贝叶斯信念网络、变量消元精确推理与 Pearl do() 因果干预引擎
支持：
1. 离散条件概率表 (CPT) 完整性与有向无环图 (DAG) 拓扑校验
2. 变量消元法 (Variable Elimination, Min-Degree 启发式) 精确后验推断
3. Pearl 因果图手术 do(X=x) 干预推断，对比观测条件概率 P(Y | X=x) 与因果效应 P(Y | do(X=x))
4. Bayes-Ball 线性时间 D-分离 (条件独立性 X _||_ Y | Z) 判定
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from collections import deque
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

SOLCAT_ASCII = r"""
   ____   ___  _     ____    _  _____
  / ___| / _ \| |   / ___|  / \|_   _|
  \___ \| | | | |  | |     / _ \ | |
   ___) | |_| | |__| |___ / ___ \| |
  |____/ \___/|_____\____/_/   \_\_|   :: BAYES & CAUSAL ENGINE v1.0 ::
"""


class Factor:
    """离散概率因子 phi(X_1, ..., X_k)"""

    def __init__(
        self,
        variables: Sequence[str],
        domains: Dict[str, List[str]],
        table: Dict[Tuple[str, ...], float],
    ) -> None:
        self.variables: Tuple[str, ...] = tuple(variables)
        self.domains: Dict[str, List[str]] = {v: list(domains[v]) for v in self.variables}
        self.table: Dict[Tuple[str, ...], float] = dict(table)

    def restrict(self, var: str, value: str) -> "Factor":
        if var not in self.variables:
            return self
        idx = self.variables.index(var)
        new_vars = tuple(v for v in self.variables if v != var)
        new_table: Dict[Tuple[str, ...], float] = {}
        for assignment, prob in self.table.items():
            if assignment[idx] == value:
                reduced = assignment[:idx] + assignment[idx + 1 :]
                new_table[reduced] = prob
        return Factor(new_vars, self.domains, new_table)

    def multiply(self, other: "Factor") -> "Factor":
        union_vars: List[str] = list(self.variables)
        for v in other.variables:
            if v not in union_vars:
                union_vars.append(v)
        merged_domains = {**self.domains, **other.domains}
        self_idx = [union_vars.index(v) for v in self.variables]
        other_idx = [union_vars.index(v) for v in other.variables]

        new_table: Dict[Tuple[str, ...], float] = {}
        value_lists = [merged_domains[v] for v in union_vars]
        for combo in itertools.product(*value_lists):
            k1 = tuple(combo[i] for i in self_idx)
            k2 = tuple(combo[i] for i in other_idx)
            new_table[combo] = self.table.get(k1, 0.0) * other.table.get(k2, 0.0)
        return Factor(union_vars, merged_domains, new_table)

    def sum_out(self, var: str) -> "Factor":
        if var not in self.variables:
            return self
        idx = self.variables.index(var)
        new_vars = tuple(v for v in self.variables if v != var)
        new_table: Dict[Tuple[str, ...], float] = {}
        for assignment, prob in self.table.items():
            reduced = assignment[:idx] + assignment[idx + 1 :]
            new_table[reduced] = new_table.get(reduced, 0.0) + prob
        return Factor(new_vars, self.domains, new_table)

    def normalize(self) -> Dict[str, float]:
        if len(self.variables) != 1:
            raise ValueError("仅单变量边际因子可直接归一化为字典分布")
        var = self.variables[0]
        total = sum(self.table.values())
        if total <= 0.0:
            raise ValueError("观测证据与网络结构冲突，联合概率为 0（零概率事件）")
        return {val: self.table.get((val,), 0.0) / total for val in self.domains[var]}


class BayesianNetwork:
    """离散贝叶斯信念网络与因果图模型"""

    def __init__(self, spec: dict) -> None:
        self.id: str = spec.get("id", "custom")
        self.name: str = spec.get("name", "未命名信念网")
        self.description: str = spec.get("description", "")
        self.nodes: List[str] = []
        self.labels: Dict[str, str] = {}
        self.domains: Dict[str, List[str]] = {}
        self.parents: Dict[str, List[str]] = {}
        self.children: Dict[str, List[str]] = {}
        self.cpts: Dict[str, Dict[Tuple[str, ...], Dict[str, float]]] = {}

        for node in spec["nodes"]:
            nid = node["id"]
            self.nodes.append(nid)
            self.labels[nid] = node.get("label", nid)
            self.domains[nid] = list(node["states"])
            self.parents[nid] = list(node.get("parents", []))
            self.children[nid] = []

        node_set = set(self.nodes)
        for nid in self.nodes:
            for p in self.parents[nid]:
                if p not in node_set:
                    raise ValueError(f"节点 {nid} 引用了不存在的父节点 {p}")
                self.children[p].append(nid)

        self._validate_dag()

        for node in spec["nodes"]:
            nid = node["id"]
            p_list = self.parents[nid]
            raw_cpt = node["cpt"]
            parsed_cpt: Dict[Tuple[str, ...], Dict[str, float]] = {}
            if not p_list:
                dist = {str(k): float(v) for k, v in raw_cpt.items()}
                self._check_dist(nid, (), dist)
                parsed_cpt[()] = dist
            else:
                expected_keys = set(itertools.product(*(self.domains[p] for p in p_list)))
                for p_key_str, dist_raw in raw_cpt.items():
                    p_tuple = tuple(s.strip() for s in p_key_str.split(",")) if p_key_str else ()
                    if p_tuple not in expected_keys:
                        raise ValueError(f"节点 {nid} CPT 键 {p_tuple} 与父节点域不匹配")
                    dist = {str(k): float(v) for k, v in dist_raw.items()}
                    self._check_dist(nid, p_tuple, dist)
                    parsed_cpt[p_tuple] = dist
                if set(parsed_cpt.keys()) != expected_keys:
                    missing = expected_keys - set(parsed_cpt.keys())
                    raise ValueError(f"节点 {nid} CPT 缺少父节点取值组合: {missing}")
            self.cpts[nid] = parsed_cpt

    def _check_dist(self, nid: str, p_tuple: Tuple[str, ...], dist: Dict[str, float]) -> None:
        if set(dist.keys()) != set(self.domains[nid]):
            raise ValueError(f"节点 {nid} 在条件 {p_tuple} 下状态集合不完整")
        if any(v < 0.0 for v in dist.values()):
            raise ValueError(f"节点 {nid} 存在负概率值")
        s = sum(dist.values())
        if abs(s - 1.0) > 1e-5:
            raise ValueError(f"节点 {nid} 在条件 {p_tuple} 下概率之和为 {s:.6f} != 1.0")

    def _validate_dag(self) -> None:
        in_deg = {u: len(self.parents[u]) for u in self.nodes}
        q = deque([u for u, d in in_deg.items() if d == 0])
        visited = 0
        while q:
            u = q.popleft()
            visited += 1
            for v in self.children[u]:
                in_deg[v] -= 1
                if in_deg[v] == 0:
                    q.append(v)
        if visited != len(self.nodes):
            raise ValueError("贝叶斯网络包含有向环，违反 DAG 约束")

    def _make_factor(self, nid: str, intervened_value: Optional[str] = None) -> Factor:
        if intervened_value is not None:
            # Pearl do(X = x) 图手术：切断所有入边，令 P(X = x) = 1
            table = {(s,): (1.0 if s == intervened_value else 0.0) for s in self.domains[nid]}
            return Factor([nid], self.domains, table)

        p_list = self.parents[nid]
        vars_order = p_list + [nid]
        table = {}
        for p_tuple, dist in self.cpts[nid].items():
            for state, prob in dist.items():
                table[p_tuple + (state,)] = prob
        return Factor(vars_order, self.domains, table)

    def variable_elimination(
        self,
        query_var: str,
        evidence: Optional[Dict[str, str]] = None,
        interventions: Optional[Dict[str, str]] = None,
    ) -> dict:
        """
        变量消元精确推理，支持观测证据 E=e 与因果干预 do(X=x) 同时作用。
        """
        evidence = dict(evidence or {})
        interventions = dict(interventions or {})

        if query_var not in self.domains:
            raise KeyError(f"未知查询变量: {query_var}")
        for var, val in {**evidence, **interventions}.items():
            if var not in self.domains:
                raise KeyError(f"未知变量: {var}")
            if val not in self.domains[var]:
                raise ValueError(f"变量 {var} 不存在状态 {val}")

        # 若干预与观测同变量冲突，以 do() 手术为准或直接判定
        if query_var in interventions:
            target = interventions[query_var]
            return {
                "query": query_var,
                "posterior": {s: (1.0 if s == target else 0.0) for s in self.domains[query_var]},
                "trace": [f"DO_CLAMP: 变量 {query_var} 被直接因果干预固定为 {target}"],
                "max_factor_vars": 1,
            }
        if query_var in evidence:
            target = evidence[query_var]
            return {
                "query": query_var,
                "posterior": {s: (1.0 if s == target else 0.0) for s in self.domains[query_var]},
                "trace": [f"OBSERVED: 变量 {query_var} 已直接观测为 {target}"],
                "max_factor_vars": 1,
            }

        factors: List[Factor] = []
        trace: List[str] = []
        for nid in self.nodes:
            f = self._make_factor(nid, interventions.get(nid))
            if nid in interventions:
                trace.append(f"SURGERY: 切断 {nid} 的父边 {self.parents[nid]}，设定 do({nid}={interventions[nid]})")
            for ev_var, ev_val in evidence.items():
                if ev_var in f.variables:
                    f = f.restrict(ev_var, ev_val)
            for do_var, do_val in interventions.items():
                if do_var in f.variables:
                    f = f.restrict(do_var, do_val)
            factors.append(f)

        hidden = [
            v
            for v in self.nodes
            if v != query_var and v not in evidence and v not in interventions
        ]

        max_factor_vars = max((len(f.variables) for f in factors), default=1)
        while hidden:
            # Min-degree 启发式：优先消去当前关联变量数最少的隐变量
            def degree(v: str) -> int:
                neighbors: Set[str] = set()
                for fac in factors:
                    if v in fac.variables:
                        neighbors.update(fac.variables)
                neighbors.discard(v)
                return len(neighbors)

            z = min(hidden, key=degree)
            hidden.remove(z)

            involved = [fac for fac in factors if z in fac.variables]
            remaining = [fac for fac in factors if z not in fac.variables]
            if not involved:
                continue

            prod = involved[0]
            for fac in involved[1:]:
                prod = prod.multiply(fac)
            max_factor_vars = max(max_factor_vars, len(prod.variables))
            marginalized = prod.sum_out(z)
            trace.append(
                f"ELIMINATE {z}: 合并 {len(involved)} 个因子 -> 作用域 {list(prod.variables)}，求和消元得 phi({','.join(marginalized.variables)})"
            )
            factors = remaining + [marginalized]

        final_factor = factors[0]
        for fac in factors[1:]:
            final_factor = final_factor.multiply(fac)
        posterior = final_factor.normalize()
        return {
            "query": query_var,
            "posterior": posterior,
            "trace": trace,
            "max_factor_vars": max_factor_vars,
        }

    def all_posteriors(
        self,
        evidence: Optional[Dict[str, str]] = None,
        interventions: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Dict[str, float]]:
        return {
            nid: self.variable_elimination(nid, evidence=evidence, interventions=interventions)["posterior"]
            for nid in self.nodes
        }

    def ancestors_of(self, seeds: Iterable[str]) -> Set[str]:
        anc: Set[str] = set()
        q = deque(seeds)
        while q:
            u = q.popleft()
            if u in anc:
                continue
            anc.add(u)
            for p in self.parents[u]:
                if p not in anc:
                    q.append(p)
        return anc

    def d_separated(self, x: str, y: str, given: Optional[Iterable[str]] = None) -> dict:
        """
        Bayes-Ball 算法判定在给定观测集 Z 时，X 与 Y 是否条件独立 (D-分离)。
        状态表示: (node, direction)，direction in {'up', 'down'}
          - 'up' 表示路径从子节点进入当前节点
          - 'down' 表示路径从父节点顺流进入当前节点
        """
        z_set = set(given or [])
        for v in {x, y} | z_set:
            if v not in self.domains:
                raise KeyError(f"未知节点: {v}")

        z_ancestors = self.ancestors_of(z_set)
        q: deque[Tuple[str, str, List[str]]] = deque()
        visited: Set[Tuple[str, str]] = set()

        for p in self.parents[x]:
            q.append((p, "up", [x, f"<- {p}"]))
        for c in self.children[x]:
            q.append((c, "down", [x, f"-> {c}"]))

        while q:
            curr, direction, trail = q.popleft()
            if curr == y:
                return {
                    "independent": False,
                    "d_separated": False,
                    "active_trail": " ".join(trail),
                }
            if (curr, direction) in visited:
                continue
            visited.add((curr, direction))

            in_z = curr in z_set
            if direction == "up" and not in_z:
                # 逆流未观测：可继续向上追溯父节点（链），也可分叉向下到子节点（分叉 Fork）
                for p in self.parents[curr]:
                    q.append((p, "up", trail + [f"<- {p}"]))
                for c in self.children[curr]:
                    q.append((c, "down", trail + [f"-> {c}"]))
            elif direction == "down":
                if not in_z:
                    # 顺流未观测：继续顺流到子节点（链 Chain）
                    for c in self.children[curr]:
                        q.append((c, "down", trail + [f"-> {c}"]))
                if curr in z_ancestors:
                    # 对撞结构 Collider (A -> curr <- B)：当 curr 或其后代被观测时激活解释消除路径！
                    for p in self.parents[curr]:
                        q.append((p, "up", trail + [f"<-[collider] {p}"]))

        return {
            "independent": True,
            "d_separated": True,
            "active_trail": None,
        }


BUILTIN_NETWORKS: Dict[str, dict] = {
    "microservice_cascade": {
        "id": "microservice_cascade",
        "name": "分布式微服务雪崩与熔断因果网",
        "description": "区分告警观测相关性与主动注入故障 do() 因果干预的生产排障信念网",
        "nodes": [
            {
                "id": "TrafficSpike",
                "label": "突发流量洪峰",
                "states": ["High", "Normal"],
                "parents": [],
                "cpt": {"High": 0.20, "Normal": 0.80},
            },
            {
                "id": "MemoryLeak",
                "label": "鉴权服务内存泄漏",
                "states": ["Yes", "No"],
                "parents": [],
                "cpt": {"Yes": 0.12, "No": 0.88},
            },
            {
                "id": "AuthLatency",
                "label": "鉴权延迟飙升",
                "states": ["High", "Low"],
                "parents": ["TrafficSpike", "MemoryLeak"],
                "cpt": {
                    "High,Yes": {"High": 0.96, "Low": 0.04},
                    "High,No": {"High": 0.72, "Low": 0.28},
                    "Normal,Yes": {"High": 0.82, "Low": 0.18},
                    "Normal,No": {"High": 0.05, "Low": 0.95},
                },
            },
            {
                "id": "DBPoolExhausted",
                "label": "连接池耗尽",
                "states": ["Yes", "No"],
                "parents": ["TrafficSpike"],
                "cpt": {
                    "High": {"Yes": 0.68, "No": 0.32},
                    "Normal": {"Yes": 0.06, "No": 0.94},
                },
            },
            {
                "id": "Gateway502",
                "label": "网关 502 激增",
                "states": ["Yes", "No"],
                "parents": ["AuthLatency", "DBPoolExhausted"],
                "cpt": {
                    "High,Yes": {"Yes": 0.97, "No": 0.03},
                    "High,No": {"Yes": 0.78, "No": 0.22},
                    "Low,Yes": {"Yes": 0.84, "No": 0.16},
                    "Low,No": {"Yes": 0.02, "No": 0.98},
                },
            },
            {
                "id": "PagerAlert",
                "label": "值班寻呼告警",
                "states": ["Triggered", "Quiet"],
                "parents": ["Gateway502"],
                "cpt": {
                    "Yes": {"Triggered": 0.94, "Quiet": 0.06},
                    "No": {"Triggered": 0.03, "Quiet": 0.97},
                },
            },
        ],
    },
    "simpson_paradox": {
        "id": "simpson_paradox",
        "name": "辛普森悖论因果混杂图解网",
        "description": "病情严重度同时影响治疗选择与康复率：观测条件概率呈现负相关，唯有 do(Treatment) 图手术揭示真实正向因果净效应",
        "nodes": [
            {
                "id": "Severity",
                "label": "初始病情严重度",
                "states": ["Mild", "Severe"],
                "parents": [],
                "cpt": {"Mild": 0.50, "Severe": 0.50},
            },
            {
                "id": "Treatment",
                "label": "治疗方案选择",
                "states": ["Drug", "Control"],
                "parents": ["Severity"],
                "cpt": {
                    "Mild": {"Drug": 0.15, "Control": 0.85},
                    "Severe": {"Drug": 0.85, "Control": 0.15},
                },
            },
            {
                "id": "Recovery",
                "label": "患者康复结果",
                "states": ["Yes", "No"],
                "parents": ["Severity", "Treatment"],
                "cpt": {
                    "Mild,Drug": {"Yes": 0.93, "No": 0.07},
                    "Mild,Control": {"Yes": 0.87, "No": 0.13},
                    "Severe,Drug": {"Yes": 0.73, "No": 0.27},
                    "Severe,Control": {"Yes": 0.69, "No": 0.31},
                },
            },
        ],
    },
    "respiratory_triage": {
        "id": "respiratory_triage",
        "name": "季节性呼吸道症状鉴别信念网",
        "description": "演示对撞节点（发热/咳嗽）被观测后，两个原本独立的病因产生 Explaining-Away 解释消除效应",
        "nodes": [
            {
                "id": "SeasonalFlu",
                "label": "流感暴露感染",
                "states": ["Present", "Absent"],
                "parents": [],
                "cpt": {"Present": 0.18, "Absent": 0.82},
            },
            {
                "id": "AllergicRhinitis",
                "label": "过敏性鼻炎发作",
                "states": ["Present", "Absent"],
                "parents": [],
                "cpt": {"Present": 0.25, "Absent": 0.75},
            },
            {
                "id": "Fever",
                "label": "高热反应",
                "states": ["Yes", "No"],
                "parents": ["SeasonalFlu"],
                "cpt": {
                    "Present": {"Yes": 0.85, "No": 0.15},
                    "Absent": {"Yes": 0.06, "No": 0.94},
                },
            },
            {
                "id": "NasalCongestion",
                "label": "鼻塞流涕",
                "states": ["Yes", "No"],
                "parents": ["SeasonalFlu", "AllergicRhinitis"],
                "cpt": {
                    "Present,Present": {"Yes": 0.96, "No": 0.04},
                    "Present,Absent": {"Yes": 0.70, "No": 0.30},
                    "Absent,Present": {"Yes": 0.88, "No": 0.12},
                    "Absent,Absent": {"Yes": 0.08, "No": 0.92},
                },
            },
            {
                "id": "RapidAntigen",
                "label": "快速抗原检测",
                "states": ["Positive", "Negative"],
                "parents": ["SeasonalFlu"],
                "cpt": {
                    "Present": {"Positive": 0.88, "Negative": 0.12},
                    "Absent": {"Positive": 0.02, "Negative": 0.98},
                },
            },
        ],
    },
}


def _parse_kv_pairs(items: Optional[List[str]]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for raw in items or []:
        if "=" not in raw:
            raise ValueError(f"参数 '{raw}' 必须采用 VAR=STATE 格式")
        k, v = raw.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOLCAT 贝叶斯信念网与 Pearl do() 因果推理引擎")
    parser.add_argument("--easter", action="store_true", help="显示 SOLCAT 隐藏署名卡")
    parser.add_argument("--list", action="store_true", help="列出内置信念网络")
    parser.add_argument("--net", default="microservice_cascade", help="内置网络 ID")
    parser.add_argument("--query", help="查询后验概率分布的目标变量")
    parser.add_argument("--obs", nargs="*", help="观测证据 VAR=STATE")
    parser.add_argument("--do", nargs="*", help="因果干预 VAR=STATE")
    parser.add_argument("--dsep", nargs=2, metavar=("X", "Y"), help="测试 X 与 Y 是否 D-分离")
    parser.add_argument("--given", nargs="*", default=[], help="D-分离给定条件集 Z")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if args.easter:
        print(SOLCAT_ASCII)
        print("  SOLCAT EASTER EGG PROTOCOL :: 相关性不等于因果性，除非你亲手执行了 do(X=x)。")
        return 0

    if args.list:
        for k, spec in BUILTIN_NETWORKS.items():
            print(f"{k:22s} | {len(spec['nodes'])} 节点 | {spec['name']}")
        return 0

    bn = BayesianNetwork(BUILTIN_NETWORKS[args.net])

    if args.dsep:
        res = bn.d_separated(args.dsep[0], args.dsep[1], args.given)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            status = "D-分离 (条件独立)" if res["independent"] else f"D-连通 (非独立，活跃路径: {res['active_trail']})"
            print(f"[{bn.name}] {args.dsep[0]} _||_ {args.dsep[1]} | {{{', '.join(args.given)}}} -> {status}")
        return 0

    obs = _parse_kv_pairs(args.obs)
    inter = _parse_kv_pairs(args.do)
    target = args.query or bn.nodes[0]
    result = bn.variable_elimination(target, evidence=obs, interventions=inter)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"=== {bn.name} :: 查询 {target} ===")
        if obs:
            print("观测证据 E:", obs)
        if inter:
            print("因果干预 do():", inter)
        for st, prob in result["posterior"].items():
            print(f"  P({target}={st}) = {prob:.4f}")
        for line in result["trace"]:
            print("  ->", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
