# SOLCAT Bayes Net · 贝叶斯信念网与 Pearl `do()` 因果推理实验室

[![CI](https://github.com/solcat1007/solcat-bayes-net/actions/workflows/ci.yml/badge.svg)](https://github.com/solcat1007/solcat-bayes-net/actions/workflows/ci.yml)
![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-success)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

> **在线交互工作台**：[https://solcat1007.github.io/solcat-bayes-net/](https://solcat1007.github.io/solcat-bayes-net/)

零第三方依赖的离散**贝叶斯信念网络（Bayesian Belief Network）**与 **Judea Pearl 因果干预（`do`-calculus）**精确推理引擎，同时提供可安装的 Python CLI/库与纯静态 SVG 交互式因果实验台。

## 核心能力

1. **变量消元精确后验推断（Variable Elimination）**
   - 采用最小度（Min-Degree）启发式消元序，对任意多连通有向无环图（DAG）执行因子限制（Restriction）、张量积（Factor Product）与边缘化求和消元（Sum-Out），输出完整消元轨迹。
2. **Pearl `do(X=x)` 因果图手术与辛普森悖论消解**
   - 支持同时施加被动观测证据 $E=e$ 与主动因果干预 $do(X=x)$（在截断图 $G_{\overline{X}}$ 上切断被干预节点的所有混杂父边）。
   - 实时并排计算**观测差值** $P(Y \mid X=x_1) - P(Y \mid X=x_0)$ 与**平均因果效应（ACE）** $P(Y \mid do(X=x_1)) - P(Y \mid do(X=x_0))$，直观揭示混杂反转（Simpson's Paradox）。
3. **Bayes-Ball 线性时间 D-分离（条件独立性）探针**
   - 判定任意节点对在给定观测集合下是否满足 $X \perp\!\!\!\perp Y \mid \mathbf{Z}$，自动识别并输出对撞结构（Collider / Explaining-Away）激活路径。
4. **三套内置工程与科学因果模型**
   - `microservice_cascade`：分布式微服务雪崩排障与混沌注入对比网
   - `simpson_paradox`：辛普森悖论临床混杂因素图解网
   - `respiratory_triage`：季节性呼吸道症状鉴别与解释消除网

## 快速上手

```bash
# 列出内置因果信念网络
python bayes_engine.py --list

# 对比辛普森悖论中的被动观测 vs Pearl do() 因果干预
python bayes_engine.py --net simpson_paradox --query Recovery --obs Treatment=Drug
python bayes_engine.py --net simpson_paradox --query Recovery --do Treatment=Drug

# 执行 Bayes-Ball 条件独立性判定（对撞节点被观测后激活路径）
python bayes_engine.py --net respiratory_triage --dsep SeasonalFlu AllergicRhinitis --given NasalCongestion

# 运行完整单元测试套件（含暴力全联合分布精度对拍）
python -m unittest discover -s tests -p "test_*.py" -v
```

## 许可协议

MIT © 2026 SOLCAT (`solcat1007`)
