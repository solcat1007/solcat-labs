#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOLCAT Petri Lab — 零依赖 Petri 网并发系统建模、可达标识图搜索与死锁反例验证引擎
支持：
1. 库所/变迁网 (P/T Net)、带权有向弧与零测试抑制弧 (Inhibitor Arcs)
2. BFS 可达标识图 (Reachability Graph) 穷举搜索与有界性 (k-Boundedness) 分析
3. 死锁状态自动检测与从初始标识 M_0 出发的最短触发序列反例生成
4. 变迁准活性 (L1-Liveness / 死变迁识别) 与线性库所不变量 (P-Invariant) 恒等校验
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Dict, List, Optional, Sequence, Set, Tuple

SOLCAT_ASCII = r"""
   ____   ___  _     ____    _  _____
  / ___| / _ \| |   / ___|  / \|_   _|
  \___ \| | | | |  | |     / _ \ | |
   ___) | |_| | |__| |___ / ___ \| |
  |____/ \___/|_____\____/_/   \_\_|   :: PETRI CONCURRENCY VERIFIER v1.0 ::
"""

Marking = Tuple[int, ...]


class PetriNet:
    """支持带权弧与抑制弧的库所/变迁 Petri 网"""

    def __init__(self, spec: dict) -> None:
        self.id: str = spec.get("id", "custom")
        self.name: str = spec.get("name", "未命名 Petri 网")
        self.description: str = spec.get("description", "")

        self.places: List[str] = [p["id"] for p in spec["places"]]
        self.place_labels: Dict[str, str] = {p["id"]: p.get("label", p["id"]) for p in spec["places"]}
        self.place_index: Dict[str, int] = {pid: i for i, pid in enumerate(self.places)}
        self.initial_marking: Marking = tuple(int(p.get("tokens", 0)) for p in spec["places"])

        self.transitions: List[str] = [t["id"] for t in spec["transitions"]]
        self.trans_labels: Dict[str, str] = {t["id"]: t.get("label", t["id"]) for t in spec["transitions"]}

        self.pre: Dict[str, Dict[int, int]] = {tid: {} for tid in self.transitions}
        self.post: Dict[str, Dict[int, int]] = {tid: {} for tid in self.transitions}
        self.inhibitors: Dict[str, Set[int]] = {tid: set() for tid in self.transitions}

        for arc in spec["arcs"]:
            src, dst = arc["from"], arc["to"]
            weight = int(arc.get("weight", 1))
            kind = arc.get("type", "normal")
            if src in self.place_index and dst in self.pre:
                p_idx = self.place_index[src]
                if kind == "inhibitor":
                    self.inhibitors[dst].add(p_idx)
                else:
                    self.pre[dst][p_idx] = self.pre[dst].get(p_idx, 0) + weight
            elif src in self.post and dst in self.place_index:
                p_idx = self.place_index[dst]
                self.post[src][p_idx] = self.post[src].get(p_idx, 0) + weight
            else:
                raise ValueError(f"非法弧连接 {src} -> {dst}：Petri 网必须为库所与变迁二分图")

        self.invariants: List[dict] = list(spec.get("invariants", []))

    def marking_dict(self, m: Marking) -> Dict[str, int]:
        return {pid: m[i] for i, pid in enumerate(self.places)}

    def is_enabled(self, m: Marking, tid: str) -> bool:
        for p_idx in self.inhibitors[tid]:
            if m[p_idx] > 0:
                return False
        for p_idx, w in self.pre[tid].items():
            if m[p_idx] < w:
                return False
        return True

    def enabled_transitions(self, m: Marking) -> List[str]:
        return [tid for tid in self.transitions if self.is_enabled(m, tid)]

    def fire(self, m: Marking, tid: str) -> Marking:
        if not self.is_enabled(m, tid):
            raise ValueError(f"变迁 {tid} 在当前标识下未使能，无法激发")
        nxt = list(m)
        for p_idx, w in self.pre[tid].items():
            nxt[p_idx] -= w
        for p_idx, w in self.post[tid].items():
            nxt[p_idx] += w
        return tuple(nxt)

    def verify(self, max_states: int = 2000, token_cap: int = 64) -> dict:
        """
        BFS 遍历可达状态空间，检验死锁、k-有界性、变迁准活性与线性 P-不变量。
        """
        q: deque[Marking] = deque([self.initial_marking])
        parent_trace: Dict[Marking, Optional[Tuple[Marking, str]]] = {self.initial_marking: None}
        edges: int = 0
        fired_transitions: Set[str] = set()
        deadlock_markings: List[Marking] = []
        place_max = list(self.initial_marking)
        unbounded_witness: Optional[Dict[str, object]] = None
        invariant_violations: List[dict] = []

        # 预计算线性 P-不变量基线值 w^T * M_0
        inv_specs = []
        for inv in self.invariants:
            weights = [int(inv["weights"].get(pid, 0)) for pid in self.places]
            base_val = sum(w * tok for w, tok in zip(weights, self.initial_marking))
            inv_specs.append((inv.get("name", "P-Invariant"), weights, base_val))

        truncated = False
        while q:
            curr = q.popleft()
            for i, tok in enumerate(curr):
                if tok > place_max[i]:
                    place_max[i] = tok

            for inv_name, weights, base_val in inv_specs:
                val = sum(w * tok for w, tok in zip(weights, curr))
                if val != base_val and not invariant_violations:
                    invariant_violations.append(
                        {
                            "invariant": inv_name,
                            "expected": base_val,
                            "actual": val,
                            "marking": self.marking_dict(curr),
                        }
                    )

            enabled = self.enabled_transitions(curr)
            if not enabled:
                deadlock_markings.append(curr)
                continue

            for tid in enabled:
                fired_transitions.add(tid)
                nxt = self.fire(curr, tid)
                edges += 1
                if any(tok > token_cap for tok in nxt) and unbounded_witness is None:
                    unbounded_witness = {
                        "transition": tid,
                        "marking": self.marking_dict(nxt),
                    }
                    continue

                if nxt not in parent_trace:
                    if len(parent_trace) >= max_states:
                        truncated = True
                        continue
                    parent_trace[nxt] = (curr, tid)
                    q.append(nxt)

        first_deadlock_trace: Optional[List[str]] = None
        first_deadlock_marking: Optional[Dict[str, int]] = None
        if deadlock_markings:
            dl = deadlock_markings[0]
            first_deadlock_marking = self.marking_dict(dl)
            seq: List[str] = []
            node = dl
            while parent_trace[node] is not None:
                prev, tid = parent_trace[node]  # type: ignore[misc]
                seq.append(tid)
                node = prev
            seq.reverse()
            first_deadlock_trace = seq

        dead_transitions = [tid for tid in self.transitions if tid not in fired_transitions]
        k_bound = max(place_max) if place_max else 0

        return {
            "model_id": self.id,
            "model_name": self.name,
            "reachable_states": len(parent_trace),
            "transition_edges": edges,
            "truncated": truncated,
            "unbounded": unbounded_witness is not None,
            "unbounded_witness": unbounded_witness,
            "k_bound": k_bound,
            "is_safe_1_bounded": (unbounded_witness is None and k_bound <= 1),
            "place_bounds": {pid: place_max[i] for i, pid in enumerate(self.places)},
            "deadlock_count": len(deadlock_markings),
            "deadlock_free": len(deadlock_markings) == 0,
            "first_deadlock_trace": first_deadlock_trace,
            "first_deadlock_marking": first_deadlock_marking,
            "dead_transitions": dead_transitions,
            "all_transitions_quasi_live": len(dead_transitions) == 0,
            "invariants_hold": len(invariant_violations) == 0,
            "invariant_violations": invariant_violations,
        }


