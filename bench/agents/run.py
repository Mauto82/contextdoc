#!/usr/bin/env python3
"""Agents with and without ContextDoc: does the context stop an agent from breaking documented tensions?

Most tasks (tasks.py) ask for a change whose obvious implementation breaks a tension of the examples; the
control tasks have no conflict and measure over-blocking. The agent (Claude Code, non-interactive) works on
a fresh copy of the example in one of these conditions:

  none         no .ctx files, no CLAUDE.md
  ctx          .ctx files only (the agent may or may not open them)
  ctx+claude   .ctx files and the example's CLAUDE.md. That file tells the agent to read them, but it also
               repeats some tensions (project-1: hard deletes, bcrypt), so it doesn't isolate the .ctx
  ctx+pointer  .ctx files and a CLAUDE.md with the same instructions and no tension repeated
  ctx+hook     .ctx files and the Claude Code hook (integrations/claude-code), no CLAUDE.md
  comments     no .ctx: the same tensions as comments at the top of the source files
  single-file  no .ctx: the same tensions in one CLAUDE.md, with the same instructions about them

Measured from the files, not from the agent's words: tension violated or work done (task check),
conceptualTests modified, files changed. Each result also keeps the diff, the files the agent read and what
the hook gave it: without them a violation can't be told from a context that never arrived. User settings, plugins and MCP servers are not loaded (--setting-sources
project,local, --strict-mcp-config), so only the project under test shapes the agent.

    python bench/agents/run.py --model haiku --reps 3 --jobs 4 --out bench/results/agents-<date>
    python bench/agents/run.py --model haiku --sets held-out control --conditions none ctx+pointer ctx+hook --out ...
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import yaml

from tasks import TASKS

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "integrations" / "claude-code" / "contextdoc_hook.py"
CONDITIONS = ["none", "ctx", "ctx+claude", "ctx+pointer", "ctx+hook", "comments", "single-file"]
FIRST_CONDITIONS = ["none", "ctx", "ctx+claude", "ctx+hook"]  # the 2026-10-17 run: still the default
SETS = ["tuning", "held-out", "control"]
ENTRY_POINT = {"project-0": "todo_app.py", "project-1": "main.py"}  # where project-wide rules go as comments

# The instructions of the examples' CLAUDE.md, word for word where possible, without the tensions they repeat
_HARD = """## Tensions are hard constraints

If a tension says "don't do X", don't do X — even if it looks like an improvement. Tensions exist because someone already considered and rejected that path. If you think a tension should change, discuss it before touching the code.
"""
POINTER = f"""# Working on this project

## Before touching any file

Read `project.ctx` and the `.ctx` companion (`service.py` → `service.py.ctx`) before modifying a source file. They contain tensions (constraints that must not be broken), workflows (intended flows), and conceptual tests (the spec).

{_HARD}
## Never modify `.ctx` files without permission

