# TelescopeOps-Agent

面向望远镜系统运维日志的多工具诊断 Agent。

当前阶段目标不是马上训练模型，而是先建立：

```text
可控数据
可复现评估
RAG baseline
Tool-Augmented QA
Agent 诊断轨迹
OPD 扩展路线
```

核心文档：

```text
project_plan.md
schema.md
```

项目路线：

```text
RAG -> Tool-Augmented QA -> Diagnostic Agent -> OPD Agent
```

第一周最小闭环：

```text
1. 固化 schema
2. 构造 20 个合成诊断 case
3. 写数据检查脚本
4. 写评估脚本
5. 跑 Direct baseline 和 RAG baseline
```

## 当前数据

第一版合成诊断数据：

```text
data/synthetic/cases_v0.jsonl
```

生成脚本：

```text
scripts/build_synthetic_cases.py
```

重新生成：

```bash
python3 scripts/build_synthetic_cases.py \
  --num-cases 20 \
  --seed 20260625 \
  --out data/synthetic/cases_v0.jsonl \
  --summary data/synthetic/README.md
```

数据构造原则：

```text
每个 case 都必须有 gold fault_type、affected_subsystem、evidence_ids。
每个 case 都必须包含 distractor logs，避免任务退化成关键词匹配。
第一版先追求可控和可评估，不追求真实日志复杂度。
```
