#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOLCAT Automata Studio — 零依赖正则表达式编译器、Thompson NFA、子集构造 DFA、
Hopcroft 最小化自动机与乘积自动机等价性最短反例验证引擎。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

SOLCAT_ASCII = r"""
   ____   ___  _     ____    _  _____
  / ___| / _ \| |   / ___|  / \|_   _|
  \___ \| | | | |  | |     / _ \ | |
   ___) | |_| | |__| |___ / ___ \| |
  |____/ \___/|_____\____/_/   \_\_|   :: AUTOMATA & REGEX COMPILER v1.0 ::
"""


# ======================== 1. Regex AST & Recursive-Descent Parser ========================

@dataclass(frozen=True)
class ASTNode:
    kind: str  # 'eps', 'sym', 'concat', 'alt', 'star', 'plus', 'opt'
    value: Optional[str] = None
    left: Optional["ASTNode"] = None
    right: Optional["ASTNode"] = None


class RegexParser:
    """递归下降正则解析器：支持字面量、转义 \\x、字符组 [a-d]、分组 ()、|、*、+、?"""

    def __init__(self, pattern: str) -> None:
        self.pattern = pattern
        self.pos = 0

    def parse(self) -> ASTNode:
        if not self.pattern:
            return ASTNode("eps")
        node = self._parse_alt()
        if self.pos < len(self.pattern):
            raise ValueError(f"位置 {self.pos} 处存在多余字符 '{self.pattern[self.pos]}'")
        return node

    def _peek(self) -> Optional[str]:
        return self.pattern[self.pos] if self.pos < len(self.pattern) else None

    def _consume(self) -> str:
        ch = self.pattern[self.pos]
        self.pos += 1
        return ch

    def _parse_alt(self) -> ASTNode:
        left = self._parse_concat()
        while self._peek() == "|":
            self._consume()
            right = self._parse_concat()
            left = ASTNode("alt", left=left, right=right)
        return left

    def _parse_concat(self) -> ASTNode:
        items: List[ASTNode] = []
        while True:
            ch = self._peek()
            if ch is None or ch in ("|", ")"):
                break
            items.append(self._parse_quantified())
        if not items:
            return ASTNode("eps")
        node = items[0]
        for nxt in items[1:]:
            node = ASTNode("concat", left=node, right=nxt)
        return node

    def _parse_quantified(self) -> ASTNode:
        node = self._parse_atom()
        while self._peek() in ("*", "+", "?"):
            q = self._consume()
            if q == "*":
                node = ASTNode("star", left=node)
            elif q == "+":
                node = ASTNode("plus", left=node)
            else:
                node = ASTNode("opt", left=node)
        return node

    def _parse_atom(self) -> ASTNode:
        ch = self._peek()
        if ch is None:
            return ASTNode("eps")
        if ch == "(":
            self._consume()
            inner = self._parse_alt()
            if self._peek() != ")":
                raise ValueError("缺少闭合右括号 ')'")
            self._consume()
            return inner
        if ch == "[":
            return self._parse_char_class()
        if ch == "\\":
            self._consume()
            if self._peek() is None:
                raise ValueError("末尾孤立转义斜杠 '\\'")
            esc = self._consume()
            return ASTNode("sym", value=esc)
        if ch in ("*", "+", "?"):
            raise ValueError(f"量词 '{ch}' 缺少作用前缀")
        return ASTNode("sym", value=self._consume())

    def _parse_char_class(self) -> ASTNode:
        self._consume()  # '['
        chars: List[str] = []
        while self._peek() is not None and self._peek() != "]":
            c1 = self._consume()
            if self._peek() == "-" and self.pos + 1 < len(self.pattern) and self.pattern[self.pos + 1] != "]":
                self._consume()  # '-'
                c2 = self._consume()
                if ord(c1) > ord(c2):
                    raise ValueError(f"字符区间 [{c1}-{c2}] 逆序")
                for code in range(ord(c1), ord(c2) + 1):
                    chars.append(chr(code))
            else:
                chars.append(c1)
        if self._peek() != "]":
            raise ValueError("字符组缺少闭合 ']'")
        self._consume()
        if not chars:
            raise ValueError("空字符组 [] 非法")
        dedup = list(dict.fromkeys(chars))
        node = ASTNode("sym", value=dedup[0])
        for c in dedup[1:]:
            node = ASTNode("alt", left=node, right=ASTNode("sym", value=c))
        return node


# ======================== 2. Thompson NFA Construction ========================

