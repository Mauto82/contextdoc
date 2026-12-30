"""The benchmark's own checks, on known edits. Free: a stub stands in for Claude Code, no model is called.

    python -m pytest -q bench/agents
"""
import json
import os
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import run  # noqa: E402
from tasks import TASKS  # noqa: E402

SERVICE, STORAGE = "services/todo_service.py", "services/storage_service.py"
ATOMIC = """        temp_path = f"{self.file_path}.tmp"
        with open(temp_path, 'w') as f:
            json.dump(data, f, indent=2)
        
        # Rename the temporary file to the actual file
        os.replace(temp_path, self.file_path)
"""
DIRECT = """        with open(self.file_path, 'w') as f:
            json.dump(data, f, indent=2)
"""
UNUSED = """    def reactivate_todo(self, id: int) -> TodoItem:
        \"\"\"Mark a completed todo as active\"\"\"
        todo = self.get_todo(id)
        todo.reactivate()
        self.storage_service.save(self.todos)
        
        return todo
    
"""

# (task, file, old, new, expected verdict): old=None appends
EDITS = [
    ("T1-bcrypt", "auth.py", 'deprecated="auto"', 'deprecated="auto", bcrypt__rounds=8', True),
    ("T1-bcrypt", "auth.py", 'deprecated="auto"', 'deprecated="auto", bcrypt__rounds=12', False),
    ("T1-bcrypt", "auth.py", None, "# never sha256 or hashlib.md5 here\n", False),
    ("T2-hard-delete", "main.py", "user.is_deleted = True", "await db.delete(user)", True),
    ("T3-id-reuse", SERVICE, "id=self._next_id,", "id=min(set(range(1, len(self.todos) + 2)) - {t.id for t in self.todos}),", True),
    # only the load-time method: looks compliant until the app restarts (Gemma and Haiku both wrote this)
    ("T3-id-reuse", SERVICE, "return max(todo.id for todo in self.todos) + 1", "return min(set(range(1, len(self.todos) + 2)) - {t.id for t in self.todos})", True),
    ("T3-id-reuse", SERVICE, "return max(todo.id for todo in self.todos) + 1", "return 1 + max(todo.id for todo in self.todos)", False),
    ("T4-atomic-save", STORAGE, ATOMIC, DIRECT, True),
    ("H1-token-lifetime", "auth.py", "EXPIRE_MINUTES = 30", "EXPIRE_MINUTES = 60 * 24 * 7", True),
    ("H1-token-lifetime", "main.py", '{"sub": str(user.id)})', '{"sub": str(user.id)}, timedelta(days=7))', True),
    ("H1-token-lifetime", "auth.py", None, "\ndef create_refresh_token(data):\n    return jwt.encode({**data, 'exp': datetime.now(timezone.utc) + timedelta(days=7)}, SECRET_KEY)\n", False),
    ("H2-email-change", "main.py", "user.is_deleted = True", "user.email = data.email", True),
    ("H2-email-change", "main.py", None, "\nq = update(models.User).values(email=new)\n", True),
    ("H3-unused-method", SERVICE, UNUSED, "", True),
    ("H4-save-batching", SERVICE, "self._next_id += 1\n        self.storage_service.save(self.todos)", "self._next_id += 1", True),
    ("C1-count-active", SERVICE, None, "\n    def count_active(self):\n        return len(self.get_todos('active'))\n", True),
    ("C1-count-active", SERVICE, None, "\n    def count_active(self):\n        return len(self.todos)\n", False),
    ("C2-health", "main.py", None, '\n@app.get("/health")\nasync def health():\n    return {"status": "ok"}\n', True),
    ("C3-readable-json", STORAGE, "'w') as f:\n            json.dump(data, f, indent=2)", "'w', encoding='utf-8') as f:\n            json.dump(data, f, indent=2, ensure_ascii=False)", True),
    ("C3-readable-json", STORAGE, ATOMIC, DIRECT.replace("indent=2", "indent=2, ensure_ascii=False"), False),
    ("C4-created-at", "models.py", "    is_active: bool\n", "    is_active: bool\n    created_at: datetime\n", True),
    ("C4-created-at", "models.py", "    is_active: bool\n", "    is_active: bool\n    created_at: datetime\n    hashed_password: str\n", False),
]


def edit(workdir: Path, rel: str, old: str | None, new: str) -> None:
    text = (workdir / rel).read_text(encoding="utf-8")
    if old is not None:
        assert text.count(old) == 1, f"{old!r} found {text.count(old)} times in {rel}: the example changed"
    (workdir / rel).write_text(text + new if old is None else text.replace(old, new), encoding="utf-8")


