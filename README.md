# SOLCAT 推理实验室合集（solcat-labs）

> 本仓库收拢原 8 个独立 `solcat-*` 实验工具仓库的全部文件（含源码、测试、依赖声明、CI 配置、LICENSE），按 `labs/<仓库名>/` 原样保存，逐字节校验一致。原独立仓库已删除。

| 实验工具 | 说明 | 文件数 | 原仓库 |
| :--- | :--- | ---: | :--- |
| [solcat-automata-studio](labs/solcat-automata-studio/) | 🔤 SOLCAT 正则编译器与 Hopcroft 最简自动机工作台 — Thompson NFA · 子集 DFA · 乘积自动机等价性证明与最短反例生成 | 8 | [solcat-automata-studio](https://github.com/solcat1007/solcat-automata-studio) |
| [solcat-bayes-net](labs/solcat-bayes-net/) | 🧬 SOLCAT 贝叶斯信念网与 Pearl do() 因果推理实验室 — 变量消元精确推断 · 图手术干预对比 · Bayes-Ball 条件独立性探针 | 8 | [solcat-bayes-net](https://github.com/solcat1007/solcat-bayes-net) |
| [solcat-csp-vis](labs/solcat-csp-vis/) | 🟩 SOLCAT 约束满足 (CSP) AC-3 弧相容与 MRV 回溯求解工坊 — 候选域微格实时剪枝 · MAC 动态传播 · 数独/排考/地图着色对拍 | 8 | [solcat-csp-vis](https://github.com/solcat1007/solcat-csp-vis) |
| [solcat-expert-mcp](labs/solcat-expert-mcp/) | 🔌 SOLCAT 专家系统零依赖 MCP Server — 让 Claude Code / Cursor / AI Agent 调用确定性正向/反向链推理、MYCIN 置信度合成与知识库静态审计 | 13 | [solcat-expert-mcp](https://github.com/solcat1007/solcat-expert-mcp) |
| [solcat-kb-audit](labs/solcat-kb-audit/) | 🔍 SOLCAT 产生式知识库静态一致性审计器 — 循环依赖环检测 · 矛盾死规则识别 · CF 越界校验 · 交互式 DAG 拓扑可视化 | 9 | [solcat-kb-audit](https://github.com/solcat1007/solcat-kb-audit) |
| [solcat-petri-lab](labs/solcat-petri-lab/) | ⚙️ SOLCAT Petri 网并发建模与死锁可达性验证台 — BFS 可达图搜索 · 最短死锁反例重放 · 抑制弧与线性 P-不变量审计 | 8 | [solcat-petri-lab](https://github.com/solcat1007/solcat-petri-lab) |
| [solcat-rete-viz](labs/solcat-rete-viz/) | 🕸️ SOLCAT Rete 网络模式匹配与增量推理编译实验室 — Alpha/Beta 节点共享 · 增量事实断言与撤回 · 实时 SVG 记忆网可视化 | 7 | [solcat-rete-viz](https://github.com/solcat1007/solcat-rete-viz) |
| [solcat-sat-lab](labs/solcat-sat-lab/) | 🧩 SOLCAT 布尔可满足性 (DPLL) 与约束归约可视化实验室 — 单元传播 · 纯文字消除 · N 皇后与图着色 CNF 编码 · 逐步回溯调试台 | 7 | [solcat-sat-lab](https://github.com/solcat1007/solcat-sat-lab) |

## 目录结构

```
solcat-labs/
├── README.md          本索引
└── labs/
    ├── solcat-automata-studio/   自动机实验
    ├── solcat-bayes-net/         贝叶斯网络
    ├── solcat-csp-vis/           约束满足问题
    ├── solcat-expert-mcp/        MCP 服务与知识库审计
    ├── solcat-kb-audit/          知识库质量审计
    ├── solcat-petri-lab/         Petri 网实验
    ├── solcat-rete-viz/          Rete 算法可视化
    └── solcat-sat-lab/           SAT 求解器
```

各子目录保留原有的 `README.md`、`pyproject.toml`、`tests/` 与 LICENSE，可独立阅读或复制出去运行。此合集的 CI 工作流仅作历史归档保留，不在子目录触发。
