# -*- coding: utf-8 -*-
"""端到端测试 SOLCAT Expert MCP Server（直接调用与真实 stdio JSON-RPC 2.0 子进程握手）"""
import json
import subprocess
import sys
import unittest
from solcat_mcp.server import call_tool, handle_rpc_message


class TestSolcatExpertMCP(unittest.TestCase):
    def test_list_and_forward_infer(self):
        kbs = call_tool("list_knowledge_bases", {})
        ids = {x["id"] for x in kbs["knowledge_bases"]}
        self.assertIn("computer_diagnosis", ids)
        self.assertIn("devops_triage", ids)

        res = call_tool(
            "forward_infer",
            {
                "kb": "devops_triage",
                "facts": {
                    "API延迟飙升": "是",
                    "DB连接池打满": "是",
                    "存在全表扫描慢SQL": "是",
                },
            },
        )
        concl_map = {c["key"]: c for c in res["conclusions"]}
        self.assertIn("根因结论", concl_map)
        self.assertEqual(concl_map["根因结论"]["value"], "缺失索引慢SQL拖垮连接池")
        self.assertAlmostEqual(concl_map["根因结论"]["cf"], 0.828, places=3)
        self.assertGreaterEqual(len(res["recommendations"]), 1)

    def test_backward_prove_and_explain(self):
        proved = call_tool(
            "backward_prove",
            {
                "kb": "devops_triage",
                "goal_key": "根因结论",
                "facts": {
                    "API延迟飙升": "是",
                    "近期刚发布新版本": "是",
                },
            },
        )
        self.assertTrue(proved["proved"])

        exp = call_tool(
            "explain_conclusion",
            {
                "kb": "devops_triage",
                "facts": {"API延迟飙升": "是", "近期刚发布新版本": "是"},
                "why_key": "根因结论",
                "how_rule_id": "OPS-03",
            },
        )
        self.assertTrue(any("根因结论" in line for line in exp["why"]))
        self.assertTrue(len(exp["how"]) >= 1)

    def test_audit_knowledge_base_detects_defects(self):
        clean = call_tool("audit_knowledge_base", {"kb": "devops_triage"})
        self.assertTrue(clean["passed"])
        self.assertEqual(clean["error_count"], 0)

        bad_kb = {
            "name": "带环测试库",
            "rules": [
                {"id": "R1", "conditions": [{"key": "A", "op": "==", "value": 1}], "actions": [{"key": "B", "value": 1}], "cf": 0.9},
                {"id": "R2", "conditions": [{"key": "B", "op": "==", "value": 1}], "actions": [{"key": "A", "value": 1}], "cf": 0.9},
            ],
        }
        bad_rep = call_tool("audit_knowledge_base", {"kb_json": bad_kb})
        self.assertFalse(bad_rep["passed"])
        self.assertGreaterEqual(bad_rep["error_count"], 1)

    def test_matrix_kb_dir_discovery(self):
        import os, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            exp_dir = Path(tmp) / "experts" / "drone"
            exp_dir.mkdir(parents=True)
            sample = Path(__file__).resolve().parent.parent / "solcat_mcp" / "kbs" / "devops_triage.json"
            (exp_dir / "kb.json").write_text(sample.read_text(encoding="utf-8"), encoding="utf-8")
            res = call_tool("list_knowledge_bases", {"kb_dir": tmp})
            ids = {x["id"] for x in res["knowledge_bases"]}
            self.assertIn("drone", ids)

    def test_stdio_jsonrpc_handshake_and_tool_call(self):
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "forward_infer",
                    "arguments": {
                        "kb": "computer_diagnosis",
                        "facts": {"电源指示灯": "灭", "风扇转动": "否", "插座有电": "是"},
                    },
                },
            },
        ]
        stdin_payload = "\n".join(json.dumps(m, ensure_ascii=False) for m in messages) + "\n"
        proc = subprocess.run(
            [sys.executable, "-m", "solcat_mcp.server"],
            input=stdin_payload.encode("utf-8"),
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
        lines = [json.loads(line) for line in proc.stdout.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "solcat-expert-mcp")
        self.assertEqual(len(lines[1]["result"]["tools"]), 5)
        call_res = json.loads(lines[2]["result"]["content"][0]["text"])
        self.assertTrue(any("PSU" in str(c["value"]) or "电源" in str(c["value"]) for c in call_res["conclusions"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
