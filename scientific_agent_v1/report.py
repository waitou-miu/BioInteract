from engine import *
import html, tarfile, statistics


def summarize(records):
    if not records:
        raise ValueError("empty evaluation")
    return {
        "n": len(records),
        **{
            k: sum(r["scores"][k] for r in records) / len(records)
            for k in ("tool_sequence", "answer", "evidence", "completed")
        },
    }


def merge(path, rows):
    rs = [
        json.loads(s) for j in range(4) for s in (path / f"part-{j}.jsonl").read_text().splitlines()
    ]
    assert sorted(x["id"] for x in rs) == sorted(x["id"] for x in rows)
    rs.sort(key=lambda r: r["id"])
    (path / "predictions.jsonl").write_text("".join(dump(r) + "\n" for r in rs))
    metrics = summarize(rs)
    (path / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(path.name, metrics, flush=True)
    return metrics


def report(root, best):
    def get(name):
        return [json.loads(s) for s in (root / name / "predictions.jsonl").read_text().splitlines()]

    z, t = get("zero-test"), get("lora-test")
    assert [x["id"] for x in z] == [x["id"] for x in t]
    result = {
        "selected_epoch": best,
        "selection": "validation completed, evidence, answer, tool sequence, then earliest epoch",
        "test": {"zero": summarize(z), "lora": summarize(t)},
        "by_type": {},
    }
    for k in sorted(set(x["kind"] for x in z)):
        result["by_type"][k] = {
            n: summarize([x for x in a if x["kind"] == k]) for n, a in [("zero", z), ("lora", t)]
        }
    result["validation"] = {
        d.name: json.loads((d / "metrics.json").read_text())
        for d in sorted(root.glob("epoch-*"))
        if (d / "metrics.json").exists()
    }
    (root / "summary.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result["test"], indent=2))
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="920" height="490" viewBox="0 0 920 490" font-family="Arial,sans-serif"><rect width="100%" height="100%" fill="white"/>'
    ]

    def txt(x, y, s, c="#14314a", sz=17):
        svg.append(f'<text x="{x}" y="{y}" font-size="{sz}" fill="{c}">{s}</text>')

    txt(32, 47, "Qwen3-8B   /   Scientific curation tools", sz=28)
    txt(
        32,
        81,
        f"Held-out tasks   •   n = {len(z)}   •   Reconstructed evidence   •   LoRA epoch {best}",
    )
    txt(32, 115, "Zero-shot", "#526a86")
    txt(155, 115, "LoRA", "#007c70")
    for j, k in enumerate(("tool_sequence", "answer", "evidence", "completed")):
        y = 154 + j * 84
        txt(32, y + 19, k.replace("_", " ").title())
        for i, (a, c) in enumerate([(z, "#526a86"), (t, "#007c70")]):
            n = sum(r["scores"][k] for r in a)
            v = n / len(a)
            w = v * 570
            svg.append(f'<rect x="205" y="{y + 26 * i - 8}" width="{w}" height="17" fill="{c}"/>')
            txt(216 + w, y + 26 * i + 6, f"{n}/{len(a)} ({v:.0%})", c, 15)
    graph = "".join(svg) + "</svg>"
    (root / "comparison.svg").write_text(graph)
    page = (
        '<meta charset="utf-8"><title>科学工具调用评测</title><style>body{font:16px/1.6 sans-serif;max-width:960px;margin:auto;color:#16334b}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eff5f8;padding:12px}details{padding:10px;border-bottom:1px solid #ccd}svg{max-width:100%}</style>'
        + graph
        + "<p>测试集按论文留出。每条任务等权。严格完成要求调用顺序及参数、证据与答案全部正确。展开可查看模型原始输出和参考答案。</p>"
    )
    gold = {r["id"]: r for r in load("test")}
    for a, b in zip(z, t):
        g = gold[a["id"]]
        page += (
            "<details><summary>"
            + a["id"]
            + "　"
            + str(int(a["scores"]["completed"]))
            + " → "
            + str(int(b["scores"]["completed"]))
            + "</summary>"
        )
        for label, content in [
            ("任务", g["messages"][1]["content"]),
            ("参考轨迹", g["messages"][2:]),
            ("原始模型", a),
            ("微调模型", b),
        ]:
            page += (
                label
                + "<pre>"
                + html.escape(json.dumps(content, ensure_ascii=False, indent=2))
                + "</pre>"
            )
        page += "</details>"
    (root / "report.html").write_text(page)
    with tarfile.open(str(root) + ".tar.gz", "w:gz") as tar:
        for f in sorted(root.rglob("*")):
            if (
                f.is_file()
                and "adapter" not in f.parts
                and f.suffix in (".json", ".jsonl", ".html", ".svg", ".txt")
            ):
                tar.add(f, arcname=str(f.relative_to(root.parent)))
