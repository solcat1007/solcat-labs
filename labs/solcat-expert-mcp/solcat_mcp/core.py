# -*- coding: UTF-8 -*-
"""
SOLCAT Expert System Core — 专家系统推理引擎
============================================
一个零依赖、生产级可教学专家系统内核，实现：

  • 事实库 (Working Memory)  —— 带置信度、来源、时间戳
  • 规则库 (Knowledge Base)  —— IF-THEN 产生式规则，支持置信度 CF、优先级
  • 正向链推理 (Forward Chaining) —— 数据驱动，Rete 风格逐轮扫描
  • 反向链推理 (Backward Chaining) —— 目标驱动，深度优先 + 循环检测
  • 不确定性推理 —— MYCIN 风格确定性因子 (CF) 组合算法
  • 冲突消解 —— 优先级 / 新鲜度 / 特异度 三种策略
  • 解释模块 —— 完整推理轨迹，可回答 "为什么得出这个结论"
  • 知识库导入导出 —— JSON 序列化

作者: SOLCAT
协议: SOLCAT EASTER EGG PROTOCOL v2.0 内置彩蛋
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set, Tuple


# ===================================================================
# 彩蛋协议
# ===================================================================
EGG_BANNER = r"""
  ____             _   _       _   _
 / ___|  ___  _ __| |_(_) __ _| |_| |__
 \___ \ / _ \| '__| __| |/ _` | __| '_ \
  ___) | (_) | |  | |_| | (_| | |_| | | |
 |____/ \___/|_|   \__|_|\__,_|\__|_| |_|

   SOLCAT EXPERT SYSTEM ENGINE v2.0
   "推理，是一件很酷的事。"
"""
EGG_SECRET = "SOLCAT-ES-2K26"


# ===================================================================
# 基础数据结构
# ===================================================================
class Operator(str, Enum):
    EQ = "=="
    NE = "!="
    GT = ">"
    GE = ">="
    LT = "<"
    LE = "<="
    IN = "in"
    CONTAINS = "contains"
    MATCH = "match"       # 正则匹配
    TRUE = "true"         # 事实存在即为真


@dataclass
class Fact:
    """工作记忆中的一条事实。"""
    key: str
    value: Any = True
    cf: float = 1.0                  # 确定性因子 [-1, 1]
    source: str = "user"             # 来源: user / rule:<id> / derived
    timestamp: float = field(default_factory=time.time)
    tags: Set[str] = field(default_factory=set)

    def __post_init__(self):
        self.cf = max(-1.0, min(1.0, float(self.cf)))

    def matches(self, key: str, op: Operator, target: Any) -> bool:
        if self.key != key:
            return False
        v = self.value
        try:
            if op == Operator.EQ:        return v == target
            if op == Operator.NE:        return v != target
            if op == Operator.GT:        return v > target
            if op == Operator.GE:        return v >= target
            if op == Operator.LT:        return v < target
            if op == Operator.LE:        return v <= target
            if op == Operator.IN:        return v in target
            if op == Operator.CONTAINS:  return target in v
            if op == Operator.MATCH:
                import re
                return bool(re.match(str(target), str(v)))
            if op == Operator.TRUE:      return bool(v)
        except (TypeError, ValueError):
            return False
        return False

    def to_dict(self) -> dict:
        d = asdict(self)
        d["tags"] = list(self.tags)
        return d


@dataclass
class Condition:
    """规则前置条件 ( antecedent )。"""
    key: str
    op: Operator = Operator.EQ
    value: Any = True
    required: bool = True
    # 否定条件：当 NOT (key op value) 成立时满足
    negate: bool = False

    def evaluate(self, facts: List[Fact]) -> Tuple[bool, float]:
        """返回 (是否满足, 条件置信度)。取所有匹配事实中的最大 CF。"""
        best = 0.0
        for f in facts:
            if f.matches(self.key, self.op, self.value):
                hit = abs(f.cf)
                if hit > best:
                    best = hit
        if self.negate:
            return (best == 0.0, 1.0 if best == 0.0 else 0.0)
        return (best > 0.0, best)

    def describe(self) -> str:
        neg = "非 " if self.negate else ""
        return f"{neg}{self.key} {self.op.value} {self.value!r}"

    def to_dict(self) -> dict:
        return {"key": self.key, "op": self.op.value, "value": self.value,
                "required": self.required, "negate": self.negate}

    @staticmethod
    def from_dict(d: dict) -> "Condition":
        return Condition(d["key"], Operator(d.get("op", "==")),
                         d.get("value", True), d.get("required", True),
                         d.get("negate", False))


@dataclass
class Action:
    """规则结论 ( consequent )。"""
    key: str
    value: Any = True
    cf: float = 1.0
    # 可选：结论置信度 = 条件CF * 规则CF * 此系数
    action_type: str = "assert"   # assert / recommend / warn / ask

    def describe(self) -> str:
        return f"{self.key} = {self.value!r} (CF={self.cf})"

    def to_dict(self) -> dict:
        return {"key": self.key, "value": self.value, "cf": self.cf,
                "action_type": self.action_type}

    @staticmethod
    def from_dict(d: dict) -> "Action":
        return Action(d["key"], d.get("value", True), d.get("cf", 1.0),
                      d.get("action_type", "assert"))


@dataclass
class Rule:
    """一条产生式规则。"""
    id: str
    name: str = ""
    conditions: List[Condition] = field(default_factory=list)
    actions: List[Action] = field(default_factory=list)
    cf: float = 1.0                  # 规则强度
    priority: int = 0                # 冲突消解优先级
    description: str = ""
    enabled: bool = True
    tags: Set[str] = field(default_factory=set)
    fire_count: int = 0
    last_fired: float = 0.0
    # 去重签名：同一组前置事实只触发一次，避免 CF 无限强化
    _fired_signatures: Set[str] = field(default_factory=set, repr=False, compare=False)

    def __post_init__(self):
        self.cf = max(-1.0, min(1.0, float(self.cf)))

    def evaluate(self, facts: List[Fact]) -> Tuple[bool, float]:
        """评估前置条件，返回 (是否全部满足, 组合置信度)。"""
        cfs: List[float] = []
        for cond in self.conditions:
            ok, cf = cond.evaluate(facts)
            if cond.required and not ok:
                return False, 0.0
            if ok:
                cfs.append(cf)
        if not cfs:
            return False, 0.0
        # 条件 CF 取最小值合取（保守策略）
        return True, min(cfs)

    def describe(self) -> str:
        conds = " AND ".join(c.describe() for c in self.conditions)
        acts = " ; ".join(a.describe() for a in self.actions)
        return f"[R:{self.id}] IF {conds} THEN {acts}  (规则CF={self.cf}, 优先级={self.priority})"

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name,
            "conditions": [c.to_dict() for c in self.conditions],
            "actions": [a.to_dict() for a in self.actions],
            "cf": self.cf, "priority": self.priority,
            "description": self.description, "enabled": self.enabled,
            "tags": list(self.tags), "fire_count": self.fire_count,
        }

    @staticmethod
    def from_dict(d: dict) -> "Rule":
        return Rule(
            d["id"], d.get("name", ""),
            [Condition.from_dict(c) for c in d.get("conditions", [])],
            [Action.from_dict(a) for a in d.get("actions", [])],
            d.get("cf", 1.0), d.get("priority", 0),
            d.get("description", ""), d.get("enabled", True),
            set(d.get("tags", [])),
        )


# ===================================================================
# 不确定性推理：MYCIN 确定性因子组合
# ===================================================================
class CFAlgebra:
    @staticmethod
    def combine(cf1: float, cf2: float) -> float:
        """MYCIN CF 组合公式：合并两条独立证据对同一结论的支持。"""
        if cf1 >= 0 and cf2 >= 0:
            return cf1 + cf2 - cf1 * cf2
        if cf1 < 0 and cf2 < 0:
            return cf1 + cf2 + cf1 * cf2
        # 一正一负，相互抵消
        denom = 1 - min(abs(cf1), abs(cf2))
        if denom == 0:
            return 0.0
        return (cf1 + cf2) / denom

    @staticmethod
    def conjunction(*cfs: float) -> float:
        return min(cfs) if cfs else 0.0

    @staticmethod
    def disjunction(*cfs: float) -> float:
        return max(cfs) if cfs else 0.0


# ===================================================================
# 解释追踪
# ===================================================================
@dataclass
class TraceStep:
    step: int
    kind: str                  # fire / assert / ask / goal / conclude
    rule_id: Optional[str]
    message: str
    detail: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


class Explanation:
    """推理过程解释器，支持 why / how 查询。"""
    def __init__(self):
        self.steps: List[TraceStep] = []
        self._counter = 0

    def log(self, kind: str, message: str,
            rule_id: Optional[str] = None, **detail):
        self._counter += 1
        self.steps.append(TraceStep(self._counter, kind, rule_id, message, detail))

    def why(self, fact_key: str) -> List[str]:
        """回答：为什么会得出这个事实？"""
        lines = [f"=== 为什么得到「{fact_key}」 ==="]
        for s in self.steps:
            if fact_key in s.message or fact_key in str(s.detail):
                lines.append(f"  步骤{s.step} [{s.kind}] {s.message}")
        return lines or ["  (没有找到相关推理步骤)"]

    def how(self, rule_id: str) -> List[str]:
        lines = [f"=== 规则 {rule_id} 的触发记录 ==="]
        for s in self.steps:
            if s.rule_id == rule_id:
                lines.append(f"  步骤{s.step} {s.message}")
        return lines or [f"  (规则 {rule_id} 未触发)"]

    def timeline(self) -> List[str]:
        return [f"{s.step:>3}. [{s.kind:<8}] {s.message}" for s in self.steps]

    def to_dict(self) -> List[dict]:
        return [
            {"step": s.step, "kind": s.kind, "rule_id": s.rule_id,
             "message": s.message, "detail": s.detail}
            for s in self.steps
        ]


# ===================================================================
# 冲突消解策略
# ===================================================================
class ConflictStrategy(str, Enum):
    PRIORITY = "priority"        # 高优先级优先
    RECENCY = "recency"          # 最新事实优先
    SPECIFICITY = "specificity"  # 条件多的规则优先
    RANDOM = "random"            # 随机（抽奖场景）


# ===================================================================
# 推理机
# ===================================================================
class InferenceEngine:
    """专家系统推理机：正向链 + 反向链。"""

    def __init__(self, knowledge_base: Optional["KnowledgeBase"] = None,
                 strategy: ConflictStrategy = ConflictStrategy.PRIORITY,
                 max_iterations: int = 100,
                 debug: bool = False):
        self.kb = knowledge_base or KnowledgeBase()
        self.strategy = strategy
        self.max_iterations = max_iterations
        self.debug = debug
        self.explanation = Explanation()
        self._asked: Set[str] = set()

    # ---------- 正向链 ----------
    def forward(self, facts: Optional[List[Fact]] = None,
                goal_key: Optional[str] = None) -> Dict[str, Fact]:
        """数据驱动推理。返回最终工作记忆（key -> Fact）。"""
        wm: Dict[str, Fact] = {}
        for f in (facts or []):
            self._assert(wm, f, "user", explain=False)
        self.explanation.log("start", "正向链推理开始",
                             detail={"初始事实数": len(wm),
                                     "规则数": len(self.kb.rules),
                                     "策略": self.strategy.value})

        for iteration in range(1, self.max_iterations + 1):
            agenda = []  # (score, rule, cond_cf)
            for rule in self.kb.rules:
                if not rule.enabled:
                    continue
                # 已触发且没有新事实的规则可跳过（简单去重）
                ok, cond_cf = rule.evaluate(list(wm.values()))
                if not ok:
                    continue
                if cond_cf <= 0:
                    continue
                rule._fired_signatures = getattr(rule, "_fired_signatures", set())
                sig = self._signature(rule, wm)
                if sig in rule._fired_signatures:
                    continue
                score = self._score(rule, wm, cond_cf, iteration)
                agenda.append((score, rule, cond_cf))

            if not agenda:
                self.explanation.log("stop", f"第 {iteration} 轮：无可触发规则，推理结束")
                break

            agenda.sort(key=lambda x: x[0], reverse=True)
            _, rule, cond_cf = agenda[0]
            rule._fired_signatures.add(self._signature(rule, wm))
            fired = self._fire(rule, cond_cf, wm, iteration)
            if not fired:
                self.explanation.log("stop", "无新结论产生，推理收敛")
                break

            if goal_key and goal_key in wm:
                self.explanation.log("goal", f"目标「{goal_key}」已达成，提前结束")
                break
        else:
            self.explanation.log("warn", f"达到最大迭代次数 {self.max_iterations}")

        return wm

    def _signature(self, rule: Rule, wm: Dict[str, Fact]) -> str:
        """规则前置条件的当前事实签名，用于防止同一事实组合重复触发。"""
        parts = []
        for c in rule.conditions:
            f = wm.get(c.key)
            if f is not None:
                parts.append(f"{c.key}:{f.value!r}:{round(f.cf, 4)}")
            else:
                parts.append(f"{c.key}:__none__")
        return "|".join(parts)

    def _score(self, rule: Rule, wm: Dict[str, Fact],
               cond_cf: float, iteration: int) -> float:
        if self.strategy == ConflictStrategy.PRIORITY:
            return float(rule.priority * 1000 + cond_cf)
        if self.strategy == ConflictStrategy.SPECIFICITY:
            return float(len(rule.conditions) * 1000 + rule.priority * 10 + cond_cf)
        if self.strategy == ConflictStrategy.RECENCY:
            newest = max((f.timestamp for f in wm.values()), default=0)
            return (newest - (time.time() - newest)) * 100 + rule.priority
        import random
        return random.random()

    def _fire(self, rule: Rule, cond_cf: float,
              wm: Dict[str, Fact], iteration: int) -> bool:
        self.explanation.log("fire",
                             f"第{iteration}轮触发规则 [{rule.id}] {rule.name}，"
                             f"条件CF={cond_cf:.3f}", rule_id=rule.id)
        rule.fire_count += 1
        rule.last_fired = time.time()
        changed = False
        for act in rule.actions:
            strength = cond_cf * rule.cf * act.cf
            if abs(strength) < 1e-9:
                continue
            fact = Fact(key=act.key, value=act.value, cf=strength,
                        source=f"rule:{rule.id}", tags=set(rule.tags))
            if act.action_type == "ask":
                self.explanation.log("ask", f"规则 [{rule.id}] 建议询问：{act.key}",
                                     rule_id=rule.id)
                continue
            if act.action_type == "warn":
                self.explanation.log("warn", f"⚠ 规则 [{rule.id}] 警告：{act.key}={act.value!r}",
                                     rule_id=rule.id)
            changed = self._assert(wm, fact, f"rule:{rule.id}",
                                   explain=True, rule_id=rule.id) or changed
        return changed

    def _assert(self, wm: Dict[str, Fact], fact: Fact,
                source: str, explain: bool = True,
                rule_id: Optional[str] = None) -> bool:
        """把事实写入工作记忆，使用 CF 组合合并同 key 事实。"""
        old = wm.get(fact.key)
        if old is None:
            wm[fact.key] = fact
            if explain:
                self.explanation.log(
                    "assert", f"新增事实 {fact.key}={fact.value!r} CF={fact.cf:.3f}",
                    rule_id=rule_id)
            return True
        # 同 key 不同 value：若新事实 CF 更高则替换；同 value 用 CF 组合增强
        if old.value != fact.value:
            if abs(fact.cf) > abs(old.cf) + 1e-9:
                wm[fact.key] = fact
                if explain:
                    self.explanation.log(
                        "assert",
                        f"更新事实 {fact.key}: {old.value!r}(CF={old.cf:.2f}) → "
                        f"{fact.value!r}(CF={fact.cf:.2f})", rule_id=rule_id)
                return True
            return False
        combined = CFAlgebra.combine(old.cf, fact.cf)
        if abs(combined - old.cf) < 1e-9:
            return False
        old.cf = combined
        old.timestamp = time.time()
        if explain:
            self.explanation.log(
                "assert",
                f"强化事实 {fact.key}={fact.value!r} CF={old.cf:.3f} "
                f"(合并 {fact.cf:.2f})", rule_id=rule_id)
        return True

    # ---------- 反向链 ----------
    def backward(self, goal: str, facts: Optional[List[Fact]] = None,
                 ask: Optional[Callable[[str], Any]] = None) -> Tuple[bool, float]:
        """目标驱动推理。ask 回调用于向用户询问未知事实。"""
        wm: Dict[str, Fact] = {}
        for f in (facts or []):
            self._assert(wm, f, "user", explain=False)
        self.explanation.log("goal", f"反向链推理，目标 = {goal}")
        result = self._prove(goal, wm, ask, set(), 0)
        self.explanation.log(
            "conclude",
            f"目标「{goal}」{'成立' if result[0] else '不成立'}，CF={result[1]:.3f}")
        return result

    def _prove(self, goal: str, wm: Dict[str, Fact],
               ask: Optional[Callable], visited: Set[str],
               depth: int) -> Tuple[bool, float]:
        if goal in visited:
            self.explanation.log("warn", f"检测到循环依赖：{goal}", detail={"goal": goal})
            return False, 0.0
        visited = visited | {goal}
        if goal in wm and wm[goal].cf > 0.2:
            self.explanation.log("assert", f"目标 {goal} 已在事实库中 CF={wm[goal].cf:.2f}")
            return True, wm[goal].cf

        # 找所有能推出该目标的规则
        candidate_rules = [
            r for r in self.kb.rules if r.enabled
            and any(a.key == goal for a in r.actions)
        ]
        best_cf = 0.0
        for rule in candidate_rules:
            sub_cfs = []
            all_ok = True
            for cond in rule.conditions:
                if cond.key in wm:
                    ok = cond.evaluate(list(wm.values()))[0]
                    cf = wm[cond.key].cf
                elif ask is not None and cond.key not in self._asked:
                    self._asked.add(cond.key)
                    try:
                        val = ask(cond.key)
                    except Exception:
                        val = None
                    if val is not None:
                        self._assert(wm, Fact(cond.key, val, 1.0, "user"), "user")
                        ok = cond.evaluate(list(wm.values()))[0]
                        cf = 1.0
                    else:
                        ok, cf = self._prove(cond.key, wm, ask, visited, depth + 1)
                else:
                    ok, cf = self._prove(cond.key, wm, ask, visited, depth + 1)
                if cond.required and not ok:
                    all_ok = False
                    break
                if ok:
                    sub_cfs.append(cf)
            if all_ok and sub_cfs:
                rule_cf = min(sub_cfs) * rule.cf
                best_cf = CFAlgebra.combine(best_cf, rule_cf)
                self.explanation.log(
                    "fire", f"反向链规则 [{rule.id}] 证明 {goal} CF={rule_cf:.3f}",
                    rule_id=rule.id)
        if best_cf > 0.2:
            self._assert(wm, Fact(goal, True, best_cf, "derived"), "derived")
            return True, best_cf
        return False, best_cf

    # ---------- 工具 ----------
    def get_explanation(self) -> Explanation:
        return self.explanation

    def reset(self):
        self.explanation = Explanation()
        self._asked.clear()
        for r in self.kb.rules:
            r.fire_count = 0
            r._fired_signatures = set()


# ===================================================================
# 知识库
# ===================================================================
class KnowledgeBase:
    def __init__(self, name: str = "未命名知识库", description: str = ""):
        self.name = name
        self.description = description
        self.rules: List[Rule] = []
        self.version = "1.0"
        self.author = "SOLCAT"

    def add(self, rule: Rule) -> "KnowledgeBase":
        self.rules.append(rule)
        return self

    def rule(self, rule_id: str, name: str = "", cf: float = 1.0,
             priority: int = 0, description: str = "", **kw):
        """装饰器式添加规则。"""
        def deco(fn: Callable[[], Tuple[List[Condition], List[Action]]]):
            conds, acts = fn()
            self.add(Rule(rule_id, name, conds, acts, cf, priority,
                          description, tags=kw.get("tags", set())))
            return fn
        return deco

    @staticmethod
    def condition(key: str, op=Operator.EQ, value=True,
                  required=True, negate=False) -> Condition:
        return Condition(key, op, value, required, negate)

    @staticmethod
    def action(key: str, value=True, cf=1.0, action_type="assert") -> Action:
        return Action(key, value, cf, action_type)

    def to_dict(self) -> dict:
        return {
            "name": self.name, "description": self.description,
            "version": self.version, "author": self.author,
            "rules": [r.to_dict() for r in self.rules],
            "egg": EGG_SECRET,
        }

    def to_json(self, indent=2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @staticmethod
    def from_dict(d: dict) -> "KnowledgeBase":
        kb = KnowledgeBase(d.get("name", ""), d.get("description", ""))
        kb.version = d.get("version", "1.0")
        kb.author = d.get("author", "SOLCAT")
        kb.rules = [Rule.from_dict(r) for r in d.get("rules", [])]
        return kb

    @staticmethod
    def from_json(s: str) -> "KnowledgeBase":
        return KnowledgeBase.from_dict(json.loads(s))

    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.to_json())

    @staticmethod
    def load(path: str) -> "KnowledgeBase":
        with open(path, "r", encoding="utf-8") as f:
            return KnowledgeBase.from_json(f.read())

    def __len__(self):
        return len(self.rules)

    def __repr__(self):
        return f"<KnowledgeBase '{self.name}' {len(self.rules)} rules>"


# ===================================================================
# 自测试
# ===================================================================
if __name__ == "__main__":
    print(EGG_BANNER)
    kb = KnowledgeBase("测试知识库", "验证推理引擎")
    kb.add(Rule("R1", "雨天带伞",
                [Condition("天气", Operator.EQ, "下雨")],
                [Action("带伞", True, 1.0, "recommend")], cf=0.95))
    kb.add(Rule("R2", "降温加衣",
                [Condition("温度", Operator.LT, 10)],
                [Action("加衣", True, 1.0, "recommend")], cf=0.9))
    eng = InferenceEngine(kb)
    wm = eng.forward([Fact("天气", "下雨"), Fact("温度", 5)])
    print("推理结果:")
    for k, f in wm.items():
        print(f"  {k} = {f.value!r}  CF={f.cf:.3f}  来源={f.source}")
    print("\n推理轨迹:")
    for line in eng.get_explanation().timeline():
        print("  " + line)
