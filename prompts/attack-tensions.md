# Prompt: Attack tensions

Use this prompt to try to break the promises a `.ctx` makes. [`review-tensions`](./review-tensions.md) checks that the code
follows each tension; this one assumes the author is wrong and looks for a concrete way around it.

---

## Prompt

```
Read `<FILE>`, `<FILE>.ctx` and `project.ctx`.

Split each tension into claims. Attack those about who may do what ("only…", "read-only", "only the owner"), how
identity or ownership is decided, validation and limits, identical responses, atomicity, data that must never leave,
order of checks. List the others in one line.

For each claim:
1. Look for a concrete path in the code that violates it: an input, a route or entry point, an order of calls,
   two concurrent requests, an error path, a caller that skips the check, data the user controls that the code trusts.
2. Found one: give the steps or the request that shows it, the lines involved, and what an attacker or a careless
   caller gains. A race argued from the code counts if you state what it assumes (isolation level, workers).
3. Found none: say in one line what you tried.
4. Two tensions that cannot both hold: CONFLICT, quoting both.

Then name at most three risks no tension mentions but the code clearly exposes.

Do not suggest fixes and do not change anything. A finding without concrete steps is not a finding.
Output: one section per claim — BROKEN (critical / high / medium / low), HOLDS or CONFLICT — a short excerpt of the
tension — steps, or what you tried.
```

---

## Example usage

> "Read `api/auth.py`, `api/auth.py.ctx` and `project.ctx`. Attack every tension about authentication and rate limits."

---

## Notes

- Severity weighs what is at stake: **critical** = account takeover, someone else's personal data at scale, bypassed
  authentication, code execution; **high** = someone else's data or actions in a single case, money or goods obtained;
  **medium** = a rule broken with limited gain or unusual timing; **low** = worth fixing, little gain
- Run it on files that touch authentication, payments, personal data or external callers, and before exposing a new
  entry point
- A broken tension can mean the code is wrong or the tension is: the human decides, as with `review-tensions`
- A tension is only as useful as it is precise. If a claim is too vague to attack ("the API is secure"), say so: it
  should be rewritten
- Inspired by the `red-team` agent of [claude-god-mode](https://github.com/Itachi-1824/claude-god-mode) (MIT): there the
  developer states the assumptions; here they are already written in `tensions`
