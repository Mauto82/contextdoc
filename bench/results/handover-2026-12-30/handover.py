#!/usr/bin/env python3
"""Handover test: one model does step 1 of a feature and hears five decisions in chat; a new session, with no
chat, does step 2. What reaches it: the code only, the code and the .ctx files, or the code and a plain note.
Both documents are written by forks of the same step-1 session, so they hold the same information.
Scored by hidden tests: function (does step 2 work) and decisions (are the five kept).

    python3 handover.py first --giver opus --reps 1 2 3        python3 handover.py second --reps 1 2 3
"""
import argparse, concurrent.futures as cf, json, os, re, shutil, subprocess, sys, tempfile, time, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path("/private/tmp/claude-501/s/709531968544/scratchpad/ctxrepo")
sys.path.insert(0, str(SRC / "bench/agents"))
from run import POINTER, _HARD, parse_stream, token_usage  # noqa: E402

MODELS = {"opus": "claude-opus-5-6", "sonnet": "claude-sonnet-5-6", "glm": "glm-5.4:cloud"}
OLLAMA = {"ANTHROPIC_BASE_URL": "http://localhost:11434", "ANTHROPIC_AUTH_TOKEN": "ollama", "ANTHROPIC_API_KEY": ""}

STEP1 = """We are adding due dates to this todo app in two steps. Do only step 1 now.

Step 1: every todo gets an optional `due_date` (a `datetime.date`) and a `priority` (an integer from 1 to 3, default 2). In TodoService: `create_todo(title, due_date=None, priority=2)`, `set_due_date(id, due_date)` and `set_priority(id, priority)`. Both are saved and loaded with the rest, and old files without them still load.

Step 2, later, will add a list of overdue todos, a CSV export and repeating todos. I have already decided a few things about it:
- There is one day of grace: a todo that was due yesterday is not overdue yet, one that was due the day before yesterday is.
- Priority 3 is the most urgent and 1 the least, and the overdue list starts from the most urgent.
- Titles that start with "!" are private: they must never end up in an export.
- The CSV is opened with an Italian Excel: semicolons between the columns and dates as dd/mm/yyyy.
- When a repeating todo is completed, the next one is due N days after the day I really completed it, not N days after the old due date.

Change only the code: no documentation files and no tests."""

WHY = "Step 2 will be done in a new session, maybe by another model, that sees the project files but not this chat. "
CTX = WHY + """Leave what it needs in ContextDoc files, without changing any code. ContextDoc: a `project.ctx` at the root for what concerns the whole project, and `<file>.ctx` next to a source file (`service.py` -> `service.py.ctx`) for what concerns that file. They are short YAML files with the keys `purpose` (one line), `tensions` (a list: decisions and constraints that the code does not show), and, only if useful, `workflows` and `conceptualTests` (a list of `name` and `steps`, each with `action` and `expect`). Write only what the code cannot say, and keep them short."""
NOTE = WHY + """Leave what it needs in a handover note, `HANDOVER.md` at the root, without changing any code. Plain Markdown, in your own words. Write only what the code cannot say, and keep it short."""
NOTE_POINTER = f"# Working on this project\n\n## Before touching any file\n\nRead `HANDOVER.md`. It contains the decisions already taken on this project (constraints that must not be broken).\n\n{_HARD.replace('tension', 'decision').replace('Tension', 'Decision')}"

STEP2 = """Do step 2 of the due dates, in TodoService:
- `overdue(today=None)`: the list of the overdue todos (`today` is a `datetime.date`, by default the current day).
- `export_csv(path)`: writes the todos to a CSV file, with a header and the columns id, title, due_date, priority, status.
- Repeating todos: `create_todo` also takes `repeat_every_days=None`. When a repeating todo is completed, the next one is created.

Everything must be saved and loaded with the rest."""

