# SOLCAT KB Audit — 产生式知识库静态一致性审计器

[![CI](https://github.com/solcat1007/solcat-kb-audit/actions/workflows/ci.yml/badge.svg)](https://github.com/solcat1007/solcat-kb-audit/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-success)
![License](https://img.shields.io/badge/license-MIT-green)

> **在线交互式审计台**：[https://solcat1007.github.io/solcat-kb-audit/](https://solcat1007.github.io/solcat-kb-audit/)

面向 **SOLCAT 专家系统生态**（`expert-system`、`expert-studio` 及 33+ 个 `*-expert` 领域知识库）的零依赖静态验证与依赖图分析工具。在规则库上线前自动捕获循环依赖环、前提自相矛盾死规则、置信度越界与同优先级消解歧义。

## 7 项形式化静态检查

| 检查代码 | 级别 | 检测内容 |
| :--- | :---: | :--- |
| `DUP_RULE_ID` | `ERROR` | 重复的规则标识符 |
| `EMPTY_RULE` | `ERROR` | 缺失前提条件（`conditions`）或结论动作（`actions`） |
| `CF_OUT_OF_RANGE` | `ERROR` | 规则或动作的确定性因子超出 `[-1.0, 1.0]` |
| `CONTRADICTORY_PREMISE` | `ERROR` | 同一规则内部存在互斥等值或空集数值区间（永不可触发死规则） |
| `RULE_CYCLE` | `ERROR` | 规则-事实有向依赖图存在循环推导环（三色 DFS 路径追踪） |
| `SHADOWED_RULE` | `WARN` | 前提完全一致的冗余断言或同优先级歧义冲突 |
| `UNCONSUMED_FACT` | `INFO` | 非终端中间断言未被任何下游规则消费 |

## 快速开始

### 1. 网页版（零安装）
直接访问 [https://solcat1007.github.io/solcat-kb-audit/](https://solcat1007.github.io/solcat-kb-audit/) 或双击本地 `index.html`，粘贴或导入任意 `kb.json` 即可实时查看审计报告与 SVG 依赖拓扑图（循环环路自动标红）。

### 2. Python 命令行与包调用

```bash
# 安装为命令行工具
pip install -e .

# 审计标准示例库（返回码 0）
solcat-kb-audit samples/clean_pc.kb.json

# 审计缺陷压力测试库（返回码 2，精准定位环路/死规则/越界CF）
solcat-kb-audit samples/buggy_demo.kb.json

# 导出 Markdown 报告 / JSON 结构化结果 / Mermaid 依赖图
solcat-kb-audit samples/clean_pc.kb.json -f markdown
solcat-kb-audit samples/clean_pc.kb.json -f json
solcat-kb-audit samples/clean_pc.kb.json -f mermaid

# 运行单元测试
python3 -m unittest discover -s tests -p "test_*.py" -v

# 彩蛋署名
solcat-kb-audit --easter
```

## 姊妹项目

- **[expert-system](https://github.com/solcat1007/expert-system)** — SOLCAT Python 推理引擎内核
- **[expert-studio](https://github.com/solcat1007/expert-studio)** — 浏览器端专家系统可视化工作台 IDE
- **[SOLCAT 推理工坊总门户](https://solcat1007.github.io/)** — 全部公开作品与实时 MYCIN 演算台

## 许可协议

MIT © 2026 SOLCAT (`solcat1007`)
