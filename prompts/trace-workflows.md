# Prompt: Trace workflows

Use this prompt to check that each `workflow` in a `.ctx` exists end to end in the code: every step reached from a real
entry point, in the stated order. Code that compiles and passes its unit tests can still be called by nothing.

---

## Prompt

```
Read `<FILE>.ctx` (or `project.ctx` for project-wide workflows) and the code the workflows describe.

For each item in `workflows`, follow the chain in the code, starting from the real entry point (route, command,
event handler, scheduled job, UI action):
1. For each step, name where it happens (file:line) and the call that leads to the next step.
2. A step with no code, or with code that nothing reaches from the entry point → BROKEN at that step.
3. Steps done in a different order than the workflow → OUT OF ORDER. Say whether the order matters here
   (e.g. limits before validation, lock before write).
4. Check the entry point is registered where the framework expects it (router, container, scheduler, menu).

Then say whether at least one test runs the whole chain from the entry point, not each piece in isolation.

Do not change code or the `.ctx`. Search and read: do not assume a call exists because names match.
Output: one section per workflow — CONNECTED / BROKEN at <step> / OUT OF ORDER — the chain with file:line per step —
end-to-end test: its name, or MISSING.
```

---

## Example usage

> "Read `services/order_service.py.ctx`. Trace each workflow from its HTTP route to the database write."

---

## Notes

- Run it after an agent implemented a feature across several files, before calling it done
- A workflow written as `a → b → c` is a claim about order: when the order is the point, say so in the workflow or in
  a tension, so this check can rely on it
- OUT OF ORDER is not always a bug: the code may be right and the workflow out of date (see [`sync-ctx`](./sync-ctx.md))
- Inspired by the `integration-enforcer` agent of [claude-god-mode](https://github.com/Itachi-1824/claude-god-mode) (MIT),
  rewritten around `workflows` and without tool dependencies
