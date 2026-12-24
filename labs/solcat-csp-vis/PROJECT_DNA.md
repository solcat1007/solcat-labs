# PROJECT DNA — solcat-csp-vis

- **定位**：与布尔可满足性引擎 `solcat-sat-lab` 互补的有限域约束规划（Constraint Programming）工作台。
- **零依赖铁律**：`csp_engine.py` 与 `index.html` 均仅使用标准库与原生 DOM API。
- **核心算法保证**：
  1. Mackworth AC-3 弧相容传播必须完整维护工作队列，在候选值被剪除时自动将所有反向受影响邻居弧 $(X_k, X_i)$ 重新入队。
  2. 回溯搜索必须完整支持 MRV（最小剩余值）+ Degree 破平局、LCV（最少约束值）及 MAC（搜索中维护弧相容），且输出解必须通过 `verify_solution()` 全约束核验。
- **彩蛋协议**：保留 CLI `--easter` 与网页端 `solcat` / Konami 署名卡。