BUILTIN_MODELS: Dict[str, dict] = {
    "dining_philosophers_deadlock": {
        "id": "dining_philosophers_deadlock",
        "name": "哲学家就餐对称取叉死锁网 (3 人)",
        "description": "每位哲学家均先申请左侧餐叉再申请右侧餐叉：存在 3 步必达循环等待死锁反例",
        "places": [
            {"id": "P1_Think", "label": "哲1思考", "tokens": 1},
            {"id": "P1_HasL", "label": "哲1持左叉", "tokens": 0},
            {"id": "P1_Eat", "label": "哲1进餐", "tokens": 0},
            {"id": "P2_Think", "label": "哲2思考", "tokens": 1},
            {"id": "P2_HasL", "label": "哲2持左叉", "tokens": 0},
            {"id": "P2_Eat", "label": "哲2进餐", "tokens": 0},
            {"id": "P3_Think", "label": "哲3思考", "tokens": 1},
            {"id": "P3_HasL", "label": "哲3持左叉", "tokens": 0},
            {"id": "P3_Eat", "label": "哲3进餐", "tokens": 0},
            {"id": "Fork1", "label": "餐叉1", "tokens": 1},
            {"id": "Fork2", "label": "餐叉2", "tokens": 1},
            {"id": "Fork3", "label": "餐叉3", "tokens": 1},
        ],
        "transitions": [
            {"id": "T1_TakeL", "label": "哲1拿叉1"},
            {"id": "T1_TakeR", "label": "哲1拿叉2"},
            {"id": "T1_Put", "label": "哲1放回双叉"},
            {"id": "T2_TakeL", "label": "哲2拿叉2"},
            {"id": "T2_TakeR", "label": "哲2拿叉3"},
            {"id": "T2_Put", "label": "哲2放回双叉"},
            {"id": "T3_TakeL", "label": "哲3拿叉3"},
            {"id": "T3_TakeR", "label": "哲3拿叉1"},
            {"id": "T3_Put", "label": "哲3放回双叉"},
        ],
        "arcs": [
            {"from": "P1_Think", "to": "T1_TakeL"}, {"from": "Fork1", "to": "T1_TakeL"}, {"from": "T1_TakeL", "to": "P1_HasL"},
            {"from": "P1_HasL", "to": "T1_TakeR"}, {"from": "Fork2", "to": "T1_TakeR"}, {"from": "T1_TakeR", "to": "P1_Eat"},
            {"from": "P1_Eat", "to": "T1_Put"}, {"from": "T1_Put", "to": "P1_Think"}, {"from": "T1_Put", "to": "Fork1"}, {"from": "T1_Put", "to": "Fork2"},
            {"from": "P2_Think", "to": "T2_TakeL"}, {"from": "Fork2", "to": "T2_TakeL"}, {"from": "T2_TakeL", "to": "P2_HasL"},
            {"from": "P2_HasL", "to": "T2_TakeR"}, {"from": "Fork3", "to": "T2_TakeR"}, {"from": "T2_TakeR", "to": "P2_Eat"},
            {"from": "P2_Eat", "to": "T2_Put"}, {"from": "T2_Put", "to": "P2_Think"}, {"from": "T2_Put", "to": "Fork2"}, {"from": "T2_Put", "to": "Fork3"},
            {"from": "P3_Think", "to": "T3_TakeL"}, {"from": "Fork3", "to": "T3_TakeL"}, {"from": "T3_TakeL", "to": "P3_HasL"},
            {"from": "P3_HasL", "to": "T3_TakeR"}, {"from": "Fork1", "to": "T3_TakeR"}, {"from": "T3_TakeR", "to": "P3_Eat"},
            {"from": "P3_Eat", "to": "T3_Put"}, {"from": "T3_Put", "to": "P3_Think"}, {"from": "T3_Put", "to": "Fork3"}, {"from": "T3_Put", "to": "Fork1"},
        ],
        "invariants": [
            {"name": "餐叉总资源守恒", "weights": {"Fork1": 1, "Fork2": 1, "Fork3": 1, "P1_HasL": 1, "P2_HasL": 1, "P3_HasL": 1, "P1_Eat": 2, "P2_Eat": 2, "P3_Eat": 2}}
        ],
    },
    "dining_philosophers_fixed": {
        "id": "dining_philosophers_fixed",
        "name": "哲学家就餐资源分级破环网 (无死锁)",
        "description": "令第 3 位哲学家改为先拿编号较小的餐叉 1 再拿餐叉 3，打破循环等待，全状态空间零死锁",
        "places": [
            {"id": "P1_Think", "label": "哲1思考", "tokens": 1},
            {"id": "P1_Has1", "label": "哲1持叉1", "tokens": 0},
            {"id": "P1_Eat", "label": "哲1进餐", "tokens": 0},
            {"id": "P2_Think", "label": "哲2思考", "tokens": 1},
            {"id": "P2_Has2", "label": "哲2持叉2", "tokens": 0},
            {"id": "P2_Eat", "label": "哲2进餐", "tokens": 0},
            {"id": "P3_Think", "label": "哲3思考", "tokens": 1},
            {"id": "P3_Has1", "label": "哲3持叉1", "tokens": 0},
            {"id": "P3_Eat", "label": "哲3进餐", "tokens": 0},
            {"id": "Fork1", "label": "餐叉1", "tokens": 1},
            {"id": "Fork2", "label": "餐叉2", "tokens": 1},
            {"id": "Fork3", "label": "餐叉3", "tokens": 1},
        ],
        "transitions": [
            {"id": "T1_Take1", "label": "哲1拿叉1"},
            {"id": "T1_Take2", "label": "哲1拿叉2"},
            {"id": "T1_Put", "label": "哲1放回双叉"},
            {"id": "T2_Take2", "label": "哲2拿叉2"},
            {"id": "T2_Take3", "label": "哲2拿叉3"},
            {"id": "T2_Put", "label": "哲2放回双叉"},
            {"id": "T3_Take1", "label": "哲3先拿叉1"},
            {"id": "T3_Take3", "label": "哲3再拿叉3"},
            {"id": "T3_Put", "label": "哲3放回双叉"},
        ],
        "arcs": [
            {"from": "P1_Think", "to": "T1_Take1"}, {"from": "Fork1", "to": "T1_Take1"}, {"from": "T1_Take1", "to": "P1_Has1"},
            {"from": "P1_Has1", "to": "T1_Take2"}, {"from": "Fork2", "to": "T1_Take2"}, {"from": "T1_Take2", "to": "P1_Eat"},
            {"from": "P1_Eat", "to": "T1_Put"}, {"from": "T1_Put", "to": "P1_Think"}, {"from": "T1_Put", "to": "Fork1"}, {"from": "T1_Put", "to": "Fork2"},
            {"from": "P2_Think", "to": "T2_Take2"}, {"from": "Fork2", "to": "T2_Take2"}, {"from": "T2_Take2", "to": "P2_Has2"},
            {"from": "P2_Has2", "to": "T2_Take3"}, {"from": "Fork3", "to": "T2_Take3"}, {"from": "T2_Take3", "to": "P2_Eat"},
            {"from": "P2_Eat", "to": "T2_Put"}, {"from": "T2_Put", "to": "P2_Think"}, {"from": "T2_Put", "to": "Fork2"}, {"from": "T2_Put", "to": "Fork3"},
            {"from": "P3_Think", "to": "T3_Take1"}, {"from": "Fork1", "to": "T3_Take1"}, {"from": "T3_Take1", "to": "P3_Has1"},
            {"from": "P3_Has1", "to": "T3_Take3"}, {"from": "Fork3", "to": "T3_Take3"}, {"from": "T3_Take3", "to": "P3_Eat"},
            {"from": "P3_Eat", "to": "T3_Put"}, {"from": "T3_Put", "to": "P3_Think"}, {"from": "T3_Put", "to": "Fork3"}, {"from": "T3_Put", "to": "Fork1"},
        ],
        "invariants": [
            {"name": "餐叉总资源守恒", "weights": {"Fork1": 1, "Fork2": 1, "Fork3": 1, "P1_Has1": 1, "P2_Has2": 1, "P3_Has1": 1, "P1_Eat": 2, "P2_Eat": 2, "P3_Eat": 2}}
        ],
    },
    "bounded_producer_consumer": {
        "id": "bounded_producer_consumer",
        "name": "有界缓冲区生产者-消费者互斥同步网",
        "description": "容量 K=3 环形队列：通过互斥锁库所 Mutex 与空/满槽位信号量保证并发读写安全与零死锁",
        "places": [
            {"id": "ProdReady", "label": "生产者就绪", "tokens": 1},
            {"id": "ProdWriting", "label": "生产者写入临界区", "tokens": 0},
            {"id": "Mutex", "label": "缓冲区互斥锁", "tokens": 1},
            {"id": "EmptySlots", "label": "空闲槽位", "tokens": 3},
            {"id": "FullSlots", "label": "已填槽位", "tokens": 0},
            {"id": "ConsReady", "label": "消费者就绪", "tokens": 1},
            {"id": "ConsReading", "label": "消费者读取临界区", "tokens": 0},
        ],
        "transitions": [
            {"id": "AcquireWrite", "label": "申请空槽并加锁"},
            {"id": "ReleaseWrite", "label": "完成写入并释锁"},
            {"id": "AcquireRead", "label": "申请数据并加锁"},
            {"id": "ReleaseRead", "label": "完成消费并释锁"},
        ],
        "arcs": [
            {"from": "ProdReady", "to": "AcquireWrite"},
            {"from": "EmptySlots", "to": "AcquireWrite"},
            {"from": "Mutex", "to": "AcquireWrite"},
            {"from": "AcquireWrite", "to": "ProdWriting"},
            {"from": "ProdWriting", "to": "ReleaseWrite"},
            {"from": "ReleaseWrite", "to": "ProdReady"},
            {"from": "ReleaseWrite", "to": "Mutex"},
            {"from": "ReleaseWrite", "to": "FullSlots"},
            {"from": "ConsReady", "to": "AcquireRead"},
            {"from": "FullSlots", "to": "AcquireRead"},
            {"from": "Mutex", "to": "AcquireRead"},
            {"from": "AcquireRead", "to": "ConsReading"},
            {"from": "ConsReading", "to": "ReleaseRead"},
            {"from": "ReleaseRead", "to": "ConsReady"},
            {"from": "ReleaseRead", "to": "Mutex"},
            {"from": "ReleaseRead", "to": "EmptySlots"},
        ],
        "invariants": [
            {"name": "临界区互斥不变量", "weights": {"Mutex": 1, "ProdWriting": 1, "ConsReading": 1}},
            {"name": "缓冲区容量守恒 (K=3)", "weights": {"EmptySlots": 1, "FullSlots": 1, "ProdWriting": 1, "ConsReading": 1}},
        ],
    },
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOLCAT Petri 网并发建模与可达性死锁验证器")
    parser.add_argument("--easter", action="store_true", help="显示 SOLCAT 隐藏署名卡")
    parser.add_argument("--list", action="store_true", help="列出内置并发 Petri 网模型")
    parser.add_argument("--model", default="dining_philosophers_deadlock", help="内置模型 ID")
    parser.add_argument("--json", action="store_true", help="输出 JSON 验证报告")
    args = parser.parse_args(argv)

    if args.easter:
        print(SOLCAT_ASCII)
        print("  SOLCAT EASTER EGG PROTOCOL :: 未经可达图穷举验证的并发锁，迟早会在凌晨三点死锁。")
        return 0

    if args.list:
        for mid, spec in BUILTIN_MODELS.items():
            print(f"{mid:30s} | P={len(spec['places']):2d} T={len(spec['transitions']):2d} | {spec['name']}")
        return 0

    net = PetriNet(BUILTIN_MODELS[args.model])
    report = net.verify()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"=== {report['model_name']} ===")
        print(f"可达状态数: {report['reachable_states']} | 变迁边数: {report['transition_edges']} | k-有界: k={report['k_bound']}")
        print(f"死锁自由: {report['deadlock_free']} (死锁状态数: {report['deadlock_count']})")
        if report["first_deadlock_trace"] is not None:
            print("最短死锁反例路径:", " -> ".join(report["first_deadlock_trace"]))
        print(f"全部变迁准存活 (L1): {report['all_transitions_quasi_live']} | P-不变量恒成立: {report['invariants_hold']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
