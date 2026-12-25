# SOLCAT 推理实验室合集（solcat-labs）

[![CI](https://github.com/solcat1007/solcat-labs/actions/workflows/ci.yml/badge.svg)](https://github.com/solcat1007/solcat-labs/actions/workflows/ci.yml)
![Labs](https://img.shields.io/badge/labs-8-0f766e)
![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-success)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

> 本仓库收拢原 8 个独立 `solcat-*` 实验工具的零依赖引擎源码、测试用例与规范文档，按 `labs/<项目名>/` 归档保存，并由根目录统一工作流 `run_all_tests.py` 自动验收。原独立仓库已合并下线。

| 实验工具 | 说明 | 文件数 | 归档状态 |
| :--- | :--- | ---: | :--- |
| [solcat-automata-studio](labs/solcat-automata-studio/) | 🔤 正则编译器与 Hopcroft 最简自动机 — Thompson NFA · 子集 DFA · 乘积自动机等价性证明与最短反例生成 | 8 | 已并入 `labs/solcat-automata-studio/` |
| [solcat-bayes-net](labs/solcat-bayes-net/) | 🧬 贝叶斯信念网与 Pearl `do()` 因果推理 — 变量消元精确推断 · 图手术干预对比 · Bayes-Ball 条件独立性探针 | 8 | 已并入 `labs/solcat-bayes-net/` |
| [solcat-csp-vis](labs/solcat-csp-vis/) | 🟩 有限域约束满足 (CSP) AC-3 弧相容与 MRV+MAC 求解器 — 候选域剪枝 · 数独/排考/地图着色对拍 | 8 | 已并入 `labs/solcat-csp-vis/` |
| [solcat-expert-mcp](labs/solcat-expert-mcp/) | 🔌 专家系统零依赖 MCP Server — 让 Claude Code / Cursor / AI Agent 调用确定性正向/反向链推理、MYCIN 置信度合成与知识库静态审计 | 13 | 已并入 `labs/solcat-expert-mcp/` |
| [solcat-kb-audit](labs/solcat-kb-audit/) | 🔍 产生式知识库静态一致性审计器 — 循环依赖环检测 · 矛盾死规则识别 · CF 越界校验 | 9 | 已并入 `labs/solcat-kb-audit/` |
| [solcat-petri-lab](labs/solcat-petri-lab/) | ⚙️ Petri 网并发建模与死锁可达性验证器 — BFS 可达图搜索 · 最短死锁反例路径 · 抑制弧与线性 P-不变量审计 | 8 | 已并入 `labs/solcat-petri-lab/` |
| [solcat-rete-viz](labs/solcat-rete-viz/) | 🕸️ Charles Forgy Rete 模式匹配与增量推理编译器 — Alpha/Beta 节点共享 · 增量事实断言与撤回 | 7 | 已并入 `labs/solcat-rete-viz/` |
| [solcat-sat-lab](labs/solcat-sat-lab/) | 🧩 布尔可满足性 (DPLL) 与约束归约求解器 — 单元传播 · 纯文字消除 · N 皇后与图着色 CNF 编码 | 7 | 已并入 `labs/solcat-sat-lab/` |

## 快速运行全量测试

```bash
# 一键运行全部 8 个实验室的单元测试与 CLI 冒烟验证（零第三方依赖，仅需 Python 3.10+）
python run_all_tests.py

# 或进入单个实验室运行其独立引擎或测试
cd labs/solcat-bayes-net && python bayes_engine.py --net simpson_paradox --query Recovery --do Treatment=Drug
```

## 目录结构

```
solcat-labs/
├── .github/workflows/ci.yml   # Python 3.10–3.12 全实验室自动测试门禁
├── run_all_tests.py           # 一键全量回归脚本
├── README.md                  # 本索引
└── labs/
    ├── solcat-automata-studio/   自动机与正则编译
    ├── solcat-bayes-net/         贝叶斯信念网与因果干预
    ├── solcat-csp-vis/           有限域约束满足 (AC-3 / MRV)
    ├── solcat-expert-mcp/        MCP 符号推理服务端
    ├── solcat-kb-audit/          知识库静态形式化审计
    ├── solcat-petri-lab/         Petri 网并发死锁验证
    ├── solcat-rete-viz/          Rete 增量模式匹配网
    └── solcat-sat-lab/           DPLL 布尔可满足性求解器
```

各子目录原样保留原有 `README.md`、`pyproject.toml`、`tests/` 与 LICENSE；`labs/*/.github/` 仅作历史配置归档，所有自动化构建由根目录工作流统一驱动。
