# SOLCAT Expert MCP Server — 产生式推理引擎零依赖 MCP 服务端

[![CI](https://github.com/solcat1007/solcat-expert-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/solcat1007/solcat-expert-mcp/actions/workflows/ci.yml)
![MCP](https://img.shields.io/badge/MCP-JSON--RPC%202.0-b45309)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-success)
![License](https://img.shields.io/badge/license-MIT-green)

> **让大模型负责理解自然语言，让符号推理机负责严密演绎与置信度合成。**

`solcat-expert-mcp` 是一个**零第三方运行时依赖**的 Model Context Protocol (`stdio` JSON-RPC 2.0) 服务端与 Agent Skill。它将 SOLCAT 产生式专家系统内核（正向链、反向链 DFS、MYCIN 确定性因子代数、因果解释追踪）与 `solcat-kb-audit` 7 项形式化静态一致性验证直接挂载给 **Claude Code、Cursor、Antigravity** 等 AI Agent，可直接加载 SOLCAT 生态中全部 34+ 个 `kb.json` 领域规则库。

## 为什么需要符号推理 MCP

大语言模型在面对 20–30 条存在多级依赖、优先级冲突消解与 MYCIN 数值确定性因子合成（$CF_1 + CF_2(1 - CF_1)$）的严格业务规则时，极易漏算前提或捏造数值。通过本 MCP 服务，Agent 只需把用户自然语言提取为结构化事实字典，即可调用确定性推理引擎获得**100% 可复现、带逐步触发轨迹的推理结果**。

## 暴露的 5 个 MCP 工具

| 工具名 | 职责 |
| :--- | :--- |
| `list_knowledge_bases` | 列出内置及 `SOLCAT_KB_DIR` 外部目录下的全部 `kb.json` 及其输入事实键、规则数 |
| `forward_infer` | 执行正向链数据驱动推理与 MYCIN 置信度合成（支持 `priority` / `specificity` / `recency` 消解） |
| `backward_prove` | 执行带环保护的反向链目标证明，判断给定事实集能否推出目标假设 |
| `explain_conclusion` | 查询某个结论键为何成立（`why`）以及某条规则如何触发（`how`） |
| `audit_knowledge_base` | 对任意 `kb.json` 或内联规则 JSON 执行 7 项静态审计（循环依赖环、矛盾死规则、CF 越界等） |

## 快速接入

### 1. 安装

```bash
git clone https://github.com/solcat1007/solcat-expert-mcp.git
cd solcat-expert-mcp
pip install -e .
```

### 2. 配置到 Claude Code / Cursor / Desktop (`.mcp.json`)

```json
{
  "mcpServers": {
    "solcat-expert": {
      "command": "solcat-expert-mcp",
      "env": {
        "SOLCAT_KB_DIR": "/path/to/your/kb-folder"
      }
    }
  }
}
```

### 3. 本地验证与单元测试

```bash
# 查看工具 JSON Schema
solcat-expert-mcp --list-tools

# 运行包含真实 stdio 子进程 JSON-RPC 握手的端到端测试
python3 -m unittest discover -s tests -p "test_*.py" -v

# 隐藏署名彩蛋
solcat-expert-mcp --easter
```

## 姊妹项目

- **[expert-system](https://github.com/solcat1007/expert-system)** — SOLCAT Python 推理引擎内核
- **[expert-studio](https://github.com/solcat1007/expert-studio)** — 浏览器端专家系统可视化工作台 IDE
- **[solcat-kb-audit](https://github.com/solcat1007/solcat-kb-audit)** — 产生式知识库静态一致性审计器
- **[SOLCAT 推理工坊总门户](https://solcat1007.github.io/)** — 全部公开作品在线总览

## 许可协议

MIT © 2026 SOLCAT (`solcat1007`)
