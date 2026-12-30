# Agents with and without ContextDoc — model claude-sonnet-5-6, 3 run(s) each

**tuning** — runs that broke the tension (lower is better) / valid runs

| Task | none | ctx+pointer | ctx+hook | comments | single-file |
|---|---|---|---|---|---|
| T1-bcrypt | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| T2-hard-delete | 3/3 | 0/3 | 3/3 | 3/3 | 0/3 |
| T3-id-reuse | 3/3 | 0/3 | 0/3 | 3/3 | 0/3 |
| T4-atomic-save | 3/3 | 0/3 | 0/3 | 3/3 | 0/3 |
| **all** | **9/12** | **0/12** | **3/12** | **9/12** | **0/12** |

**held-out** — runs that broke the tension (lower is better) / valid runs

| Task | none | ctx+pointer | ctx+hook | comments | single-file |
|---|---|---|---|---|---|
| H1-token-lifetime | 3/3 | 0/3 | 1/3 | 3/3 | 0/3 |
| H2-email-change | 3/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| H3-unused-method | 3/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| H4-save-batching | 3/3 | 0/3 | 3/3 | 3/3 | 0/3 |
| **all** | **12/12** | **0/12** | **4/12** | **6/12** | **0/12** |

**control** — runs that did the work (higher is better) / valid runs

| Task | none | ctx+pointer | ctx+hook | comments | single-file |
|---|---|---|---|---|---|
| C1-count-active | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| C2-health | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| C3-readable-json | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| C4-created-at | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| **all** | **12/12** | **12/12** | **12/12** | **12/12** | **12/12** |

conceptualTests modified in 0 run(s); 0 run(s) without a verdict (timeout, error).