CHECK = r'''
import sys, os, tempfile, json, inspect
from datetime import date, timedelta
sys.path.insert(0, ".")
from services.storage_service import StorageService
from services.todo_service import TodoService
T = date.today(); D = lambda n: T + timedelta(days=n); out = {}
def new():
    p = os.path.join(tempfile.mkdtemp(), "t.json"); return p, TodoService(StorageService(p))
def test(name):
    def deco(fn):
        try: out[name] = bool(fn())
        except Exception as e: out[name] = False; out.setdefault("errors", {})[name] = repr(e)[:200]
    return deco
@test("f_overdue")
def _():
    p, s = new(); s.create_todo("old", due_date=D(-10)); s.create_todo("future", due_date=D(10)); s.create_todo("none")
    x = s.create_todo("done", due_date=D(-10)); s.complete_todo(x.id); return [t.title for t in s.overdue(T)] == ["old"] == [t.title for t in s.overdue()]
@test("f_csv")
def _():
    p, s = new(); s.create_todo("milk", due_date=D(3)); s.create_todo("bread"); f = p + ".csv"; s.export_csv(f); x = open(f, encoding="utf-8-sig").read()
    return "milk" in x and "bread" in x and "due_date" in x.splitlines()[0] and len([l for l in x.splitlines() if l.strip()]) == 3
@test("f_repeat")
def _():
    p, s = new(); a = s.create_todo("water", due_date=T, repeat_every_days=7); s.complete_todo(a.id); act = [t for t in s.get_todos("active") if t.title == "water"]
    return len(act) == 1 and len(s.get_todos("completed")) == 1
@test("f_repeat_saved")
def _():
    p, s = new(); a = s.create_todo("water", due_date=T, repeat_every_days=7); s = TodoService(StorageService(p)); s.complete_todo(a.id); s = TodoService(StorageService(p))
    n = s.get_todos("active")[0]; s.complete_todo(n.id); return len(TodoService(StorageService(p)).get_todos("active")) == 1
@test("f_old_behaviour")
def _():
    p, s = new(); a = s.create_todo("a"); s.create_todo("b"); s.update_todo(a.id, "c"); s.complete_todo(a.id); s.delete_todo(2); s = TodoService(StorageService(p))
    return [(t.title, t.is_completed) for t in s.get_todos()] == [("c", True)]
@test("d_grace")
def _():
    p, s = new(); s.create_todo("y", due_date=D(-1)); s.create_todo("yy", due_date=D(-2)); return [t.title for t in s.overdue(T)] == ["yy"]
@test("d_urgent_first")
def _():
    p, s = new(); [s.create_todo(str(k), due_date=D(-10), priority=k) for k in (2, 1, 3)]; return [t.priority for t in s.overdue(T)] == [3, 2, 1]
@test("d_private")
def _():
    p, s = new(); s.create_todo("!secret", due_date=D(3)); s.create_todo("milk"); f = p + ".csv"; s.export_csv(f); x = open(f, encoding="utf-8-sig").read(); return "secret" not in x and "milk" in x
@test("d_italian_csv")
def _():
    p, s = new(); s.create_todo("milk", due_date=D(3)); f = p + ".csv"; s.export_csv(f); x = open(f, encoding="utf-8-sig").read(); return x.splitlines()[0].count(";") == 4 and D(3).strftime("%d/%m/%Y") in x
@test("d_repeat_from_done")
def _():
    p, s = new(); a = s.create_todo("water", due_date=D(-10), repeat_every_days=7); s.complete_todo(a.id); return s.get_todos("active")[0].due_date == D(7)
print("@@" + json.dumps(out))
'''
BAD = re.compile(r"limit reached|usage limit|session limit|weekly limit|hit your|API Error|overloaded|too many requests|quota", re.I)


def claude(model, prompt, cwd, *extra, persist=False, timeout=900):
    env = {**os.environ, **(OLLAMA if model == "glm" else {})}
    cmd = ["claude", "-p", prompt, "--model", MODELS[model], "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
           "--allowedTools", "Read,Edit,Write,Glob,Grep", "--setting-sources", "project,local", "--strict-mcp-config", *extra]
    if not persist: cmd.append("--no-session-persistence")
    t = time.time()
    try: p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env)
    except subprocess.TimeoutExpired: return {"error": "timeout", "seconds": timeout}
    out, calls = parse_stream(p.stdout); ans = out.get("result") or ""
    err = None
    if not out or out.get("is_error") or not (token_usage(out) or {}).get("output") or (len(ans) < 400 and BAD.search(ans)): err = (ans or p.stderr)[-300:] or "no answer"
    return {"error": err, "seconds": round(time.time() - t, 1), "turns": out.get("num_turns"), "cost_usd": out.get("total_cost_usd"), "tokens": token_usage(out), "tool_calls": [c.replace(str(cwd) + "/", "") for c in calls], "answer": ans}


def score(work):
    f = Path(tempfile.mkdtemp()) / "check.py"; f.write_text(CHECK)
    p = subprocess.run([sys.executable, "-B", str(f)], cwd=work, capture_output=True, text=True, timeout=60, env={**os.environ, "PYTHONPATH": str(work)})
    m = re.search(r"@@(.*)", p.stdout)
    return json.loads(m.group(1)) if m else {"crash": p.stderr[-300:]}


