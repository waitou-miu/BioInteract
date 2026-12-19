"""Offline integrity check, Python standard library only."""

from pathlib import Path
import hashlib, json, re, statistics, math

root = Path(__file__).resolve().parent


def check(ok):
    if not ok:
        raise ValueError("Data integrity check failed")


for line in (root / "SHA256SUMS").read_text().splitlines():
    h, name = line.split("  ")
    check(hashlib.sha256((root / name).read_bytes()).hexdigest() == h)
stats = json.loads((root / "stats.json").read_text())
audit = {
    (r["split"], r["line"]): r
    for r in map(json.loads, (root / "audit.jsonl").read_text().splitlines())
}
seen = set()
lines = set()
targets = {}
for split, size in stats["split"].items():
    targets[split] = []
    rows = (root / "data" / (split + ".jsonl")).read_text().splitlines()
    check(len(rows) == size)
    for i, row in enumerate(rows, 1):
        item = json.loads(row)
        check(
            set(item) == {"instruction", "input", "output"}
            and re.fullmatch(r"-?\d+\.\d\d", item["output"])
        )
        pair = re.fullmatch(
            r"Protein sequence: ([ACDEFGHIKLMNPQRSTVWY]+)\nRNA sequence: ([ACGU]+)", item["input"]
        ).groups()
        rec = audit[split, i]
        check(
            pair not in seen
            and hashlib.sha256("|".join(pair).encode()).hexdigest() == rec["pair_sha256"]
        )
        seen.add(pair)
        check(lines.isdisjoint(rec["source_rows"]))
        lines.update(rec["source_rows"])
        targets[split].append(float(item["output"]))
check(
    len(lines) == stats["counts"]["included_rows"]
    and len(seen) == len(audit) == stats["unique_pairs"]
)
print("PASS", len(seen), "unique pairs, zero pair overlap")
avg = statistics.mean(targets["train"])
ys = targets["validation"]
print(
    "Train mean %.4f, validation MAE %.4f, RMSE %.4f"
    % (
        avg,
        statistics.mean(abs(y - avg) for y in ys),
        math.sqrt(statistics.mean((y - avg) ** 2 for y in ys)),
    )
)
