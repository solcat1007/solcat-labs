# SOLCAT CSP Vis · 约束满足 (CSP) AC-3 弧相容与 MRV 回溯求解工坊

[![CI](https://github.com/solcat1007/solcat-csp-vis/actions/workflows/ci.yml/badge.svg)](https://github.com/solcat1007/solcat-csp-vis/actions/workflows/ci.yml)
![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-success)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

> **在线交互工坊**：[https://solcat1007.github.io/solcat-csp-vis/](https://solcat1007.github.io/solcat-csp-vis/)

零第三方依赖的**有限域约束满足问题（Constraint Satisfaction Problem, CSP）**求解与可视化对比实验室，完整实现 **Mackworth AC-3 弧相容传播**、**MRV（最小剩余值）+ Degree 启发式**、**LCV（最少约束值）** 以及 **MAC（搜索中动态维护弧相容）**。

## 核心能力

1. **AC-3 弧相容传播与候选微格实时剪枝**
   - 在线数独面板中，每个未解单元格实时渲染 `1..9` 候选微格（Pencil Marks），可单独执行 AC-3 观察在零猜测、零分支前提下如何消去局部不可能候选。
2. **MRV + LCV + MAC 与朴素回溯对拍基准**
   - 并排统计并对比无启发式的朴素顺序回溯（Naive Backtracking）与 `AC-3 + MRV + LCV + MAC` 在展开搜索树节点数与回溯次数上的量级差异。
3. **五套内置经典与运筹排期基准问题**
   - `sudoku_classic` / `sudoku_hard`：9×9 数独（81 变量，1620 条有向不等弧）
   - `n_queens_8`：8 皇后列与对角线互斥 CSP
   - `china_central_coloring`：中国华中及周边十省区邻接地图四着色 CSP
   - `exam_timetabling`：高校 8 门核心专业课时段硬约束与选课冲突排考 CSP

## 快速上手

```bash
# 列出内置 CSP 基准问题与约束弧规模
python csp_engine.py --list

# 对拍 8 皇后问题上朴素回溯与 MRV+LCV+MAC 的搜索节点展开数
python csp_engine.py --problem n_queens_8 --compare

# 求解高难 9x9 数独并输出 JSON 统计
python csp_engine.py --problem sudoku_hard --json

# 运行单元测试套件
python -m unittest discover -s tests -p "test_*.py" -v
```

## 许可协议

MIT © 2026 SOLCAT (`solcat1007`)
