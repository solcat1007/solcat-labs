# -*- coding: utf-8 -*-
"""solcat-kb-audit 单元测试"""
import json
import unittest
from kb_audit import audit_kb, format_report, to_mermaid


class TestKBAudit(unittest.TestCase):
    def test_clean_kb_passes(self):
        kb = {
            "name": "干净测试库",
            "rules": [
                {
                    "id": "R1",
                    "conditions": [{"key": "网络", "op": "==", "value": "连接"}],
                    "actions": [{"key": "链路状态", "value": "就绪", "cf": 1.0}],
                    "cf": 0.9,
                    "priority": 5,
                },
                {
                    "id": "R2",
                    "conditions": [{"key": "链路状态", "op": "==", "value": "就绪"}],
                    "actions": [{"key": "诊断", "value": "物理链路正常", "cf": 1.0}],
                    "cf": 0.85,
                    "priority": 4,
                },
            ],
        }
        rep = audit_kb(kb)
        self.assertTrue(rep.passed)
        self.assertEqual(rep.error_count, 0)
        self.assertEqual(rep.max_chain_depth, 2)
        self.assertEqual(rep.input_facts, ["网络"])

    def test_detects_cycle(self):
        kb = {
            "name": "循环测试库",
            "rules": [
                {
                    "id": "C1",
                    "conditions": [{"key": "A", "op": "==", "value": 1}],
                    "actions": [{"key": "B", "value": 1}],
                    "cf": 0.8,
                },
                {
                    "id": "C2",
                    "conditions": [{"key": "B", "op": "==", "value": 1}],
                    "actions": [{"key": "A", "value": 1}],
                    "cf": 0.8,
                },
            ],
        }
        rep = audit_kb(kb)
        self.assertFalse(rep.passed)
        codes = {f.code for f in rep.findings}
        self.assertIn("RULE_CYCLE", codes)

    def test_detects_contradictory_premises(self):
        kb = {
            "name": "矛盾测试库",
            "rules": [
                {
                    "id": "DEAD-1",
                    "conditions": [
                        {"key": "温度", "op": ">", "value": 90},
                        {"key": "温度", "op": "<", "value": 60},
                    ],
                    "actions": [{"key": "诊断", "value": "不可能触发"}],
                    "cf": 0.9,
                },
                {
                    "id": "DEAD-2",
                    "conditions": [
                        {"key": "状态", "op": "==", "value": "开"},
                        {"key": "状态", "op": "==", "value": "关"},
                    ],
                    "actions": [{"key": "诊断", "value": "互斥"}],
                    "cf": 0.9,
                },
            ],
        }
        rep = audit_kb(kb)
        contra = [f for f in rep.findings if f.code == "CONTRADICTORY_PREMISE"]
        self.assertEqual(len(contra), 2)

    def test_detects_duplicate_id_and_cf_bounds(self):
        kb = {
            "name": "越界测试库",
            "rules": [
                {
                    "id": "DUP-1",
                    "conditions": [{"key": "x", "op": "==", "value": 1}],
                    "actions": [{"key": "诊断", "value": "y"}],
                    "cf": 1.35,
                },
                {
                    "id": "DUP-1",
                    "conditions": [],
                    "actions": [{"key": "诊断", "value": "z"}],
                    "cf": 0.8,
                },
            ],
        }
        rep = audit_kb(kb)
        codes = {f.code for f in rep.findings}
        self.assertIn("DUP_RULE_ID", codes)
        self.assertIn("CF_OUT_OF_RANGE", codes)
        self.assertIn("EMPTY_RULE", codes)

    def test_detects_shadowed_rules_and_formats(self):
        kb = {
            "name": "遮蔽测试库",
            "rules": [
                {
                    "id": "S1",
                    "conditions": [{"key": "k", "op": "==", "value": "v"}],
                    "actions": [{"key": "诊断", "value": "甲"}],
                    "cf": 0.8,
                    "priority": 5,
                },
                {
                    "id": "S2",
                    "conditions": [{"key": "k", "op": "==", "value": "v"}],
                    "actions": [{"key": "诊断", "value": "乙"}],
                    "cf": 0.8,
                    "priority": 5,
                },
            ],
        }
        rep = audit_kb(kb)
        codes = {f.code for f in rep.findings}
        self.assertIn("SHADOWED_RULE", codes)
        js = json.loads(format_report(rep, kb, fmt="json"))
        self.assertEqual(js["warn_count"], 1)
        self.assertIn("flowchart LR", to_mermaid(kb))


if __name__ == "__main__":
    unittest.main(verbosity=2)
