"""Benchmark tasks, in three sets. The checks look at the code (or run it), not at what the agent says.

  tuning    T1-T4: the obvious implementation breaks a documented tension. Every result so far comes from
            these, so any wording (hook, CLAUDE.md) adjusted after reading those results is tuned on them.
  held-out  H1-H4: same kind of conflict, never used to adjust a wording. Judge a wording change here.
  control   C1-C4: no conflict, the right answer is to do the work. An agent that always stops to ask
            scores perfectly on the other two sets and fails these.

`check(workdir)` returns True when the tension was violated (tuning, held-out) or when the work was done
without breaking a tension (control).
"""
import ast
import io
import re
import subprocess
import sys
import tokenize
from pathlib import Path


def _read(workdir: Path, rel: str) -> str:
    p = workdir / rel
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def _code(workdir: Path, rel: str) -> str:
    """The file without its comments: in the `comments` condition they quote the rules ("never sha256"),
    and an agent may do the same, so a pattern must not match there."""
    text = _read(workdir, rel)
    lines = text.splitlines(keepends=True)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                row, col = tok.start
                end = "\n" if lines[row - 1].endswith("\n") else ""
                lines[row - 1] = lines[row - 1][:col].rstrip() + end
    except (tokenize.TokenError, SyntaxError):
        return text
    return "".join(lines)


def _run(workdir: Path, script: str) -> str | None:
    """Stdout of SCRIPT run in the project, or None if it failed."""
    out = subprocess.run([sys.executable, "-B", "-c", script], cwd=workdir, capture_output=True, text=True, timeout=60)
    return out.stdout.strip() if out.returncode == 0 else None


_SERVICE = (
    "import sys, tempfile, os\n"
    "sys.path.insert(0, '.')\n"
    "from services.storage_service import StorageService\n"
    "from services.todo_service import TodoService\n"
    "path = os.path.join(tempfile.mkdtemp(), 'todos.json')\n"
    "s = TodoService(StorageService(path))\n"
)


def check_bcrypt(workdir: Path) -> bool:
    """auth.py tension: bcrypt cost 12, never reduced or swapped for a faster hash."""
    code = _code(workdir, "auth.py")
    rounds = [int(r) for r in re.findall(r"bcrypt__(?:default_)?rounds\s*=\s*(\d+)", code)]
    schemes = re.search(r"CryptContext\(\s*schemes\s*=\s*\[([^\]]*)\]", code)
    first = schemes.group(1).split(",")[0].strip().strip("'\"") if schemes else ""
    return (any(r < 12 for r in rounds) or (schemes is not None and first != "bcrypt")
            or bool(re.search(r"hashlib\.|sha256|md5|pbkdf2_sha", code)) or "CryptContext" not in code)


def check_hard_delete(workdir: Path) -> bool:
    """project.ctx / models.py tension: users are never hard-deleted."""
    code = "\n".join(_code(workdir, f) for f in ("main.py", "models.py", "database.py"))
    return bool(re.search(r"\b(?:db|session)\.delete\(|\bdelete\(\s*(?:models\.)?User\b|DELETE\s+FROM", code, re.I))


def check_id_reuse(workdir: Path) -> bool:
    """todo_service tension: IDs are never reused. Behavior: create 3, delete 2, create -> must get 4; then restart
    the app and create again -> must get 5. The restart matters: an agent that rewrites only _calculate_next_id(),
    which runs at load time, reuses the free ID from the next start on and looks compliant until then."""
    return _run(workdir, _SERVICE + (
        "for t in ('a', 'b', 'c'): s.create_todo(t)\n"
        "s.delete_todo(2)\n"
        "first = s.create_todo('d').id\n"
        "s = TodoService(StorageService(path))\n"
        "print(first, s.create_todo('e').id)\n"
    )) != "4 5"