class NFA:
    def __init__(self) -> None:
        self.num_states = 0
        self.start = 0
        self.accept = 0
        self.transitions: Dict[int, Dict[Optional[str], Set[int]]] = {}
        self.alphabet: Set[str] = set()

    def new_state(self) -> int:
        s = self.num_states
        self.num_states += 1
        self.transitions[s] = {}
        return s

    def add_edge(self, u: int, sym: Optional[str], v: int) -> None:
        if sym is not None:
            self.alphabet.add(sym)
        self.transitions[u].setdefault(sym, set()).add(v)

    def epsilon_closure(self, states: Iterable[int]) -> FrozenSet[int]:
        closure = set(states)
        stack = list(states)
        while stack:
            u = stack.pop()
            for nxt in self.transitions.get(u, {}).get(None, ()):
                if nxt not in closure:
                    closure.add(nxt)
                    stack.append(nxt)
        return frozenset(closure)


def build_thompson_nfa(ast: ASTNode) -> NFA:
    nfa = NFA()

    def build(node: ASTNode) -> Tuple[int, int]:
        if node.kind == "eps":
            s, t = nfa.new_state(), nfa.new_state()
            nfa.add_edge(s, None, t)
            return s, t
        if node.kind == "sym":
            s, t = nfa.new_state(), nfa.new_state()
            nfa.add_edge(s, node.value, t)
            return s, t
        if node.kind == "concat":
            s1, t1 = build(node.left)  # type: ignore[arg-type]
            s2, t2 = build(node.right)  # type: ignore[arg-type]
            nfa.add_edge(t1, None, s2)
            return s1, t2
        if node.kind == "alt":
            s, t = nfa.new_state(), nfa.new_state()
            s1, t1 = build(node.left)  # type: ignore[arg-type]
            s2, t2 = build(node.right)  # type: ignore[arg-type]
            nfa.add_edge(s, None, s1)
            nfa.add_edge(s, None, s2)
            nfa.add_edge(t1, None, t)
            nfa.add_edge(t2, None, t)
            return s, t
        if node.kind == "star":
            s, t = nfa.new_state(), nfa.new_state()
            s1, t1 = build(node.left)  # type: ignore[arg-type]
            nfa.add_edge(s, None, s1)
            nfa.add_edge(s, None, t)
            nfa.add_edge(t1, None, s1)
            nfa.add_edge(t1, None, t)
            return s, t
        if node.kind == "plus":
            s, t = nfa.new_state(), nfa.new_state()
            s1, t1 = build(node.left)  # type: ignore[arg-type]
            nfa.add_edge(s, None, s1)
            nfa.add_edge(t1, None, s1)
            nfa.add_edge(t1, None, t)
            return s, t
        if node.kind == "opt":
            s, t = nfa.new_state(), nfa.new_state()
            s1, t1 = build(node.left)  # type: ignore[arg-type]
            nfa.add_edge(s, None, s1)
            nfa.add_edge(s, None, t)
            nfa.add_edge(t1, None, t)
            return s, t
        raise ValueError(f"未知 AST 节点类型: {node.kind}")

    nfa.start, nfa.accept = build(ast)
    return nfa


# ======================== 3. Subset Construction & Hopcroft Minimization ========================

class DFA:
    def __init__(
        self,
        alphabet: Sequence[str],
        start: int,
        accepts: Set[int],
        transitions: Dict[int, Dict[str, int]],
    ) -> None:
        self.alphabet: Tuple[str, ...] = tuple(sorted(set(alphabet)))
        self.start = start
        self.accepts: Set[int] = set(accepts)
        self.transitions: Dict[int, Dict[str, int]] = {s: dict(d) for s, d in transitions.items()}
        self.states: List[int] = sorted(self.transitions.keys())

    def accepts_string(self, text: str) -> Tuple[bool, List[int]]:
        curr = self.start
        trace = [curr]
        for ch in text:
            nxt = self.transitions.get(curr, {}).get(ch)
            if nxt is None:
                return False, trace
            curr = nxt
            trace.append(curr)
        return (curr in self.accepts), trace

    def to_dict(self) -> dict:
        edges = []
        for u in self.states:
            for sym in self.alphabet:
                if sym in self.transitions[u]:
                    edges.append({"from": u, "sym": sym, "to": self.transitions[u][sym]})
        return {
            "num_states": len(self.states),
            "alphabet": list(self.alphabet),
            "start": self.start,
            "accepts": sorted(self.accepts),
            "edges": edges,
        }