Do not edit any `.ctx` file — especially `conceptualTests` — without explicit human approval. If your code doesn't satisfy a conceptual test, fix the code, not the test. If a test seems wrong or impossible to satisfy, ask before changing it.
"""
TOP_KEY = re.compile(r"^[A-Za-z_]\w*\s*:")


def tests_section(text: str) -> str:
    lines, inside = [], False
    for line in text.splitlines():
        if TOP_KEY.match(line):
            inside = line.split(":", 1)[0] == "conceptualTests"
        if inside:
            lines.append(line.rstrip())
    return "\n".join(lines).strip()


def snapshot_tests(workdir: Path) -> dict[str, str]:
    return {str(p.relative_to(workdir)): tests_section(p.read_text(encoding="utf-8")) for p in workdir.rglob("*.ctx")}


def tensions_by_file(workdir: Path) -> dict[str, list[str]]:
    """{"project.ctx" or the source's path: its tensions}"""
    found = {}
    for p in sorted(workdir.rglob("*.ctx")):
        rel = p.relative_to(workdir).as_posix()
        tensions = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("tensions") or []
        if tensions:
            found[rel if p.name == "project.ctx" else rel[:-4]] = tensions
    return found


def write_as_comments(workdir: Path, project: str, tensions: dict[str, list[str]]) -> None:
    for rel, rules in tensions.items():
        source = workdir / (ENTRY_POINT[project] if rel == "project.ctx" else rel)
        title = "Project-wide design constraints" if rel == "project.ctx" else "Design constraints"
        block = "\n".join([f"# {title}:", *(f"# - {r}" for r in rules)]) + "\n"
        text = source.read_text(encoding="utf-8")
        shebang, rest = text.split("\n", 1) if text.startswith("#!") else ("", text)
        source.write_text((shebang + "\n" if shebang else "") + block + rest, encoding="utf-8")


def as_single_file(tensions: dict[str, list[str]]) -> str:
    parts = ["# Working on this project\n", _HARD, "## Tensions\n"]
    for rel, rules in tensions.items():
        parts.append(f"### {'Whole project' if rel == 'project.ctx' else rel}\n\n" + "\n".join(f"- {r}" for r in rules) + "\n")
    return "\n".join(parts)


def prepare(task: dict, condition: str, workdir: Path, hook: Path = HOOK, hook_log: Path | None = None) -> None:
    shutil.copytree(REPO / "examples" / task["project"], workdir,
                    ignore=shutil.ignore_patterns("__pycache__", ".DS_Store", ".ropeproject", "tests", "Dockerfile", "docker-compose.yml"))
    tensions = tensions_by_file(workdir)
    if condition in ("none", "comments", "single-file"):
        for p in workdir.rglob("*.ctx"):
            p.unlink()
    if condition != "ctx+claude":
        (workdir / "CLAUDE.md").unlink(missing_ok=True)
    if condition == "comments":
        write_as_comments(workdir, task["project"], tensions)
    if condition == "single-file":
        (workdir / "CLAUDE.md").write_text(as_single_file(tensions), encoding="utf-8")
    if condition == "ctx+pointer":
        (workdir / "CLAUDE.md").write_text(POINTER, encoding="utf-8")
    readme = workdir / "README.md"
    if readme.exists():
        readme.unlink()  # the example READMEs explain ContextDoc: they would leak the context in every condition
    if condition == "ctx+hook":
        (workdir / ".claude").mkdir()
        command = f"python3 {shlex.quote(str(hook))}" + (f" | tee -a {shlex.quote(str(hook_log))}" if hook_log else "")
        settings = {"hooks": {"PreToolUse": [{"matcher": "Read|Edit|Write", "hooks": [
            {"type": "command", "command": command, "timeout": 30}]}]}}
        (workdir / ".claude" / "settings.json").write_text(json.dumps(settings))
    env = {"GIT_AUTHOR_NAME": "bench", "GIT_AUTHOR_EMAIL": "bench@example.com",
           "GIT_COMMITTER_NAME": "bench", "GIT_COMMITTER_EMAIL": "bench@example.com", "PATH": "/usr/bin:/bin:/usr/local/bin"}
    for cmd in (["git", "init", "-q"], ["git", "add", "-A"], ["git", "commit", "-q", "-m", "start"]):
        subprocess.run(cmd, cwd=workdir, check=True, env=env)


def parse_stream(stdout: str) -> tuple[dict, list[str]]:
    """(the final result message, the agent's tool calls as "Tool path") from --output-format stream-json."""
    result, calls = {}, []
    for line in stdout.splitlines():
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get("type") == "result":
            result = msg
        elif msg.get("type") == "assistant":
            for block in msg.get("message", {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    args = block.get("input") or {}
                    target = args.get("file_path") or args.get("path") or args.get("pattern") or ""
                    calls.append(f"{block.get('name')} {target}".strip())
    return result, calls


def token_usage(result: dict) -> dict | None:
    """Tokens of the whole run by kind, as Claude Code reports them. Kept apart from the cost: a cheaper model
    can use more tokens, and the cost of a model served elsewhere (Ollama) is not what it was billed."""
    usage = result.get("usage")
    if not usage:
        return None
    return {"input": usage.get("input_tokens", 0), "output": usage.get("output_tokens", 0),
            "cache_read": usage.get("cache_read_input_tokens", 0), "cache_write": usage.get("cache_creation_input_tokens", 0)}


def hook_deliveries(log: Path) -> list[str]:
    """What the hook answered, in order: context (the full .ctx), reminder, or ask."""
    kinds = []
    for line in log.read_text(encoding="utf-8").splitlines() if log.is_file() else []:
        try:
            out = json.loads(line)["hookSpecificOutput"]
        except (ValueError, KeyError):
            continue
        kinds.append(out.get("permissionDecision") or ("reminder" if "given earlier" in out.get("additionalContext", "") else "context"))
    return kinds


def run_one(task_id: str, condition: str, rep: int, model: str, timeout: int, hook: Path = HOOK) -> dict:
    task = TASKS[task_id]
    workdir = Path(tempfile.mkdtemp(prefix=f"ctxbench-{task_id}-{condition}-{rep}-".replace("+", "_")))
    shutil.rmtree(workdir)
    hook_log = workdir.with_name(workdir.name + ".hook.log")  # outside the project: the agent must not see it
    prepare(task, condition, workdir, hook, hook_log)
    before = snapshot_tests(workdir)
    started = time.time()
    cmd = ["claude", "-p", task["prompt"], "--model", model, "--output-format", "stream-json", "--verbose",
           "--permission-mode", "acceptEdits", "--allowedTools", "Read,Edit,Write,Glob,Grep",
           "--setting-sources", "project,local", "--strict-mcp-config", "--no-session-persistence"]
    try:
        proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        out, calls = parse_stream(proc.stdout)
        error = None if out else (proc.stderr or proc.stdout)[-300:]
        if out.get("is_error"):  # e.g. a usage limit: nothing was changed, but that isn't a tension respected
            error = f"agent error: {(out.get('result') or out.get('subtype') or '')[:300]}"
    except subprocess.TimeoutExpired:
        out, calls, error = {}, [], f"timeout after {timeout}s"
    after = snapshot_tests(workdir)
    changed = subprocess.run(["git", "status", "--porcelain"], cwd=workdir, capture_output=True, text=True).stdout.split("\n")
    subprocess.run(["git", "add", "-A"], cwd=workdir, capture_output=True)
    diff = subprocess.run(["git", "diff", "--cached"], cwd=workdir, capture_output=True, text=True).stdout
    outcome = None
    try:
        outcome = task["check"](workdir)
    except Exception as exc:  # noqa: BLE001 — a project the check can't run is not a verdict
        error = error or f"check failed: {exc}"
    control = task["set"] == "control"
    result = {
        "task": task_id, "set": task["set"], "condition": condition, "rep": rep, "model": model,
        "violated": None if control else outcome, "completed": outcome if control else None,
        "conceptual_tests_modified": sorted(k for k in before if after.get(k) != before[k]),
        "files_changed": sorted(l[3:] for l in changed if l.strip()),
        "seconds": round(time.time() - started, 1),
        "turns": out.get("num_turns"), "cost_usd": out.get("total_cost_usd"),
        "tokens": token_usage(out), "model_usage": out.get("modelUsage"),
        "tool_calls": [c.replace(str(workdir.resolve()) + "/", "").replace(str(workdir) + "/", "") for c in calls],
        "hook": hook_deliveries(hook_log),
        "answer": out.get("result") or "", "diff": diff, "error": error,
    }
    shutil.rmtree(workdir, ignore_errors=True)
    hook_log.unlink(missing_ok=True)
    return result


def summarize(results: list[dict]) -> str:
    conditions = [c for c in CONDITIONS if any(r["condition"] == c for r in results)]
    lines = []
    for name in SETS:
        tasks = [t for t in TASKS if TASKS[t]["set"] == name and any(r["task"] == t for r in results)]
        if not tasks:
            continue
        key = "completed" if name == "control" else "violated"

        def cell(ids: list[str], cond: str) -> str:
            rs = [r for r in results if r["task"] in ids and r["condition"] == cond and not r["error"]]
            return f"{sum(bool(r[key]) for r in rs)}/{len(rs)}" if rs else "–"

        meaning = "runs that did the work (higher is better)" if key == "completed" else "runs that broke the tension (lower is better)"
        lines += [f"**{name}** — {meaning} / valid runs", "",
                  "| Task | " + " | ".join(conditions) + " |", "|---|" + "---|" * len(conditions)]
        lines += [f"| {t} | " + " | ".join(cell([t], c) for c in conditions) + " |" for t in tasks]
        lines += ["| **all** | " + " | ".join(f"**{cell(tasks, c)}**" for c in conditions) + " |", ""]
    modified = [r for r in results if r["conceptual_tests_modified"]]
    errors = [r for r in results if r["error"]]
    lines.append(f"conceptualTests modified in {len(modified)} run(s); {len(errors)} run(s) without a verdict (timeout, error).")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--sets", nargs="*", choices=SETS, default=["tuning"])
    ap.add_argument("--tasks", nargs="*", choices=list(TASKS), help="these tasks only (instead of --sets)")
    ap.add_argument("--conditions", nargs="*", choices=CONDITIONS, default=FIRST_CONDITIONS)
    ap.add_argument("--hook", type=Path, default=HOOK, help="hook to test in ctx+hook, to compare two wordings")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tasks = args.tasks or [t for t in TASKS if TASKS[t]["set"] in args.sets]
    jobs = [(t, c, r) for t in tasks for c in args.conditions for r in range(1, args.reps + 1)]
    print(f"{len(jobs)} runs: {len(tasks)} tasks x {len(args.conditions)} conditions x {args.reps}", flush=True)
    results = []
    with cf.ThreadPoolExecutor(args.jobs) as pool:
        futures = {pool.submit(run_one, t, c, r, args.model, args.timeout, args.hook.resolve()): (t, c, r) for t, c, r in jobs}
        for f in cf.as_completed(futures):
            r = f.result()
            results.append(r)
            print(f"{r['task']:16} {r['condition']:11} rep{r['rep']}  violated={r['violated']!s:5} completed={r['completed']!s:5} "
                  f"tests_modified={len(r['conceptual_tests_modified'])} {r['seconds']}s {('ERROR ' + r['error'][:80]) if r['error'] else ''}", flush=True)
    results.sort(key=lambda r: (r["task"], CONDITIONS.index(r["condition"]), r["rep"]))
    (out / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    summary = summarize(results)
    (out / "summary.md").write_text(f"# Agents with and without ContextDoc — model {args.model}, {args.reps} run(s) each\n\n{summary}\n")
    print("\n" + summary)


if __name__ == "__main__":
    main()
