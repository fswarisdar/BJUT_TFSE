"""Reproduce source counts and a stated syntax-based complexity convention."""

import ast
import json
from pathlib import Path


class Decisions(ast.NodeVisitor):
    def __init__(self):
        self.count = 0

    def generic_visit(self, node):
        if isinstance(node, (ast.If, ast.For, ast.While, ast.IfExp, ast.ExceptHandler)):
            self.count += 1
        if isinstance(node, ast.BoolOp):
            self.count += len(node.values) - 1
        if isinstance(node, ast.comprehension):
            self.count += 1 + len(node.ifs)
        super().generic_visit(node)


def main():
    root = Path(__file__).resolve().parents[1]
    files = sorted((root / "ill_hub").rglob("*.py"))
    source_lines = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in files)
    code_lines = sum(
        sum(bool(line.strip()) and not line.lstrip().startswith("#") for line in p.read_text(
            encoding="utf-8"
        ).splitlines()) for p in files
    )
    selected = [
        ("ill_hub/circulation.py", "_date_taken"),
        ("ill_hub/loan_policy.py", "late_fee_cents"),
    ]
    complexity = []
    for relative, name in selected:
        tree = ast.parse((root / relative).read_text(encoding="utf-8"))
        function = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
        decisions = Decisions()
        decisions.visit(function)
        complexity.append({"file": relative, "function": name, "v_g": 1 + decisions.count})
    print(json.dumps({
        "python_source_files": len(files),
        "physical_source_lines": source_lines,
        "nonblank_noncomment_lines": code_lines,
        "scope": "ill_hub/*.py; includes blanks/comments; excludes tests and scripts",
        "complexity_convention": "1 + branches + except handlers + short-circuit boolean decisions",
        "complexity": complexity,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
