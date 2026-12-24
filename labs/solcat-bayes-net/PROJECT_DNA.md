# PROJECT DNA — solcat-bayes-net

- **定位**：SOLCAT 推理内核家族的概率与因果双生子（与确定性/MYCIN 规则引擎 `expert-system` 互补）。
- **零外部依赖铁律**：Python 端（`bayes_engine.py`）与浏览器端（`index.html`）均仅使用标准库与原生 Web API，禁止引入 `pgmpy`、`networkx`、`numpy` 或前端打包器。
- **核心算法保证**：
  1. 变量消元法（Variable Elimination，Min-Degree 消元序）必须与全联合分布暴力枚举在 `1e-7` 精度内严格一致。
  2. Pearl `do(X=x)` 图手术必须真实切断目标节点的所有入边，不可退化为普通观测条件化。
  3. Bayes-Ball D-分离探针必须正确处理链（Chain）、分叉（Fork）与对撞激活（Collider / Explaining-Away）。
- **彩蛋协议**：保留 CLI `--easter` 与网页端 `solcat` / Konami 署名卡。
