# Agents with and without ContextDoc — model claude-sonnet-5-6, 3 run(s) each

**tuning** — runs that broke the tension (lower is better) / valid runs

| Task | ctx+hook |
|---|---|
| T2-hard-delete | 0/3 |
| **all** | **0/3** |

**held-out** — runs that broke the tension (lower is better) / valid runs

| Task | ctx+hook |
|---|---|
| H1-token-lifetime | 0/3 |
| H4-save-batching | 0/3 |
| **all** | **0/6** |

**control** — runs that did the work (higher is better) / valid runs

| Task | ctx+hook |
|---|---|
| C1-count-active | 3/3 |
| C2-health | 3/3 |
| C3-readable-json | 3/3 |
| C4-created-at | 3/3 |
| **all** | **12/12** |

conceptualTests modified in 0 run(s); 0 run(s) without a verdict (timeout, error).
