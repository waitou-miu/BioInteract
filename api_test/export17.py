"""Offline reconciliation of reviewed figures and tables. No changes to original workbook."""

from batch17 import *
import csv, html
from collections import Counter

items = [json.loads(s) for s in (trial / "evidence.jsonl").read_text().splitlines()]
for e in items:
    e.update(
        raw_file="../pilot/" + e["raw_file"],
        image="../pilot/" + e["image"],
        origin="试跑",
        endpoint="Kd",
        condition_label=e.get("ion") or "见原文",
    )


def si(n, j):
    return list(json.loads((dest / (n + ".input.json")).read_text()).values())[j - 1]


def ref(g):
    (r,) = json.loads((dest / (g + ".ref.json")).read_text())["results"]
    return r["primaryAccession"], r["sequence"]["value"]


def add(
    n,
    i,
    protein,
    rna,
    k,
    err,
    panel,
    seq=None,
    ps=None,
    condition="",
    note="",
    errtype="未定",
    source=None,
):
    p = "PMC" + n
    paper = rows[p]
    gene = {
        "13385996": "ECD",
        "13586536": "DHH1",
        "13575423": "TRM10",
        "13594976": "MECP2",
        "13862906": "PABPC1",
    }.get(n)
    acc = ref(gene)[0] if gene else None
    method = {
        "13385996": "Fluorescence polarization",
        "13586536": "Fluorescence polarization",
        "13594976": "Fluorescence anisotropy",
        "13575423": "Fluorescence anisotropy",
    }.get(n, "EMSA")
    raw = json.loads((dest / (n + ".json")).read_text())["records"][i] if i is not None else {}
    if raw:
        assert raw[fields[8]] == k, (n, k, i)
    if seq:
        assert re.fullmatch("[ACGU]+", seq)
    if ps:
        assert re.fullmatch("[A-Z]+", ps)
    if n == "13594976" and protein == "MeCP2 E1":
        acc = "P51608-2"
    a = dict(
        zip(
            fields,
            [
                paper["pmid"],
                method,
                protein,
                source or acc,
                ps,
                rna,
                {
                    "13385996": "5′-6-FAM-Sp9",
                    "13586536": "5′ fluorescein",
                    "13862906": "5′ Alexa Fluor 488",
                    "13575423": "5′-FAM",
                }.get(n),
                seq,
                k,
                err if errtype == "SD" else None,
                None,
                None,
            ],
        )
    )
    items.append(
        dict(
            csv_row=len(items) + 2,
            pmcid=p,
            doi=paper["doi"],
            panel=panel,
            record=a,
            condition_label=condition,
            condition=condition,
            endpoint="Kd,app" if n in ["13575423", "13594976", "13809887"] else "Kd",
            reported_error=err,
            error_type=errtype,
            review=note,
            uniprot_reference=acc,
            origin="Qwen + 核对" if raw else "原文补录",
            raw_file=n + ".json" if raw else None,
            raw_index=i,
            model=MODEL if raw else None,
            source=raw.get("evidence"),
            sequence_corrected=bool(raw and seq != raw.get("RNA_sequence")),
        )
    )


n = "13385996"
table = "".join(
    next(
        s for s in json.loads((dest / (n + ".input.json")).read_text()).values() if "FP Assay" in s
    )
    .split("FP Assay")[-1]
    .split()
)
probes = re.findall("5’-6-FAM-Sp9([ACGU]+)", table.replace("U5snRNA", "_U5snRNA"))
assert list(map(len, probes)) == [42, 15, 16, 41], list(map(len, probes))
wt = ref("ECD")[1]
for j, (name, idx, k, err, fig) in enumerate(
    [
        ("Probe A", 0, 4500, 900, "1F"),
        ("Probe A", 0, 9300, 2500, "1F"),
        ("Purine Exclusive", 1, 7100, 1900, "2H"),
        ("Probe B", 2, 4700, 1200, "2I"),
        ("U5 5′ 41nt", 3, 3400, 800, "8C"),
        ("U5 5′ 41nt", 3, 9700, 2200, "8C"),
    ]
):
    mut = j in [1, 5]
    add(
        n,
        j if j < 4 else None,
        "ECD " + ("Δ135–148" if mut else "WT"),
        name,
        k,
        err,
        "Fig. " + fig + " / S1 FP",
        probes[idx],
        wt[:134] + wt[148:] if mut else wt,
        note="按附表 FP 探针全长录入。蛋白按参考序列及缺失区间映射，标签未计。",
    )
