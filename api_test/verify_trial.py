"""Offline audit against readings of selected panels. Never writes to the database."""

from trial_extract import *
import csv
from html import escape

expected = {
    "P": [477],
    "G": [12.2, 1000, 115, 12.5],
    "F": [21.25, 34.67, 11.37, 11.93, 13.39, 17.54, 21.09, 21],
}
refs_by_paper = {"P": ["PML"], "G": ["G3BP1"] * 3 + ["Fmr1"], "F": ["FUS"] * 8}
notes = {
    "P": "PXL 含缺失，不能直接截取 PML 参考序列。",
    "G": "S7B 与附表 S1 第 5 行的同名 RNA 序列不同，需确认实验探针。蛋白列仅为参考区段，不含标签。",
    "F": "MBP-TEV-FUS 的完整构建体待核实。两种离子条件分行保留。",
}
out = []
evidence = []
total = 0
for k, (p, idx, imgs, scope) in settings.items():
    data = json.loads((trial / (k + ".json")).read_text())
    total += data["usage"]["total_tokens"]
    assert [r[fields[8]] for r in data["records"]] == expected[k]
    for i, r in enumerate(data["records"]):
        gene = refs_by_paper[k][i]
        (ref,) = json.loads((work / (gene + ".json")).read_text())["results"]
        acc = ref["primaryAccession"]
        a = {f: r.get(f) for f in fields}
        assert str(a["PMID"]) == str(rows[p]["pmid"])
        assert not any(a[f] for f in fields[9:])
        a["protein_sequence"] = None
        ion = None
        if k == "P":
            assert a["RNA_sequence"] == "UG" * 10
            panel = "正文 [100] / S3B"
            a.update(protein_source="PML-1 578–861 Δ5", RNA_source=None)
        if k == "G":
            assert (
                not a["RNA_sequence"]
                and a["protein_name"] == ["G3BP1 FL", "G3BP1 RRM", "G3BP1 LCD", "FMRP LCD"][i]
            )
            panel = "S7B / Table S1 A5:B5"
            lo, hi = [(1, 466), (340, 415), (416, 466), (478, 614)][i]
            assert acc == ("Q13283" if i < 3 else "P35922")
            seq = ref["sequence"]["value"][lo - 1 : hi]
            assert len(seq) == hi - lo + 1
            a.update(
                protein_sequence=seq,
                protein_source=f"{ref['organism']['scientificName']}_{a['protein_name'].split()[-1]}_{lo}-{hi}_WT_{acc}",
                RNA_source="FAM-labelled oligo",
            )
        if k == "F":
            ion = ["K+", "Na+"][i % 2]
            assert r["condition"].startswith("TAB-" + ion)
            panel = ["S2P", "S2S", "S3F", "S3L"][i // 2]
            assert a["RNA_name"] == ["S1", "S1_G4neg", "S2", "S2_G4neg"][i // 2]
            assert a["RNA_sequence"] in "".join((work / "F16.txt").read_text().upper().split())
            a.update(
                protein_source="MBP-TEV-FUS", RNA_source="Synthetic oligonucleotide (Table S1)"
            )
        out.append(a)
        evidence.append(
            dict(
                csv_row=len(out) + 1,
                pmcid=p,
                doi=rows[p]["doi"],
                panel=panel,
                paragraphs_sent=idx,
                image="work/" + imgs[i // 2 if k == "F" else 0] + ".png",
                ion=ion,
                condition=r["condition"],
                reported_error=r.get("reported_error"),
                uniprot_reference=acc,
                review=notes[k],
                raw_file=k + ".json",
                raw_index=i,
                model=data["model"],
                record=a,
                source=r["evidence"],
            )
        )
assert len(out) == 13
with (trial / "candidates.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fields)
    w.writeheader()
    w.writerows(out)
(trial / "evidence.jsonl").write_text(
    "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in evidence)
)
html = f"""<!doctype html><html lang="zh"><meta charset="utf-8"><title>RNAffinityDB · 试提取核对表</title>
<style>body{{font:16px/1.65 system-ui;color:#17334a;margin:4% auto;max-width:960px;padding:12px}}td,th{{text-align:left;padding:8px 14px;border-bottom:1px solid #dae4ec}}table{{width:100%;border-collapse:collapse}}th{{background:#edf6f6}}a{{color:#076e78}}img{{max-width:100%}}small{{color:#465773}}</style>
<h1>RNAffinityDB · 试提取核对表</h1>
<p>{escape(data["model"])} · 3 篇选段 · 13 条候选 · {total:,} tokens</p>
<p>已逐项核对所选图文中的 K<sub>d</sub> 数值。未评估全文召回率。原文未明确为标准差的误差只保留在证据文件中。行号含表头，离子条件请随 <a href="evidence.jsonl">证据文件</a> 一起使用。</p>"""
for k in settings:
    group = [e for e in evidence if e["raw_file"] == k + ".json"]
    html += f'<h2><a href="https://doi.org/{group[0]["doi"]}">PMID {group[0]["record"]["PMID"]}</a></h2><p>{notes[k]}</p>'
    if k == "G":
        html += "<p>S7B 显示 GGGAGGGAGGGAGGGAU（FAM），附表为 AGGGAGGGAGGGAGGGAAAAAAA。</p>"
    html += (
        "<table><tr><th>CSV 行</th><th>蛋白</th><th>RNA</th><th>出处</th>"
        + ("<th>K⁺ / nM</th><th>Na⁺ / nM</th>" if k == "F" else "<th>Kd / nM</th>")
        + "</tr>"
    )
    for j in range(0, len(group), 2 if k == "F" else 1):
        e = group[j]
        a = e["record"]
        n = e["csv_row"]
        vals = [
            f"{n}–{n + 1}" if k == "F" else n,
            a["protein_name"],
            a["RNA_name"],
            e["panel"],
            a[fields[8]],
        ]
        if k == "F":
            vals.append(group[j + 1]["record"][fields[8]])
        html += "<tr>" + "".join("<td>" + escape(str(v)) + "</td>" for v in vals) + "</tr>"
    html += (
        "</table><details><summary>查看补图</summary>"
        + "".join(
            f'<img src="{s}" alt="{s}"><br>' for s in dict.fromkeys(e["image"] for e in group)
        )
        + "</details>"
    )
(trial / "review.html").write_text(html + "</html>")
print(total, len(out))
