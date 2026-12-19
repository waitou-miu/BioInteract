"""Offline logic tests with synthetic predictions, no model required."""

import tempfile, json, contextlib, io
from pathlib import Path
import train as t
import baseline as b

train, val = t.read_sets()
assert (len(train), len(val)) == (1709, 214)


class Mock:
    eos_token_id = 999999

    def apply_chat_template(self, items, **kw):
        assert kw == dict(tokenize=False, add_generation_prompt=True, enable_thinking=False)
        return items[0]["content"]

    def encode(self, s, **kw):
        return list(map(ord, s))


for r in train:
    x, y = t.encode(Mock(), r)
    n = len(r["instruction"] + "\n" + r["input"])
    assert y[:n] == [-100] * n and x[n:] == y[n:] == list(map(ord, r["output"])) + [999999]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    paths = []
    for epoch in range(1, 4):
        d = root / f"epoch-{epoch}"
        paths.append(d)
        d.mkdir()
        order = []
        for rank in range(4):
            shard = t.schedule(len(train), epoch, rank)
            assert len(shard) == 428
            order.extend(shard)
            with (d / f"part-{rank}.jsonl").open("w") as f:
                for i in range(rank, len(val), 4):
                    print(
                        json.dumps(
                            dict(
                                line=i + 1,
                                raw="bad"
                                if epoch == 1 and i == 0
                                else str(float(val[i]["output"]) + epoch),
                                ended=True,
                            )
                        ),
                        file=f,
                    )
        assert set(order) == set(range(1709)) and len(order) == 1712
        b.out = d
        with contextlib.redirect_stdout(io.StringIO()):
            b.score(val)
        t.summarize(paths, root)
    report = json.loads((root / "summary.json").read_text())
    assert report["lowest_mae_full_coverage"] == "epoch-2"
    assert report["epochs"][0]["valid"] == 213
    assert abs(report["epochs"][0]["baseline"]["mae"] - 1.0530765655162608) < 1e-9
print("PASS data hashes, masking, sharding, scoring and checkpoint selection")
