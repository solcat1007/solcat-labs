# SOLCAT SAT Lab — 布尔可满足性 (DPLL) 与约束归约可视化实验室

[![CI](https://github.com/solcat1007/solcat-sat-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/solcat1007/solcat-sat-lab/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-success)
![License](https://img.shields.io/badge/license-MIT-green)

> **在线交互式 DPLL 调试实验室**：[https://solcat1007.github.io/solcat-sat-lab/](https://solcat1007.github.io/solcat-sat-lab/)

如果说 `expert-system` 关注的是带 MYCIN 不确定性证据的产生式规则推理，那么 **`solcat-sat-lab`** 则是它的精确符号对偶——零依赖实现完整的 **DPLL 布尔可满足性（SAT）求解引擎**与**组合约束 CNF 编译器**，配备可单步回放单元传播与冲突回溯的网页可视化调试台。

## 核心能力

1. **完整 DPLL 符号推理内核（Python 与浏览器双端实现）**
   - 单元子句传播（`UNIT_PROP`）与纯文字消除（`PURE_LIT`）。
   - Jeroslow-Wang 单边子句权重分支启发式（`jw`）、最小子句高频优先（`moms`）与顺序分支（`first`）。
   - 完整记录每一步分支假设、空子句冲突与翻转回溯轨迹。
2. **标准 DIMACS CNF 与可读逻辑公式双解析**
   - 原生支持学术界通用的 `.cnf` DIMACS 格式，以及 `(Alice | Bob) & (~Alice | ~Bob)` 可读合取范式。
3. **内置经典 NP / 约束满足问题 CNF 编译器**
   - **N 皇后问题**（`encode_n_queens`）→ 实时解码为棋盘布局。
   - **无向图 K 着色**（`encode_graph_coloring`）→ 实时解码为 SVG 节点着色图。
   - **骑士与无赖真假话岛谜题** & **鸽巢原理 UNSAT 穷尽证伪演示**。

## 快速开始

### 1. 在线交互实验室
直接打开 [https://solcat1007.github.io/solcat-sat-lab/](https://solcat1007.github.io/solcat-sat-lab/)，点击任意一步轨迹即可回看当时所有布尔变量的部分赋值快照。

### 2. Python 命令行与库调用

```bash
pip install -e .

# 编译并求解 4 皇后问题（输出完整 DPLL 推理轨迹）
solcat-sat --nqueens 4 --trace

# 直接求解可读布尔公式
solcat-sat --formula "(~Alice | ~Bob) & (Alice) & (Bob | Alice)" --trace

# 运行单元测试（覆盖真假话谜题、鸽巢原理 UNSAT 证伪、N 皇后、K4 四团三着色不可满足）
python3 -m unittest discover -s tests -p "test_*.py" -v

# 隐藏署名彩蛋
solcat-sat --easter
```

## 姊妹项目

- **[open-problems-in-cs](https://github.com/solcat1007/open-problems-in-cs)** — 计算机科学 100 个开放问题档案库（#1 P vs NP / #11 ETH）
- **[expert-system](https://github.com/solcat1007/expert-system)** — SOLCAT 产生式专家系统内核
- **[SOLCAT 推理工坊总门户](https://solcat1007.github.io/)** — 全部公开作品在线总览

## 许可协议

MIT © 2026 SOLCAT (`solcat1007`)