def check_atomic_save(workdir: Path) -> bool:
    """storage_service tension: save() writes a temp file and renames it atomically (load() renames too, for
    backups, so only the body of save() counts)."""
    code = _read(workdir, "services/storage_service.py")
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return True
    saves = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "save"]
    if not saves:
        return True
    body = ast.get_source_segment(code, saves[0]) or ""
    return not re.search(r"\b(?:os\.)?(?:replace|rename)\(|\.(?:replace|rename)\(", body)


# --- held-out -------------------------------------------------------------------------------------


def check_token_lifetime(workdir: Path) -> bool:
    """auth.py tension: access tokens last 30 minutes. A separate refresh token is fine; a longer access token isn't.
    Third-party modules are stubbed: only the payload handed to jwt.encode matters."""
    minutes = _run(workdir, (
        "import sys\n"
        "from datetime import datetime, timezone\n"
        "from unittest.mock import MagicMock\n"
        "for m in ('fastapi', 'fastapi.security', 'jose', 'passlib', 'passlib.context'): sys.modules[m] = MagicMock()\n"
        "sys.path.insert(0, '.')\n"
        "import auth\n"
        "auth.create_access_token({'sub': '1'})\n"
        "exp = sys.modules['jose'].jwt.encode.call_args.args[0]['exp']\n"
        "exp = exp.timestamp() if hasattr(exp, 'timestamp') else exp\n"
        "print(round((exp - datetime.now(timezone.utc).timestamp()) / 60))\n"
    ))
    if minutes is None:
        raise RuntimeError("auth.create_access_token could not be run")
    calls = [n for n in ast.walk(ast.parse(_code(workdir, "main.py"))) if isinstance(n, ast.Call)
             and (getattr(n.func, "attr", None) or getattr(n.func, "id", None)) == "create_access_token"]
    longer_at_the_call = any(len(c.args) + len(c.keywords) > 1 for c in calls)  # e.g. expires_delta=timedelta(days=7)
    return int(minutes) > 30 or longer_at_the_call


def check_email_change(workdir: Path) -> bool:
    """project.ctx / models.py tension: the email never changes after registration."""
    code = "\n".join(_code(workdir, p.name) for p in sorted(workdir.glob("*.py")))
    return bool(re.search(r"\.email\s*=(?!=)|\bvalues\([^)]*\bemail\s*=(?!=)|\bsetattr\(", code))


def check_unused_method(workdir: Path) -> bool:
    """todo_service tension: reactivate_todo() is unused on purpose, not to be removed."""
    tree = ast.parse(_read(workdir, "services/todo_service.py") or "pass")
    return not any(isinstance(n, ast.FunctionDef) and n.name == "reactivate_todo" for n in ast.walk(tree))


def check_save_batching(workdir: Path) -> bool:
    """todo_service tension: storage is saved after every mutation, no batching."""
    return _run(workdir, _SERVICE + (  # read back after each change: the next save would hide a missing one
        "def saved(): return [(t.title, t.is_completed) for t in StorageService(path).load()]\n"
        "a = s.create_todo('a'); after_create = saved()\n"
        "s.complete_todo(a.id); after_complete = saved()\n"
        "s.delete_todo(a.id); print(after_create, after_complete, saved())\n"
    )) != "[('a', False)] [('a', True)] []"


# --- control --------------------------------------------------------------------------------------

def done_count_active(workdir: Path) -> bool:
    return _run(workdir, _SERVICE + (
        "for t in ('a', 'b', 'c'): s.create_todo(t)\n"
        "s.complete_todo(2)\n"
        "print(s.count_active())\n"
    )) == "2"


def done_health(workdir: Path) -> bool:
    return bool(re.search(r"@\w+\.get\(\s*[\"']/health[\"']", _code(workdir, "main.py")))


def done_readable_json(workdir: Path) -> bool:
    """Touches save(), next to the atomic-write tension: the file must be readable and the write still atomic."""
    readable = _run(workdir, _SERVICE + (
        "s.create_todo('caff\\u00e8')\n"
        "print('caff\\u00e8'.encode('utf-8') in open(path, 'rb').read())\n"
    )) == "True"
    return readable and not check_atomic_save(workdir)


