"""Read only allowlisted members of original cluster result archives. No extraction."""

import tarfile, json, sys, statistics, math
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "qwen_test_v1"), str(root / "scientific_agent_v1")]
import run, engine, report


def member(z, name):
    hits = [x for x in z if x.isfile() and "/".join(x.name.split("/")[1:]) == name]
    if len(hits) != 1 or hits[0].size > 16000000:
        raise ValueError(name)
    return z.extractfile(hits[0]).read().decode()


def check(src):
    with tarfile.open(src, "r:gz") as z:
        if any(x.name.endswith("/metrics.json") and x.name.count("/") == 1 for x in z):
            m = json.loads(member(z, "metrics.json"))
            data = root / "rnaffinity_sft_v1/data"
            assert m["split"] == "test" and m["hashes"]["test"] == run.digest(
                data / "test.jsonl"
            )
            target = [float(x["output"]) for x in run.read(data / "test.jsonl")]
            avg = statistics.mean(
                float(x["output"]) for x in run.read(data / "train.jsonl")
            )
            assert run.errors([avg] * len(target), target) == m["baseline"]
            results = {}
            for group in ["zero", "epoch-3"]:
                records = list(
                    map(
                        json.loads, member(z, group + "-predictions.jsonl").splitlines()
                    )
                )
                assert len(records) == len(target) == 214
                values = []
                valid = []
                for i, (r, y) in enumerate(zip(records, target), 1):
                    assert r["line"] == i and r["target"] == y
                    p = run.numeric(r["raw"]) if r["ended"] else None
                    assert p == r["prediction"]
                    if p is not None:
                        values.append(p)
                        valid.append(y)
                assert len(values) == m[group]["valid"] == 214
                errors = run.errors(values, valid)
                assert engine.equal(errors, m[group]["valid_only"])
                for k, fn in [("pearson", lambda x: x), ("spearman", run.ranks)]:
                    v = statistics.correlation(fn(values), fn(valid))
                    assert math.isclose(v, m[group][k], abs_tol=1e-8)
                    errors[k] = v
                results[group] = errors
        else:
            m = json.loads(member(z, "summary.json"))
            assert m["selected_epoch"] == 2
            results = {}
            db = json.loads((engine.DATA / "cards.json").read_text())
            rows = {x["id"]: x for x in engine.load("test")}
            for group in ["zero", "lora"]:
                records = list(
                    map(
                        json.loads,
                        member(z, group + "-test/predictions.jsonl").splitlines(),
                    )
                )
                assert sorted(x["id"] for x in records) == sorted(rows)
                for r in records:
                    row = rows[r["id"]]
                    outputs = iter(r["outputs"])
                    trace = engine.rollout(
                        row["messages"][:2],
                        db[row["pmid"]],
                        lambda history: next(outputs),
                    )
                    assert r["scores"] == engine.grade(row, trace)
                results[group] = report.summarize(records)
                assert results[group] == m["test"][group]
    print(src.name, json.dumps(results, indent=2))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Supply test-*.tar.gz and/or agent-*.tar.gz")
    for name in sys.argv[1:]:
        import tempfile, re

        with tarfile.open(name, "r:gz") as bundle:
            members = [
                m
                for m in bundle
                if m.isfile()
                and re.fullmatch(r"(?:test|agent)-[0-9]+[.]tar[.]gz", Path(m.name).name)
            ]
            if not members:
                check(Path(name))
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    for m in members:
                        if m.size > 64000000:
                            raise ValueError(m.name)
                        target = Path(tmp) / Path(m.name).name
                        target.write_bytes(bundle.extractfile(m).read())
                        check(target)
