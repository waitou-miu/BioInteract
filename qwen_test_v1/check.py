"""Use synthetic predictions to check scoring and chart structure without GPU access."""

import json, tempfile, sys, xml.etree.ElementTree as ET
from pathlib import Path
import run, charts

epochs = [
    dict(
        baseline=dict(mae=1.0530765655162608, rmse=1.3393843340118659),
        valid_only=dict(mae=a, rmse=b),
        pearson_valid=c,
    )
    for a, b, c in [
        (1.1325233644859813, 1.453549313740898, 0.31493782408646165),
        (0.7982710280373831, 1.019168847731776, 0.6736736356841477),
        (0.6808878504672897, 0.9495628605670213, 0.7260604970612023),
    ]
]
if __name__ == "__main__":
    charts.training(Path("validation.svg"), epochs)
    with tempfile.TemporaryDirectory() as tmp:
        run.out = p = Path(tmp)
        rows = [dict(output=str(i % 9)) for i in range(214)]
        for name in ["zero", "epoch-3"]:
            for j in range(4):
                (p / f"{name}-{j}.jsonl").write_text(
                    "".join(
                        json.dumps(dict(line=i + 1, raw=str(i % 9), ended=i != 0)) + "\n"
                        for i in range(j, 214, 4)
                    )
                )
        m = {name: run.score(rows, name, 4.0) for name in ("zero", "epoch-3")}
        m["baseline"] = dict(mae=1, rmse=2)
        assert m["zero"]["valid"] == 213 and abs(m["epoch-3"]["spearman"] - 1) < 1e-9
        charts.render(p, m, epochs, run.read(p / "epoch-3-predictions.jsonl"))
        for f in p.glob("*.svg"):
            ET.parse(f)
        assert (p / "report.html").read_text().count("data:image/svg+xml") == 3
        print("PASS")
