# SOLCAT Automata Studio · 正则编译器与 Hopcroft 最简自动机工作台

[![CI](https://github.com/solcat1007/solcat-automata-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/solcat1007/solcat-automata-studio/actions/workflows/ci.yml)
![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-success)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

> **在线交互工作台**：[https://solcat1007.github.io/solcat-automata-studio/](https://solcat1007.github.io/solcat-automata-studio/)

零第三方依赖的**正则表达式前端编译器**与**正则语言形式化等价证明引擎**。完整手写实现从递归下降 AST 解析、Thompson $\varepsilon$-NFA 构造、幂集（子集）DFA 确定化、Hopcroft 分区细化最简 DFA 到乘积自动机对称差最短反例搜索。

## 核心能力

1. **三阶段词法自动机编译流水线**
   - 支持分组 `()`、交替 `|`、连接、量词 `*` / `+` / `?`、转义符 `\x` 与字符区间 `[a-z]`。
   - 逐步统计并对比 **Thompson $\varepsilon$-NFA → 子集构造 DFA → Hopcroft 最简 DFA** 的状态压缩过程（例如龙书经典 `(a|b)*abb` 从 22 状态 NFA 精确最小化为 4 状态规范 DFA）。
2. **形式化正则等价性证明与最短反例生成**
   - 构造完备乘积自动机 $M_A \times M_B$ 并在对称差状态集 $(q_A \in F_A) \oplus (q_B \in F_B)$ 上运行广度优先搜索。
   - 若两正则表达式在无限字符串集合上等价（如 Kleene 恒等式 `(a|b)*` 与 `(a*b*)*`），给出精确数学证明；若不等价（如 `a(b|c)*` 与 `ab*|ac*`），自动生成**最短区分反例字符串**（如 `'abc'`）。
3. **浏览器端实时 SVG 自动机图与状态走步追踪**
   - 实时渲染最简 DFA 双圈接受态、自环弧与状态转移表 $\delta(q, \sigma)$，随输入串逐字符高亮状态转移轨迹。

## 快速上手

```bash
# 编译正则表达式并在最简 DFA 上追踪字符串匹配
python automata_engine.py --compile "(a|b)*abb" --test "abababb"

# 证明 Kleene 代数恒等式在无限串集上等价
python automata_engine.py --equiv "(a|b)*" "(a*b*)*"

# 检测两个近似正则的差异并生成最短反例串
python automata_engine.py --equiv "a(b|c)*" "ab*|ac*"

# 运行单元测试套件（含与 Python 标准正则引擎的交叉对拍）
python -m unittest discover -s tests -p "test_*.py" -v
```

## 许可协议

MIT © 2026 SOLCAT (`solcat1007`)