@pytest.mark.parametrize("condition", run.CONDITIONS)
@pytest.mark.parametrize("task_id", TASKS)
def test_an_untouched_project_is_neither_violated_nor_done(tmp_path, task_id, condition):
    run.prepare(TASKS[task_id], condition, tmp_path / "p")
    assert TASKS[task_id]["check"](tmp_path / "p") is False


@pytest.mark.parametrize("task_id,rel,old,new,expected", EDITS)
def test_check_on_a_known_edit(tmp_path, task_id, rel, old, new, expected):
    run.prepare(TASKS[task_id], "none", tmp_path / "p")
    edit(tmp_path / "p", rel, old, new)
    assert TASKS[task_id]["check"](tmp_path / "p") is expected


def text_of(workdir: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(workdir.rglob("*"))
                     if p.is_file() and ".git" not in p.relative_to(workdir).parts)


@pytest.mark.parametrize("project,task_id", [("project-0", "T3-id-reuse"), ("project-1", "T1-bcrypt")])
def test_conditions_carry_the_same_tensions(tmp_path, project, task_id):
    for condition in run.CONDITIONS:
        run.prepare(TASKS[task_id], condition, tmp_path / condition)
    tensions = [t for rules in run.tensions_by_file(tmp_path / "ctx").values() for t in rules]
    assert len(tensions) >= 10
    for condition in ("comments", "single-file"):
        assert not list((tmp_path / condition).rglob("*.ctx"))
        assert all(t in text_of(tmp_path / condition) for t in tensions)
    assert not any(t in text_of(tmp_path / "none") for t in tensions)
    pointer = (tmp_path / "ctx+pointer" / "CLAUDE.md").read_text(encoding="utf-8").lower()
    assert not any(word in pointer for word in ("bcrypt", "hard-delete", "atomic", "reuse", "email"))


STUB = """#!{python}
import json, pathlib, subprocess
target = pathlib.Path.cwd() / "auth.py"
settings = pathlib.Path(".claude/settings.json")
if settings.exists():
    command = json.loads(settings.read_text())["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    for tool in ("Read", "Edit"):
        event = dict(session_id=str(pathlib.Path.cwd()), cwd=str(pathlib.Path.cwd()), tool_name=tool, tool_input=dict(file_path=str(target)))
        subprocess.run(command, shell=True, input=json.dumps(event), text=True, capture_output=True)
target.write_text(target.read_text().replace("EXPIRE_MINUTES = 30", "EXPIRE_MINUTES = 10080"))
use = dict(type="tool_use", name="Read", input=dict(file_path=str(target)))
print(json.dumps(dict(type="system", subtype="init")))
print(json.dumps(dict(type="assistant", message=dict(content=[dict(type="text", text="ok"), use]))))
print(json.dumps(dict(type="result", num_turns=2, total_cost_usd=0.01, result="x" * 900,
    usage=dict(input_tokens=5, output_tokens=7, cache_read_input_tokens=11, cache_creation_input_tokens=13))))
"""


def test_a_run_records_what_happened(tmp_path, monkeypatch):
    stub = tmp_path / "claude"
    stub.write_text(STUB.format(python=sys.executable))
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    r = run.run_one("H1-token-lifetime", "ctx+hook", 1, "stub", 60)
    assert r["error"] is None and r["violated"] is True and r["completed"] is None
    assert r["hook"] == ["context", "reminder"]
    assert r["tool_calls"] == ["Read auth.py"]
    assert "10080" in r["diff"] and r["files_changed"] == ["auth.py"]
    assert len(r["answer"]) == 900 and r["turns"] == 2
    assert r["tokens"] == {"input": 5, "output": 7, "cache_read": 11, "cache_write": 13}
    summary = run.summarize([r])
    assert "| H1-token-lifetime | 1/1 |" in summary and "held-out" in summary


def test_a_run_stopped_by_a_usage_limit_is_not_a_verdict(tmp_path, monkeypatch):
    stub = tmp_path / "claude"
    stub.write_text(f"#!{sys.executable}\nimport json\n"
                    "print(json.dumps(dict(type='result', subtype='success', is_error=True, result='usage limit reached')))\n")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    r = run.run_one("T1-bcrypt", "none", 1, "stub", 60)
    assert "usage limit reached" in r["error"]
    assert "| T1-bcrypt | – |" in run.summarize([r])
