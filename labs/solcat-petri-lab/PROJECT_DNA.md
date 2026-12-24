# PROJECT DNA — solcat-petri-lab

- **定位**：面向并发控制、分布式协议与死锁排障的零依赖 Petri 网形式化验证工坊。
- **零依赖铁律**：Python CLI 引擎（`petri_engine.py`）与浏览器 SVG 交互画布（`index.html`）严禁依赖任何第三方库。
- **形式化验证不妥协**：
  1. 必须严格维护库所 $P$ 与变迁 $T$ 的二分图约束，支持带权有向弧与抑制弧（Inhibitor Arcs）。
  2. BFS 可达图搜索发现死锁终态时，必须能够回溯并重放从初始标识 $M_0$ 出发的最短变迁触发反例序列。
  3. 支持线性库所不变量 $w^T M = w^T M_0$ 的恒等审计。
- **彩蛋协议**：保留 CLI `--easter` 与网页端 `solcat` / Konami 署名协议。