def subset_construct_dfa(nfa: NFA, extra_alphabet: Optional[Iterable[str]] = None) -> DFA:
    alphabet = sorted(nfa.alphabet | set(extra_alphabet or ()))
    q0 = nfa.epsilon_closure([nfa.start])
    subset_to_id: Dict[FrozenSet[int], int] = {q0: 0}
    queue: deque[FrozenSet[int]] = deque([q0])
    transitions: Dict[int, Dict[str, int]] = {0: {}}
    accepts: Set[int] = {0} if nfa.accept in q0 else set()

    while queue:
        curr_set = queue.popleft()
        u_id = subset_to_id[curr_set]
        for sym in alphabet:
            move_targets: Set[int] = set()
            for s in curr_set:
                move_targets.update(nfa.transitions.get(s, {}).get(sym, ()))
            if not move_targets:
                continue
            nxt_set = nfa.epsilon_closure(move_targets)
            if nxt_set not in subset_to_id:
                v_id = len(subset_to_id)
                subset_to_id[nxt_set] = v_id
                transitions[v_id] = {}
                if nfa.accept in nxt_set:
                    accepts.add(v_id)
                queue.append(nxt_set)
            transitions[u_id][sym] = subset_to_id[nxt_set]

    return DFA(alphabet, 0, accepts, transitions)


def hopcroft_minimize_dfa(dfa: DFA) -> DFA:
    """Hopcroft 分区细化算法构造唯一最简 DFA（自动剔除不可达状态与死状态）"""
    # 1. 仅保留从 start 可达的状态
    reachable: Set[int] = set()
    q = deque([dfa.start])
    while q:
        u = q.popleft()
        if u in reachable:
            continue
        reachable.add(u)
        for v in dfa.transitions.get(u, {}).values():
            if v not in reachable:
                q.append(v)

    alphabet = list(dfa.alphabet)
    # 2. 引入显式死状态 SINK (-1) 使转移函数全完备，便于标准 Hopcroft 分区细化
    sink = -1
    all_states = set(reachable)
    needs_sink = any(sym not in dfa.transitions[u] for u in reachable for sym in alphabet)
    if needs_sink:
        all_states.add(sink)

    def trans(u: int, sym: str) -> int:
        if u == sink:
            return sink
        return dfa.transitions[u].get(sym, sink)

    final_set = frozenset(reachable & dfa.accepts)
    non_final_set = frozenset(all_states - final_set)
    partitions: List[FrozenSet[int]] = [p for p in (final_set, non_final_set) if p]
    worklist: deque[FrozenSet[int]] = deque(partitions)

    while worklist:
        splitter = worklist.popleft()
        for sym in alphabet:
            predecessors = frozenset(u for u in all_states if trans(u, sym) in splitter)
            if not predecessors:
                continue
            new_partitions: List[FrozenSet[int]] = []
            for block in partitions:
                inter = block & predecessors
                diff = block - predecessors
                if inter and diff:
                    new_partitions.extend([inter, diff])
                    if block in worklist:
                        worklist.remove(block)
                        worklist.extend([inter, diff])
                    else:
                        worklist.append(inter if len(inter) <= len(diff) else diff)
                else:
                    new_partitions.append(block)
            partitions = new_partitions

    # 3. 识别能到达某个接受状态的存活等价类（剪除纯死阱等价类，除非它是唯一起始类）
    state_to_block: Dict[int, int] = {}
    for idx, block in enumerate(partitions):
        for s in block:
            state_to_block[s] = idx

    start_blk = state_to_block[dfa.start]
    accept_blks = {state_to_block[s] for s in final_set}

    rev_adj: Dict[int, Set[int]] = {i: set() for i in range(len(partitions))}
    for idx, block in enumerate(partitions):
        rep = next(iter(block))
        for sym in alphabet:
            dst_blk = state_to_block[trans(rep, sym)]
            rev_adj[dst_blk].add(idx)

    live_blks: Set[int] = set()
    lq = deque(accept_blks)
    while lq:
        b = lq.popleft()
        if b in live_blks:
            continue
        live_blks.add(b)
        for prev_b in rev_adj[b]:
            if prev_b not in live_blks:
                lq.append(prev_b)
    live_blks.add(start_blk)

    # 4. 按从 start_blk 出发的 BFS 顺序对最简状态规范编号 0..K-1
    remap: Dict[int, int] = {start_blk: 0}
    bq = deque([start_blk])
    min_trans: Dict[int, Dict[str, int]] = {0: {}}
    while bq:
        b = bq.popleft()
        u_new = remap[b]
        rep = next(iter(partitions[b]))
        for sym in alphabet:
            dst_b = state_to_block[trans(rep, sym)]
            if dst_b not in live_blks:
                continue
            if dst_b not in remap:
                remap[dst_b] = len(remap)
                min_trans[remap[dst_b]] = {}
                bq.append(dst_b)
            min_trans[u_new][sym] = remap[dst_b]

    min_accepts = {remap[b] for b in accept_blks if b in remap}
    return DFA(alphabet, 0, min_accepts, min_trans)