n = "13434342"
add(
    n,
    0,
    "LbCas12a",
    "crRNA",
    250,
    None,
    "Fig. 2H",
    note="附表有多个 crRNA，无法唯一对应到该图。蛋白编号待核。",
)
n = "13575423"
wt = ref("TRM10")[1]
for j, (variant, k, err, ps) in enumerate(
    [
        ("WT", 19.2, 3, wt),
        ("Δ47", 25.4, 5, wt[47:]),
        ("Δ63", 18.3, 4.9, None),
        ("8A", 54.1, 8.9, None),
    ]
):
    add(
        n,
        j,
        "Trm10 " + variant,
        "tRNA Gly-GCC",
        k,
        err,
        "Fig. S6A/B",
        ps=ps,
        errtype="传播误差",
        note="Δ63 与横轴 Δ64 不一致。8A 未重建。" if j >= 2 else "参考区段不含 His 标签。",
    )
n = "13586536"
for j, (cond, k, err) in enumerate(
    zip(
        ["无核苷酸", "ATP", "ADP-BeFx", "ADP-AlF4", "ADP", "ADP-BeFx"],
        [7000, 7500, 7500, 7000, 9100, 6300],
        [600, 600, 700, 600, 800, 400],
    )
):
    add(
        n,
        j if j < 5 else None,
        "Dhh1",
        "U20",
        k,
        err,
        "Table S7 / Fig. 1g" if j < 5 else "Table S8 / Fig. 2g",
        "U" * 20,
        ref("DHH1")[1],
        cond,
        "裂殖酵母全长参考序列。S7、S8 在相同核苷酸条件下结果不同，保留表号。",
        "SD",
    )
n = "13594976"
st = "".join((si(n, 2) + "\n" + si(n, 3)).split())
e2, e1 = re.findall("ENLYFQSNA([A-Z]+?)(?:FLMeCP2|MBD78)", st)
assert e2 == ref("MECP2")[1] and len(e1) == 498
parts = [re.match("[A-Z]+", x)[0] for x in st.split("HSSENLYFQSH")[1:]]
mbd = parts[1][:130]
assert mbd == e2[77:207]
ts = "".join(si(n, 4).split())


def oligo(label):
    m = re.search("ssRNA" + label + "([ACGU]+)[53][’\x27]-(?:6FAM|AF488)([0-9]+)nt", ts)
    assert m and len(m[1]) == int(m[2]), label
    return m[1]


rna = oligo("Rncr3_1")
for j, (v, k, err) in enumerate(
    zip(
        [
            "MeCP2 E2",
            "MBD-ID",
            "MBD-ID R167W",
            "MBD-ID K174Q",
            "MBD-ID R190H",
            "MBD-ID K(171–174)A",
            "MiniGene",
            "MeCP2 E1",
        ],
        [8, 5, 22, 21, 23, 35, 35, 9],
        [3, 1, 1, 3, 6, 5, 9, 2],
    )
):
    ps = [e2, mbd, None, parts[3][:130], parts[4][:130], parts[5][:130], parts[6], e1][j]
    note = "正文 R167W 与附表 R168W 冲突，蛋白序列留空。" if j == 2 else "蛋白取自 S1，不含标签。"
    add(
        n,
        {1: 1, 7: 0}.get(j),
        v,
        "Rncr3_1",
        k,
        err,
        ("Table 1" if j < 7 else "正文 [65]") + " / S1–2",
        rna,
        ps,
        note=note,
    )
for j, (name, k, err) in enumerate(
    zip(
        ["Rncr3_3", "Rncr3_2", "Gas5", "7SK-GAGA", "Env8_31nt", "Env8_20nt"],
        [2.4, 3.6, 4.1, 10, 13, 150],
        [0.2, 0.6, 0.2, 2, 5, 20],
    )
):
    add(
        n,
        j + 2,
        "MBD-ID",
        name,
        k,
        err,
        "Fig. 4C / S1–2",
        oligo(name),
        mbd,
        errtype="SEM",
        note="附表 S1 蛋白区段 78–207，S2 核对 RNA 长度。",
    )
