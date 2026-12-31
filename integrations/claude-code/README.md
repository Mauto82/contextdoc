# ContextDoc for Claude Code

A `PreToolUse` hook that hands ContextDoc context to Claude Code without relying on instructions,
and protects `conceptualTests`. Python 3, standard library only.

| When Claude… | The hook |
|---|---|
| reads, edits or writes a source file that has a `.ctx` | adds `project.ctx` and the file's `.ctx` to Claude's context (once per session and `.ctx` version; afterwards a one-line reminder) |
| writes a source file that doesn't exist yet but has a `.ctx` (intent-first) | gives the spec |
| edits or rewrites a `.ctx` in a way that changes its `conceptualTests` | asks **you** to approve: they are the specification, and an agent must never change them to fit its code |
| reads, edits or writes any other file of the project, new ones included | adds `project.ctx` alone, once per session, unless a documented file already brought it |
| touches files outside the project | stays silent, unless the file has its own `.ctx` |

With the context, the hook tells Claude that tensions are hard constraints: when your request conflicts with one, Claude
should stop and discuss it with you before touching the code. It also tells Claude not to edit `.ctx` files without your
approval, so when a change makes a `.ctx` outdated, updating it is up to you (or ask Claude to do it).

The context arrives with the result of the call that triggered it. Usually Claude reads something first, so it has the rules
before it writes; if its very first action is a `Write`, it sees them right after and can only correct the file.

It never blocks on errors: if something goes wrong it exits without output and Claude Code carries on.

## Install

Copy `contextdoc_hook.py` into your project (e.g. `.claude/hooks/`) and add to `.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Read|Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/contextdoc_hook.py\"",
            "timeout": 30
          }
        ]
      }
    ]
  }
}
```

## Review agents

Three read-only subagents in [`agents/`](./agents/), the Claude Code versions of three [prompts](../../prompts/). They
report and never change files. They keep Bash for `git diff`, so they are read-only by their instructions, not by
their tools: don't run them in a mode that auto-approves writes.

| Agent | Prompt | What it checks |
|---|---|---|
| [`ctx-test-auditor`](./agents/ctx-test-auditor.md) | [`audit-tests`](../../prompts/audit-tests.md) | each `conceptualTests` step has a test that would fail without the rule |
| [`ctx-red-team`](./agents/ctx-red-team.md) | [`attack-tensions`](../../prompts/attack-tensions.md) | concrete ways to break the safety and correctness promises in `tensions` |
| [`ctx-workflow-tracer`](./agents/ctx-workflow-tracer.md) | [`trace-workflows`](../../prompts/trace-workflows.md) | each `workflow` is reachable end to end from a registered entry point |

Copy the ones you want into your project's `.claude/agents/` (or `~/.claude/agents/` for every project). Claude Code
uses them when a task matches their description, or when asked ("run ctx-test-auditor on `auth.py`"). Without a file,
they look at the files with a `.ctx` changed on the current branch.

The prompt is the reference: when you change one, change its agent too.

## MCP server

For agents other than Claude Code (or alongside the hook), [`tools/ctx-mcp`](../../tools/ctx-mcp/) exposes the same
context as MCP tools: `get_context`, `list_tensions`, `list_scenarios`, `check_drift`.

## Tests

`python -m pytest -q` in this folder: the hook is fed the JSON Claude Code sends to a `PreToolUse` hook.
