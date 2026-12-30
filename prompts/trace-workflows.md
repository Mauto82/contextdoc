# Prompt: Trace workflows

Use this prompt to check that each `workflow` in a `.ctx` exists end to end in the code: every step reached from a real
entry point, in the stated order. Code that compiles and passes its unit tests can still be called by nothing.

---

## Prompt

```
Read `<FILE>.ctx` (or `project.ctx` for project-wide workflows) and the code the workflows describe.

Reading a workflow: `a → b` is a sequence, `x | y` are branches to verify each. A step done by a person or outside
the system needs no code. A step computed rather than stored (a state read from another record) is derived: cite
where it is computed.

For each item in `workflows`, find every real entry point (route, command, event or message handler, scheduled job,
UI action) and follow the chain from each:
1. For each step, name where it happens (file:line) and the call that leads to the next step.
2. A step with no code, or with code that nothing reaches from the entry point → BROKEN at that step.
3. Steps done in a different order than the workflow → OUT OF ORDER. Say whether the order matters here
   (e.g. limits before validation, lock before write).
4. A check that other entry points do and this one skips → PARTIAL, naming the entry point.
5. Check the entry point is registered where the framework expects it (routing, container, message routing,
   scheduler, front-end router, menu).

Then say how far the tests go: full (from the UI or outermost entry point), API (public interface), domain (the
service called directly), or missing.

Do not change code or the `.ctx`. Search and read: do not assume a call exists because names match.
Output: one section per workflow — CONNECTED / PARTIAL / BROKEN at <step> / OUT OF ORDER — one chain per entry point
with file:line per step — tests: full / API / domain / missing. Then any defect seen along the way that is not about
reachability or order (a missing guard, wrong data).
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
