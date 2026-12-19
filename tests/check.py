"""Local tests. Run from any directory using Python 3.10+."""

import ast, json, os, subprocess, sys, tempfile, shutil
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def check():
    for p in root.rglob("*.py"):
        if not set(p.relative_to(root).parts).intersection(
            {"models", "results", ".venv", "qwen_env", "venv"}
        ):
            ast.parse(p.read_text(), filename=p.name)
    for f in ["tools/demo.py", "qwen_test_v1/check.py"]:
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([sys.executable, "-B", root / f], cwd=d, check=True)
    if (root / "scientific_agent_v1/data/cards.json").exists():
        for f in [
            "scientific_agent_v1/verify.py",
            "rnaffinity_sft_v1/verify.py",
            "qwen_lora_v1/check.py",
            "tools/audit.py",
        ]:
            subprocess.run([sys.executable, "-B", root / f], cwd=root, check=True)
    else:
        print("Data companion not installed. Research-data checks skipped.")


if __name__ == "__main__":
    check()
