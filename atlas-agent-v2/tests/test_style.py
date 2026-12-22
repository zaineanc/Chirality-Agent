"""Code style rules the team chose that a linter doesn't enforce for us.

No conditional expressions (`a if condition else b`): the team decided (2026-11-18) that if / else statements, lookups
and small named helpers read more clearly. The frontend has the same rule through eslint `no-ternary`
(frontend/package.json), which fails `CI=true npx react-scripts build`.
"""
import ast
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
CHECKED = [APP_ROOT / "backend", APP_ROOT / "tests", APP_ROOT / "tools", APP_ROOT / "main.py"]


def python_files():
    for target in CHECKED:
        if target.is_file():
            yield target
            continue
        for path in sorted(target.rglob("*.py")):
            if "__pycache__" not in path.parts:
                yield path


def test_no_conditional_expressions():
    found = []
    for path in python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.IfExp):
                found.append(f"{path.relative_to(APP_ROOT)}:{node.lineno}")
    assert not found, "Write an if / else statement instead of `a if condition else b` at: " + ", ".join(found)