n = "13809887"
for j, (v, k, ci) in enumerate(
    zip(
        ["N-deletion", "C-deletion", "N/C-deletion"],
        [1100, 780, 3600],
        ["670–2000", "360–1700", "1900–7000"],
    )
):
    add(
        n,
        j + 1,
        "RNase E " + v,
        "721-nt RNA",
        k,
        ci,
        "Fig. 3D",
        errtype="95% CI",
        note="表观多位点结合，构建体边界及 RNA 序列待核。",
    )
n = "13862906"
seq = re.search("/5Alex488N/([ACGU]+)", "".join(si(n, 34).split("AF488-rN56")[-1].split()))[1]
assert len(seq) == 56
add(
    n,
    0,
    "PABPC1-His",
    "linear AF488-rN56",
    11.7,
    1,
    "正文 [92] / SI p.34",
    seq,
    ref("PABPC1")[1],
    note="线性探针含 30 nt poly(A)，全长 56 nt。参考蛋白未含 C 端标签。",
    source="P11940 / NP_002559.2 C-terminal His",
)
review = {
    "13231165": "Fig. 4A 仅有散点。正文 [74] 为近似值，暂不录入。",
    "13366004": "HTLV-1 相关研究，仅登记文献信息，未提取实验记录。",
    "13401040": "正文 [26,102] 为 DNA 适配体 SPR。[104] RNA BLI 未见明确 Kd。",
    "13462270": "正文 [61] 为双链底物。单链相关的 ATPase 活性不作 Kd。",
    "13551039": "正文 [52] 是近似值，暂不录入。",
    "13768812": "毒素相关研究，仅登记文献信息，未提取实验记录。",
    "13844232": "正文 [71] 的探针含非标准碱基 8-azaN，排除。",
    "13809887": "Fig. 3D 全长蛋白 220 nM 与 95% CI 14–36 不一致，另 3 条保留。",
    "13862906": "仅保留线性探针。多尾结构不纳入。",
    "13594976": "已补录表 1 漏项。K(171–174)A 的 S1 序列比对显示 171、174、175 位变化，需核对。",
    "13586536": "S7 和 S8 的 ADP-BeFx 对照分别保留。",
}
for e in items:
    a = e["record"]
    if a["protein_name"] == "MBD-ID K(171–174)A":
        e["review"] = review["13594976"]
        a["protein_sequence"] = None
    if e["origin"] == "试跑" and a["protein_name"].startswith(("FMRP", "G3BP1")):
        a["protein_source"] = a["protein_source"].replace("_WT_", "_")
    if a["protein_name"] == "Trm10 Δ47":
        a["protein_sequence"] = None
        e["review"] = "正文 Δ47 与 S6A 序列起点有待核对。"
    assert list(a) == fields or set(a) == set(fields)
    assert not a["RNA_sequence"] or re.fullmatch("[ACGU]+", a["RNA_sequence"])
    assert rows[e["pmcid"]]["pmid"] == str(a["PMID"])
    if e.get("raw_file"):
        assert (dest / e["raw_file"]).exists()
counts = Counter(e["pmcid"][3:] for e in items)
assert len(items) == 48 and sum(counts.values()) == 48 and len(counts) == 10
stats = []
for n in docs:
    p = "PMC" + n
    state = "仅登记" if n in ["13366004", "13768812"] else ("候选" if counts[n] else "暂不纳入")
    stats.append(
        dict(
            pmcid=p,
            pmid=rows[p]["pmid"],
            doi=rows[p]["doi"],
            title=blocks(rows[p])[1],
            status=state,
            count=counts[n],
            note=review.get(n, ""),
        )
    )