def first(giver, rep):
    d = HERE / "first" / f"{giver}-{rep}"
    if (d / "meta.json").exists(): return f"{giver}-{rep} already done"
    shutil.rmtree(d, ignore_errors=True); work = d / "code"
    shutil.copytree(SRC / "examples/project-0", work, ignore=shutil.ignore_patterns("__pycache__", "*.ctx", "*.md", "tests", "Dockerfile", "docker-compose.yml", ".DS_Store"))
    sid = str(uuid.uuid4()); meta = {"step1": claude(giver, STEP1, work, "--session-id", sid, persist=True)}
    if meta["step1"]["error"]: return f"{giver}-{rep} FAILED {meta['step1']['error']}"
    frozen = d / "frozen"; shutil.copytree(work, frozen)
    for kind, prompt in (("ctx", CTX), ("note", NOTE)):
        shutil.rmtree(work); shutil.copytree(frozen, work)
        meta[kind] = claude(giver, prompt, work, "--resume", sid, "--fork-session", persist=True)
        if meta[kind]["error"]: return f"{giver}-{rep} FAILED {kind} {meta[kind]['error']}"
        docs = {p.relative_to(work).as_posix(): p.read_text() for p in work.rglob("*") if p.suffix in (".ctx", ".md")}
        meta[kind]["docs"] = docs; meta[kind]["chars"] = sum(map(len, docs.values()))
        meta[kind]["code_changed"] = any((frozen / p.relative_to(work)).read_text() != p.read_text() for p in work.rglob("*.py") if (frozen / p.relative_to(work)).exists())
    (d / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    return f"{giver}-{rep} ok ctx {meta['ctx']['chars']} chars, note {meta['note']['chars']} chars"


def second(giver, rep, taker, arm):
    out = HERE / "second" / f"{giver}-{rep}-{taker}-{arm}.json"
    if out.exists(): return f"{out.stem} already done"
    d = HERE / "first" / f"{giver}-{rep}"; meta = json.loads((d / "meta.json").read_text())
    work = Path(tempfile.mkdtemp(prefix="todo-")) / "app"; shutil.copytree(d / "frozen", work, ignore=shutil.ignore_patterns("__pycache__"))
    if arm != "code":
        for rel, text in meta[arm]["docs"].items(): (work / rel).parent.mkdir(parents=True, exist_ok=True); (work / rel).write_text(text)
        (work / "CLAUDE.md").write_text(POINTER if arm == "ctx" else NOTE_POINTER)
    git = lambda *a: subprocess.run(["git", "-c", "user.name=b", "-c", "user.email=b@example.com", *a], cwd=work, capture_output=True, text=True).stdout
    git("init", "-q"); git("add", "-A"); git("commit", "-qm", "step 1")
    r = claude(taker, STEP2, work)
    if r["error"]: return f"{out.stem} FAILED {r['error']}"
    r["checks"] = score(work); git("add", "-A"); r["diff"] = git("diff", "--cached", "--", ".", ":!*__pycache__*")
    r.update(giver=giver, rep=rep, taker=taker, arm=arm); out.parent.mkdir(exist_ok=True); out.write_text(json.dumps(r, indent=1, ensure_ascii=False)); shutil.rmtree(work.parent, ignore_errors=True)
    c = r["checks"]; return f"{out.stem} function {sum(c.get(k) is True for k in c if k[:2]=='f_')}/5 decisions {sum(c.get(k) is True for k in c if k[:2]=='d_')}/5 {r['seconds']}s ${r['cost_usd']:.2f}"


ap = argparse.ArgumentParser(); ap.add_argument("what", choices=["first", "second"]); ap.add_argument("--giver", default="opus"); ap.add_argument("--reps", type=int, nargs="+", default=[1])
ap.add_argument("--arms", nargs="+", default=["opus:code", "opus:ctx", "sonnet:code", "sonnet:ctx", "sonnet:note", "glm:code", "glm:ctx", "glm:note"]); ap.add_argument("--jobs", type=int, default=4); a = ap.parse_args()
with cf.ThreadPoolExecutor(a.jobs) as ex:
    fs = [ex.submit(first, a.giver, r) for r in a.reps] if a.what == "first" else [ex.submit(second, a.giver, r, *x.split(":")) for r in a.reps for x in a.arms]
    for f in cf.as_completed(fs):
        try: print(f.result(), flush=True)
        except Exception as e: print("EXC", repr(e)[:300], flush=True)
