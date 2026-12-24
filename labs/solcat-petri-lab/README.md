# SOLCAT Petri Lab · Petri 网并发建模与死锁可达性验证台

[![CI](https://github.com/solcat1007/solcat-petri-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/solcat1007/solcat-petri-lab/actions/workflows/ci.yml)
![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-success)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

> **在线交互验证台**：[https://solcat1007.github.io/solcat-petri-lab/](https://solcat1007.github.io/solcat-petri-lab/)

零第三方依赖的 **库所/变迁 Petri 网（Place/Transition Net）** 并发模拟与形式化可达状态空间验证引擎，支持带权弧、零测试抑制弧（Inhibitor Arcs）、BFS 可达图搜索、最短死锁反例生成与线性库所不变量（P-Invariant）校验。

## 核心能力

1. **二分拓扑交互模拟与抑制弧语义**
   - 精确实现前置消费 $W^-(p, t)$、后置产出 $W^+(t, p)$ 与抑制弧零令牌门控 $M(p) = 0$。
   - 在线工作台可直接点击任意使能变迁柱激发令牌流转，实时观测各库所令牌演化。
2. **BFS 可达标识图（Reachability Graph）与最短死锁反例**
   - 穷举可达状态空间 $RG(N, M_0)$，自动识别全部无使能变迁的死锁终态（Deadlock Markings），生成并支持**一键重放**从初始标识 $M_0$ 到死锁的最短触发路径 $\sigma = t_1 \to t_2 \to \dots \to t_k$。
3. **有界性、准活性与线性 P-不变量审计**
   - 计算全局 $k$-有界系数与 1-安全网（Safe Net）属性、识别从未可激发的死变迁（Dead Transitions），并在全部可达状态上校验守恒律 $w^T M = w^T M_0$。
4. **内置经典并发模型对比**
   - `dining_philosophers_deadlock`：3 哲学家对称取叉网（自动检出 3 步必达循环等待死锁反例）
   - `dining_philosophers_fixed`：资源分级非对称破环网（全状态空间验证 **0 死锁** 且全部变迁 $L_1$ 存活）
   - `bounded_producer_consumer`：容量 $K=3$ 有界缓冲区互斥同步网（验证互斥锁不变量与槽位容量守恒）

## 快速上手

```bash
# 列出内置并发 Petri 网模型
python petri_engine.py --list

# 验证对称哲学家就餐模型并打印最短死锁反例序列
python petri_engine.py --model dining_philosophers_deadlock

# 验证资源分级修复模型（零死锁）
python petri_engine.py --model dining_philosophers_fixed --json

# 运行单元测试套件
python -m unittest discover -s tests -p "test_*.py" -v
```

## 许可协议

MIT © 2026 SOLCAT (`solcat1007`)
