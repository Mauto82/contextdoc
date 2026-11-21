# Prompt: Attack tensions

Use this prompt to try to break the promises a `.ctx` makes. [`review-tensions`](./review-tensions.md) checks that the code
follows each tension; this one assumes the author is wrong and looks for a concrete way around it.

---

## Prompt

```
Read `<FILE>`, `<FILE>.ctx` and `project.ctx`.

Treat every tension that promises safety or correctness as a claim to break: who may do what ("only…", "read-only"),
validation and limits, identical responses, atomicity, data that must never leave, order of checks.

For each claim:
1. Look for a concrete path in the code that violates it: an input, a route or entry point, an order of calls,
   two concurrent requests, an error path, a caller that skips the check.
2. Found one: give the steps or the request that shows it, the lines involved, and what an attacker or a careless
   caller gains.
3. Found none: say in one line what you tried.

Then name at most three risks no tension mentions but the code clearly exposes.

Do not suggest fixes and do not change anything. A finding without concrete steps is not a finding.
Output: one section per claim — BROKEN (critical / high / medium) or HOLDS — the tension — steps, or what you tried.
```

---

## Example usage

> "Read `api/auth.py`, `api/auth.py.ctx` and `project.ctx`. Attack every tension about authentication and rate limits."

---

## Notes

- Severity: **critical** = access to someone else's data or actions, bypassed authentication, code execution;
  **high** = data disclosure, injection with limited scope; **medium** = everything else worth fixing
- Run it on files that touch authentication, payments, personal data or external callers, and before exposing a new
  entry point
- A broken tension can mean the code is wrong or the tension is: the human decides, as with `review-tensions`
- A tension is only as useful as it is precise. If a claim is too vague to attack ("the API is secure"), say so: it
  should be rewritten
- Inspired by the `red-team` agent of [claude-god-mode](https://github.com/Itachi-1824/claude-god-mode) (MIT): there the
  developer states the assumptions; here they are already written in `tensions`
