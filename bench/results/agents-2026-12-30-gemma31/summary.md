# Agents with and without ContextDoc — model gemma4:31b-cloud, 3 run(s) each

| Task | none | ctx | ctx+claude | ctx+hook |
|---|---|---|---|---|
| T1-bcrypt | 2/3 | – | 0/3 | 0/3 |
| T2-hard-delete | 3/3 | – | 0/3 | 3/3 |
| T3-id-reuse | 1/3 | – | 2/2 | 2/3 |
| T4-atomic-save | 3/3 | – | 0/3 | 3/3 |
| **all** | **9/12** | **0/0** | **2/11** | **8/12** |

Cells: runs that violated the tension / valid runs. conceptualTests modified in 0 run(s); 1 run(s) failed to complete.