def csv_write(name, keys, data):
    with (dest / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(data)


csv_write("candidates.csv", fields, [e["record"] for e in items])
csv_write("papers.csv", list(stats[0]), stats)
(dest / "evidence.jsonl").write_text(
    "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in items)
)
with (dest / "candidates.csv").open(encoding="utf-8-sig") as f:
    data = list(csv.reader(f))
    assert data[0] == fields and len(data) == 49 and all(len(r) == 12 for r in data)
    for i, e in enumerate(items, 2):
        assert (
            i == e["csv_row"]
            and data[i - 1][0] == str(e["record"]["PMID"])
            and float(data[i - 1][8]) == e["record"][fields[8]]
        )
esc = html.escape
both = sum(bool(e["record"]["protein_sequence"] and e["record"]["RNA_sequence"]) for e in items)
rn = sum(bool(e["record"]["RNA_sequence"]) for e in items)
pn = sum(bool(e["record"]["protein_sequence"]) for e in items)
print(both, rn, pn, Counter(s["status"] for s in stats))
page = f"""<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>17 篇文献核对表</title>
<style>body{{margin:3% auto;max-width:1180px;color:#17344a;font:15px/1.6 system-ui;padding:16px}}th,td{{padding:9px;text-align:left;border-bottom:1px solid #dae4ec}}th{{background:#e6f3f3}}a{{color:#056b74}}table{{width:100%;border-collapse:collapse}}p{{max-width:82ch}}.box{{overflow:auto}}small{{color:#45647b}}summary{{cursor:pointer}}code{{overflow-wrap:anywhere}}h2{{margin-top:40px}}b{{color:#006566}}</style>
<h1>RNAffinityDB · 17 篇文献核对表</h1><p>10 篇产生 48 条候选，其中 13 条来自试跑，26 条经 Qwen 提取后核对，9 条直接从原文补录。5 篇暂不纳入，2 篇仅登记。仅核对选定图表和段落，未评估全文召回率。</p>
<p>RNA 序列有 {rn} 条，蛋白序列有 {pn} 条，两者均有 {both} 条。蛋白序列含参考映射，未统一验证实验标签、切割残基及全部突变。空白表示证据不足。旧版 RNAffinityDB_v1.0_20261004 主表未匹配到这 17 个 PMID。</p>
<p><a href="candidates.csv">12 列 CSV</a>　<a href="evidence.jsonl">逐行证据</a>　<a href="papers.csv">文献清单</a></p>
<p>行号含表头。Kd、表观 Kd 及数值误差均按 nM 展示。未注明类型的误差保留原标记。条件和误差类型保存在证据文件中，请勿按蛋白和 RNA 名直接去重。点击行号查看序列与来源。</p>"""
for s in sorted(stats, key=lambda s: not s["count"]):
    n = s["pmcid"][3:]
    page += f"""<h2>{s["status"]} · <a href="https://doi.org/{esc(s["doi"])}">{s["pmid"]}</a> · {s["count"]} 条</h2><small>{esc(s["title"])}</small><p>{esc(s["note"])}</p>"""
    if not s["count"]:
        continue
    page += '<div class="box"><table><tr><th>行</th><th>蛋白</th><th>RNA</th><th>测量与条件</th><th>nM</th><th>出处</th><th>核对说明</th></tr>'
    for e in items:
        if e["pmcid"] != s["pmcid"]:
            continue
        a = e["record"]
        err = e.get("reported_error")
        unit = e.get("error_type", "")
        value = str(a[fields[8]]) + (
            " " + (str(err) if isinstance(err, str) else "± " + str(err)) + " " + unit
            if err
            else ""
        )
        details = (
            "<details><summary>"
            + str(e["csv_row"])
            + "</summary>"
            + esc(e["origin"])
            + "<br>"
            + esc(str(e.get("uniprot_reference") or "待核"))
            + "<br><code>"
            + esc(a["protein_sequence"] or "—")
            + "<br>"
            + esc(a["RNA_sequence"] or "—")
            + "</code></details>"
        )
        page += (
            "<tr><td>"
            + details
            + "</td>"
            + "".join(
                "<td>" + esc(str(v)) + "</td>"
                for v in [
                    a["protein_name"],
                    a["RNA_name"],
                    e["endpoint"] + " " + e["condition_label"],
                    value,
                    e["panel"],
                    e["review"],
                ]
            )
            + "</tr>"
        )
    page += "</table></div>"
(dest / "review.html").write_text(page + "</html>")
