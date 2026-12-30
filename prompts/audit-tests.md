# Prompt: Audit tests against conceptualTests

Use this prompt to check that the tests of a file really verify its `conceptualTests`, rather than only existing next to them.
Tests can pass while checking nothing: an assertion weaker than the `expect`, a mock in place of the code under test, a test
that would still pass if the rule were deleted.

---

## Prompt

```
Read `<FILE>.ctx` and the tests that cover `<FILE>`.

The source of a rule is `<FILE>` and the callers that carry part of it (a route mapping an error to a status code).

For each scenario in `conceptualTests`, and for each of its steps:
1. Find the test (file and name) that checks this step's `expect`. None → MISSING.
2. Check that the assertion verifies the `expect` itself, not something weaker: a status code without the body,
   "not null" without the value, a call count instead of the result, an in-memory object never reloaded → WEAK.
3. Only part of the `expect` is checked (one of two screens, one of two entry points) → PARTIAL.
4. Removal test: name the smallest change to the source that would break the rule this step describes (delete the
   check, invert the condition, change the limit). Would this test fail? If not → HOLLOW.
5. Otherwise → COVERED.

Then list:
- promises in `tensions` that no step describes and no test checks, with the change no test would catch;
- tests that match no step: fine if they cover a real edge case, flagged if they mock the code under test or only
  exercise trivial code.

Do not write or change tests, code or the `.ctx`. Report only.
Output: one line per step — scenario › step — COVERED / PARTIAL / WEAK / HOLLOW / MISSING — test name — for anything
but COVERED, the change you tried and why the test misses it. Then the two lists, then the count of each verdict.
```

---

## Example usage

> "Read `services/todo_service.py.ctx` and the tests in `tests/test_todo_service.py`. Audit them against `conceptualTests`."

---

## Notes

- Run it after [`generate-tests`](./generate-tests.md), or whenever an agent wrote both the code and its tests: written in
  the same context, they share the same blind spots
- The removal test is reasoned, not executed. When it matters, confirm with a mutation testing tool for your language
- MISSING is a gap in the tests, not in the `.ctx`: never remove a step because no test covers it
- A step may be covered by several tests, or one test may cover several steps: what counts is that each `expect` is
  checked by something that would fail without the rule
- Inspired by the `test-authenticator` agent of [claude-god-mode](https://github.com/Itachi-1824/claude-god-mode) (MIT),
  rewritten around `conceptualTests`
