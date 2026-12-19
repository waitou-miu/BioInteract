"""Create or verify a compact record of the reported runs, without source sequences."""

import json, statistics, tarfile, sys, io, re
from pathlib import Path
from recheck import member, run, engine, report, root

out = root / "docs/benchmark.json"


def collect(path):
    data = {}
    with tarfile.open(path, "r:gz") as bundle:
        for item in bundle:
            name = Path(item.name).name
            if not item.isfile() or item.size > 64000000:
                continue
            if name == "summary.json":
                data["validation"] = json.load(bundle.extractfile(item))["epochs"]
            if not re.fullmatch("(agent|test)-[0-9]+[.]tar[.]gz", name):
                continue
            with tarfile.open(
                fileobj=io.BytesIO(bundle.extractfile(item).read()), mode="r:gz"
            ) as z:
                if name.startswith("test-"):
                    m = json.loads(member(z, "metrics.json"))
                    data["test_sha256"] = m["hashes"]["test"]
                    data["train_mean"] = m["train_mean"]
                    data["adapter_sha256"] = m["adapter_sha256"]
                    data["affinity"] = {}
                    for group in ["zero", "epoch-3"]:
                        data["affinity"][group] = [
                            dict(line=r["line"], target=r["target"], raw=r["raw"])
                            for r in map(
                                json.loads,
                                member(z, group + "-predictions.jsonl").splitlines(),
                            )
                        ]
                else:
                    data["agent"] = {}
                    for group in ["zero", "lora"]:
                        data["agent"][group] = [
                            dict(id=r["id"], scores=r["scores"], outputs=r["outputs"])
                            for r in map(
                                json.loads,
                                member(
                                    z, group + "-test/predictions.jsonl"
                                ).splitlines(),
                            )
                        ]
    return data


def verify(d):
    for k, rows in d["affinity"].items():
        assert [x["line"] for x in rows] == list(range(1, 215))
        y = [r["target"] for r in rows]
        p = [run.numeric(r["raw"]) for r in rows]
        assert all(v is not None for v in p)
        if k == "zero":
            print("mean", run.errors([d["train_mean"]] * len(y), y))
        print(
            k,
            run.errors(p, y),
            "Pearson",
            statistics.correlation(p, y),
            "Spearman",
            statistics.correlation(run.ranks(p), run.ranks(y)),
        )
    for k, rows in d["agent"].items():
        assert len({x["id"] for x in rows}) == len(rows) == 14
        print(k, report.summarize(rows))
    print(
        "Failed after tuning:",
        [x["id"] for x in d["agent"]["lora"] if not x["scores"]["completed"]],
    )


if __name__ == "__main__":
    if len(sys.argv) == 2:
        d = collect(Path(sys.argv[1]))
        verify(d)
        out.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n")
    else:
        verify(json.loads(out.read_text()))
