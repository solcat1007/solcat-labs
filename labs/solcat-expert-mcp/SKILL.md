---
name: solcat-expert-mcp
description: Deterministic production-rule inference (forward/backward chaining + MYCIN certainty factors) and static knowledge-base consistency verification via the SOLCAT Expert MCP Server. Use when an AI agent needs auditable, zero-hallucination rule evaluation, root-cause diagnosis, or rule-cycle checking over kb.json files.
---

# SOLCAT Expert MCP Skill

Use `solcat-expert-mcp` whenever a task requires **deterministic multi-rule reasoning**, **MYCIN certainty-factor synthesis**, **backward-chaining proof traces**, or **static consistency auditing** of production-rule knowledge bases (`kb.json`).

## MCP Server Configuration

Add to `.mcp.json` or `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "solcat-expert": {
      "command": "python3",
      "args": ["-m", "solcat_mcp.server"]
    }
  }
}
```

## Available MCP Tools

1. `list_knowledge_bases` — Inspect built-in knowledge bases (or pass `kb_dir` to scan external `kb.json` files) and list input fact keys & operators.
2. `forward_infer` — Execute data-driven forward chaining with MYCIN CF combination (`priority` / `specificity` / `recency`), returning ranked conclusions and full firing timeline.
3. `backward_prove` — Execute goal-driven DFS backward chaining with cycle protection to prove a target key from given facts.
4. `explain_conclusion` — Query `why` a derived fact holds and `how` rules fired.
5. `audit_knowledge_base` — Run 7-pass static formal verification (`RULE_CYCLE`, `CONTRADICTORY_PREMISE`, `CF_OUT_OF_RANGE`, `SHADOWED_RULE`, etc.) on a knowledge base.
