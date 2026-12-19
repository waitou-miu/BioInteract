"""Recompute overlap and quality counts from the local research data companion."""

from pathlib import Path
from collections import Counter
import json, statistics

root = Path(__file__).resolve().parents[1]


def read(file):
    return [json.loads(s) for s in file.read_text().splitlines()]


def run():
    base = root / "rnaffinity_sft_v1"
    pairs = {
        k: [tuple(r["input"].splitlines()) for r in read(base / "data" / (k + ".jsonl"))]
        for k in ["train", "validation", "test"]
    }
    audit = read(base / "audit.jsonl")
    pmids = {p for a in audit if a["split"] == "train" for p in a["pmids"]}
    prot, rna = map(set, zip(*pairs["train"]))
    print(
        "Repeated pairs:",
        sum(a["n"] > 1 for a in audit),
        "span > 1:",
        sum(a["pKd_span"] > 1 for a in audit),
    )
    for k in ("validation", "test"):
        common = set(pairs[k]) & set(pairs["train"])
        assert not common
        counts = Counter(
            ("seen" if p in prot else "new", "seen" if a in rna else "new") for p, a in pairs[k]
        )
        print(
            k,
            "(protein, RNA)",
            dict(counts),
            "shared paper:",
            sum(bool(pmids.intersection(a["pmids"])) for a in audit if a["split"] == k),
        )
    for k in ("train", "validation", "test"):
        rows = read(root / "scientific_agent_v1/data" / (k + ".jsonl"))
        print(k, len(rows), "trajectories", len(set(r["pmid"] for r in rows)), "papers")


if __name__ == "__main__":
    run()
