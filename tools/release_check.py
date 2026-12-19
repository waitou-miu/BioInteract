"""Scan a proposed code tree or the Git index. Report names only, never matched contents."""

from pathlib import Path
import subprocess, re, sys, json

root = Path(__file__).resolve().parents[1]
rules = [
    rb"(?:sk-|hf_|github_pat_|gh[pousr]_)[A-Za-z0-9_-]{16,}",
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    rb"AKIA[A-Z0-9]{16}",
    rb'(?i)(api[_-]?key|access[_-]?token|password|secret)\s*["\x27]?\s*[:=]\s*["\x27][^"\x27\r\n]{10,}["\x27]',
    rb"https?://[^/\s]+:[^/\s]+@",
    rb"/(Users|home|private/var|e/project[0-9]+)/",
]
allowed = {".py", ".md", ".txt", ".sbatch", ".sh", ".ipynb"}
extra = {
    "docs/benchmark.json",
    ".gitignore",
    "api_test/notes_v2.json",
    "rnaffinity_sft_v1/stats.json",
    "rnaffinity_sft_v1/SHA256SUMS",
    "scientific_agent_v1/SHA256SUMS",
}


def check(name, b):
    if name not in extra and Path(name).suffix not in allowed:
        raise ValueError("Unexpected file type")
    if any(re.search(r, b) for r in rules):
        raise ValueError("Review possible credential or machine path")
    if name.endswith(".ipynb") and any(c.get("outputs") for c in json.loads(b)["cells"]):
        raise ValueError("Notebook output present")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=root)


if __name__ == "__main__":
    staged = "--index" in sys.argv
    names = (
        git("ls-files", "-z").decode().strip("\x00").split("\x00")
        if staged
        else [
            str(p.relative_to(root))
            for p in root.rglob("*")
            if p.is_file() and ".git" not in p.parts
        ]
    )
    failed = []
    for name in names:
        try:
            if (root / name).is_symlink():
                raise ValueError("symlink")
            check(name, git("show", ":" + name) if staged else (root / name).read_bytes())
        except ValueError as e:
            failed.append((name, str(e)))
    if failed:
        raise SystemExit(str(failed))
    print("PASS: code release policy,", len(names), "files")