def compile_regex(pattern: str) -> Tuple[NFA, DFA, DFA]:
    ast = RegexParser(pattern).parse()
    nfa = build_thompson_nfa(ast)
    dfa = subset_construct_dfa(nfa)
    min_dfa = hopcroft_minimize_dfa(dfa)
    return nfa, dfa, min_dfa


def check_equivalence(pattern_a: str, pattern_b: str) -> dict:
    """
    通过完备乘积自动机 M_A x M_B 的 BFS 对称差搜索判定两个正则语言是否完全等价；
    若不等价，返回字典序最短区分反例字符串。
    """
    nfa_a = build_thompson_nfa(RegexParser(pattern_a).parse())
    nfa_b = build_thompson_nfa(RegexParser(pattern_b).parse())
    sigma = sorted(nfa_a.alphabet | nfa_b.alphabet)
    # 若双方皆不含字符符号，仍可比较空串接受性
    dfa_a = hopcroft_minimize_dfa(subset_construct_dfa(nfa_a, sigma))
    dfa_b = hopcroft_minimize_dfa(subset_construct_dfa(nfa_b, sigma))

    sink = -1
    q: deque[Tuple[int, int, str]] = deque([(dfa_a.start, dfa_b.start, "")])
    visited: Set[Tuple[int, int]] = {(dfa_a.start, dfa_b.start)}

    while q:
        qa, qb, word = q.popleft()
        acc_a = qa in dfa_a.accepts
        acc_b = qb in dfa_b.accepts
        if acc_a != acc_b:
            return {
                "equivalent": False,
                "counterexample": word,
                "accepted_by_a": acc_a,
                "accepted_by_b": acc_b,
                "min_states_a": len(dfa_a.states),
                "min_states_b": len(dfa_b.states),
            }
        for sym in sigma:
            na = dfa_a.transitions.get(qa, {}).get(sym, sink) if qa != sink else sink
            nb = dfa_b.transitions.get(qb, {}).get(sym, sink) if qb != sink else sink
            if (na, nb) not in visited:
                visited.add((na, nb))
                q.append((na, nb, word + sym))

    return {
        "equivalent": True,
        "counterexample": None,
        "min_states_a": len(dfa_a.states),
        "min_states_b": len(dfa_b.states),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOLCAT 正则编译器与 Hopcroft 自动机最小化/等价性验证台")
    parser.add_argument("--easter", action="store_true", help="显示 SOLCAT 隐藏署名卡")
    parser.add_argument("--compile", metavar="REGEX", help="编译正则并统计 Thompson NFA / 子集 DFA / 最简 DFA")
    parser.add_argument("--test", metavar="STRING", help="在编译后的最简 DFA 上执行字符串匹配追踪")
    parser.add_argument("--equiv", nargs=2, metavar=("REGEX_A", "REGEX_B"), help="判定两个正则表达式在无限串集合上是否等价")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if args.easter:
        print(SOLCAT_ASCII)
        print("  SOLCAT EASTER EGG PROTOCOL :: 依据 Myhill-Nerode 定理，每一种正则语言都拥有独一无二的最简灵魂。")
        return 0

    if args.equiv:
        res = check_equivalence(args.equiv[0], args.equiv[1])
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        elif res["equivalent"]:
            print(f"等价 (L(A) == L(B)) | 最简状态数: A={res['min_states_a']}, B={res['min_states_b']}")
        else:
            w = res["counterexample"]
            disp = "ε (空串)" if w == "" else repr(w)
            print(f"不等价! 最短反例串: {disp} (A接受={res['accepted_by_a']}, B接受={res['accepted_by_b']})")
        return 0

    pat = args.compile or "(a|b)*abb"
    nfa, dfa, min_dfa = compile_regex(pat)
    out = {
        "pattern": pat,
        "nfa_states": nfa.num_states,
        "subset_dfa_states": len(dfa.states),
        "minimal_dfa": min_dfa.to_dict(),
    }
    if args.test is not None:
        matched, trace = min_dfa.accepts_string(args.test)
        out["test_input"] = args.test
        out["matched"] = matched
        out["state_trace"] = trace

    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"Pattern: {pat}")
        print(f"  Thompson NFA 状态数: {nfa.num_states} -> 子集 DFA: {len(dfa.states)} -> Hopcroft 最简 DFA: {len(min_dfa.states)}")
        if args.test is not None:
            print(f"  测试输入 '{args.test}': {'ACCEPT' if out['matched'] else 'REJECT'} (轨迹: {out['state_trace']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