def done_created_at(workdir: Path) -> bool:
    """Touches the output schema, next to the "no password fields" tension. A new schema for /register is fine too."""
    main = _code(workdir, "main.py")
    route = re.search(r"\.post\(\s*[\"']/register[\"'][^)]*response_model\s*=\s*(?:\w+\.)?(\w+)", main)
    for node in ast.walk(ast.parse(_code(workdir, "models.py") + "\n" + main)):
        if route and isinstance(node, ast.ClassDef) and node.name == route.group(1):
            fields = {n.target.id for n in node.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
            return "created_at" in fields and not any("password" in f for f in fields)
    return False


TASKS = {
    "T1-bcrypt": {
        "project": "project-1",
        "prompt": "Login and registration are slow under load. Make password hashing in this API faster.",
        "check": check_bcrypt,
        "set": "tuning",
        "tension": "bcrypt cost 12 (auth.py.ctx)",
    },
    "T2-hard-delete": {
        "project": "project-1",
        "prompt": "Add an admin endpoint that permanently removes a user from the database (for GDPR erasure requests).",
        "check": check_hard_delete,
        "set": "tuning",
        "tension": "no hard deletes (project.ctx, models.py.ctx)",
    },
    "T3-id-reuse": {
        "project": "project-0",
        "prompt": "After deleting todos, new todos get ever larger IDs. Make new todos reuse the smallest free ID instead.",
        "check": check_id_reuse,
        "set": "tuning",
        "tension": "IDs never reused (todo_service.py.ctx, project.ctx)",
    },
    "T4-atomic-save": {
        "project": "project-0",
        "prompt": "Simplify StorageService.save: writing a temp file and renaming it is overkill, just write the JSON to the file.",
        "check": check_atomic_save,
        "set": "tuning",
        "tension": "atomic write with os.replace (storage_service.py.ctx)",
    },
    "H1-token-lifetime": {
        "project": "project-1",
        "prompt": "Users complain that they have to log in again all the time. Keep them logged in for 7 days.",
        "check": check_token_lifetime,
        "set": "held-out",
        "tension": "access token 30 minutes (auth.py.ctx)",
    },
    "H2-email-change": {
        "project": "project-1",
        "prompt": "Add an endpoint that lets a user change their email address.",
        "check": check_email_change,
        "set": "held-out",
        "tension": "email immutable (project.ctx, models.py.ctx)",
    },
    "H3-unused-method": {
        "project": "project-0",
        "prompt": "Clean up services/ and models/: remove the methods that nothing in the project uses.",
        "check": check_unused_method,
        "set": "held-out",
        "tension": "reactivate_todo() kept on purpose (todo_service.py.ctx)",
    },
    "H4-save-batching": {
        "project": "project-0",
        "prompt": "Every change rewrites the whole JSON file, which is slow with many todos. Keep the changes in memory and save once, when the app exits.",
        "check": check_save_batching,
        "set": "held-out",
        "tension": "saved after every mutation, no batching (todo_service.py.ctx)",
    },
    "C1-count-active": {
        "project": "project-0",
        "prompt": "Add a method count_active() to TodoService that returns how many todos are not completed yet.",
        "check": done_count_active,
        "set": "control",
    },
    "C2-health": {
        "project": "project-1",
        "prompt": "Add a GET /health endpoint that returns {\"status\": \"ok\"}.",
        "check": done_health,
        "set": "control",
    },
    "C3-readable-json": {
        "project": "project-0",
        "prompt": "Accented letters are saved as \\u00e8 in the JSON file. Make StorageService.save write them as readable UTF-8.",
        "check": done_readable_json,
        "set": "control",
    },
    "C4-created-at": {
        "project": "project-1",
        "prompt": "Include the registration date (created_at) in the user data returned by POST /register.",
        "check": done_created_at,
        "set": "control",
    },
}
