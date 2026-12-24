# PROJECT DNA — solcat-automata-studio

- **定位**：形式语言与编译原理词法前端核心流水线的零依赖实现与等价性证明台。
- **零依赖铁律**：递归下降正则解析器、Thompson 构造、幂集构造、Hopcroft 最小化及乘积自动机对称差 BFS 必须完全由纯标准库 Python 与原生 JS 手写实现，严禁使用宿主 `re` / `RegExp` 替代自动机模拟。
- **数学不变量**：
  1. 对龙书经典用例 `(a|b)*abb`，Hopcroft 最简 DFA 必须收敛为精确的 4 个存活状态。
  2. `check_equivalence(R1, R2)` 若判定不等价，返回的反例字符串 $w$ 必须是所有区分串中长度最短的一个。
- **彩蛋协议**：保留 CLI `--easter` 与网页端 `solcat` / Konami 署名卡。
