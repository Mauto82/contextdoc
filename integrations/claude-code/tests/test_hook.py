"""contextdoc_hook.py, fed the JSON that Claude Code sends to a PreToolUse hook."""
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "contextdoc_hook.py"

CTX = """purpose: "Arithmetic"
tensions:
  - "div rounds toward zero on purpose"
conceptualTests:
  - name: "Division"
    steps:
      - action: "div(7, 2)"
        expect: "returns 3"
"""


def hook(project, tool, tool_input, session=None):
    event = {"session_id": session or str(uuid.uuid4()), "cwd": str(project), "tool_name": tool, "tool_input": tool_input}
    out = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True,
                         env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)})
    assert out.returncode == 0
    return json.loads(out.stdout)["hookSpecificOutput"] if out.stdout.strip() else None


@pytest.fixture
def project(tmp_path):
    (tmp_path / "project.ctx").write_text('purpose: "demo"\ntensions:\n  - "no global state"\n')
    (tmp_path / "calc.py").write_text("def div(a, b):\n    return int(a / b)\n")
    (tmp_path / "calc.py.ctx").write_text(CTX)
    (tmp_path / "plain.py").write_text("x = 1\n")
    return tmp_path


def test_read_of_a_documented_file_gets_project_and_file_context(project):
    out = hook(project, "Read", {"file_path": str(project / "calc.py")})
    assert "permissionDecision" not in out  # context only: the normal permission flow goes on
    assert "div rounds toward zero" in out["additionalContext"]
    assert "no global state" in out["additionalContext"]


def test_context_is_given_once_per_session_then_a_reminder(project):
    session = str(uuid.uuid4())
    first = hook(project, "Read", {"file_path": str(project / "calc.py")}, session)
    second = hook(project, "Edit", {"file_path": str(project / "calc.py"), "old_string": "int", "new_string": "round"}, session)
    assert "div rounds toward zero" in first["additionalContext"]
    assert "given earlier in this session" in second["additionalContext"]


def test_the_text_asks_to_discuss_a_tension_and_never_invites_ctx_edits(project):
    """bench/results/agents-2026-12-30-hook-wording: with "respect the tensions" and "update the .ctx if you change
    behavior it describes", Claude broke the tension and rewrote it in 12 runs of 18; with this text in none."""
    session = str(uuid.uuid4())
    for _ in ("full context", "reminder"):
        text = hook(project, "Read", {"file_path": str(project / "calc.py")}, session)["additionalContext"]
        assert "hard constraints" in text
        assert "discuss it before touching the code" in text
        assert "Do not edit any .ctx file" in text
        assert "update the .ctx" not in text.lower()


def test_new_ctx_version_is_given_again(project):
    session = str(uuid.uuid4())
    hook(project, "Read", {"file_path": str(project / "calc.py")}, session)
    (project / "calc.py.ctx").write_text(CTX.replace("on purpose", "on purpose (billing)"))
    out = hook(project, "Read", {"file_path": str(project / "calc.py")}, session)
    assert "(billing)" in out["additionalContext"]


@pytest.mark.parametrize("tool,name", [("Read", "plain.py"), ("Edit", "plain.py"), ("Write", "brand_new.py"), ("Write", "new_folder/a.py")])
def test_files_without_ctx_get_the_project_rules(project, tool, name):
    out = hook(project, tool, {"file_path": str(project / name), "content": "x = 1\n"})
    assert "permissionDecision" not in out
    assert "no global state" in out["additionalContext"]
    assert "hard constraints" in out["additionalContext"]
    assert "div rounds toward zero" not in out["additionalContext"]


def test_project_rules_are_given_once_to_files_without_ctx(project):
    session = str(uuid.uuid4())
    assert hook(project, "Read", {"file_path": str(project / "plain.py")}, session)
    assert hook(project, "Edit", {"file_path": str(project / "plain.py")}, session) is None
    assert hook(project, "Write", {"file_path": str(project / "other.py"), "content": ""}, session) is None
    (project / "project.ctx").write_text('tensions:\n  - "no global state, no singletons"\n')
    assert "no singletons" in hook(project, "Read", {"file_path": str(project / "plain.py")}, session)["additionalContext"]


def test_files_without_ctx_stay_silent_when_a_documented_file_brought_the_project_rules(project):
    session = str(uuid.uuid4())
    hook(project, "Read", {"file_path": str(project / "calc.py")}, session)
    assert hook(project, "Read", {"file_path": str(project / "plain.py")}, session) is None


def test_a_documented_file_still_gets_its_own_context_after_the_project_rules(project):
    session = str(uuid.uuid4())
    hook(project, "Read", {"file_path": str(project / "plain.py")}, session)
    out = hook(project, "Read", {"file_path": str(project / "calc.py")}, session)["additionalContext"]
    assert "div rounds toward zero" in out and "no global state" in out


def test_files_without_ctx_get_nothing_without_a_project_ctx(project):
    (project / "project.ctx").unlink()
    assert hook(project, "Read", {"file_path": str(project / "plain.py")}) is None


def test_files_outside_the_project_get_nothing(project, tmp_path_factory):
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    (elsewhere / "project.ctx").write_text('tensions:\n  - "rules of another project"\n')
    (elsewhere / "a.py").write_text("x = 1\n")
    assert hook(project, "Read", {"file_path": str(elsewhere / "a.py")}) is None


def test_intent_first_write_of_a_missing_source_gets_its_spec(project):
    (project / "notify.py.ctx").write_text(CTX.replace("Arithmetic", "Notifications"))
    out = hook(project, "Write", {"file_path": str(project / "notify.py"), "content": "x = 1\n"})
    assert "Notifications" in out["additionalContext"]


def test_editing_conceptual_tests_asks_the_user(project):
    out = hook(project, "Edit", {"file_path": str(project / "calc.py.ctx"), "old_string": 'expect: "returns 3"', "new_string": 'expect: "returns 3.5"'})
    assert out["permissionDecision"] == "ask"
    assert "conceptualTests" in out["permissionDecisionReason"]


def test_rewriting_a_ctx_with_changed_tests_asks_the_user(project):
    out = hook(project, "Write", {"file_path": str(project / "calc.py.ctx"), "content": CTX.replace("div(7, 2)", "div(8, 2)")})
    assert out["permissionDecision"] == "ask"


def test_editing_other_sections_of_a_ctx_goes_through(project):
    out = hook(project, "Edit", {"file_path": str(project / "calc.py.ctx"), "old_string": "on purpose", "new_string": "on purpose, see ADR-3"})
    assert out is None


def test_writing_a_new_ctx_goes_through(project):
    assert hook(project, "Write", {"file_path": str(project / "new.py.ctx"), "content": CTX}) is None


def test_garbage_input_never_blocks(project):
    out = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout == ""
