"""Offline whole-article Boolean keyword screen; no network calls."""

import csv, re, unicodedata, xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter

root = Path(__file__).resolve().parents[1] / "20260523-20261217"
out = root / "screen_v1"


def content(p):
    x = ET.parse(p)
    parts = (
        x.findall("./front/article-meta/title-group/article-title")
        + x.findall("./front/article-meta/abstract")
        + x.findall("./body")
        + x.findall("./floats-group")
    )
    for el in parts:
        for t in el.iter():
            if t.tag in (
                "p",
                "td",
                "th",
                "title",
                "label",
                "caption",
                "sec",
                "list-item",
                "break",
                "tr",
                "fig",
                "table-wrap",
            ):
                t.tail = " " + (t.tail or "")
            if t.tag in ("ref-list", "permissions"):
                t.clear()
    text = unicodedata.normalize("NFKC", " ".join("".join(i.itertext()) for i in parts))
    return " ".join(re.sub("[‐‑‒–—−]", "-", text.replace("\u200b", "").replace("\xad", "")).split())


methods = {
    "EMSA": r"EMSAs?|electrophoretic mobility[ -]shift(?: assays?)?|(?:gel|mobility)[ -]shift assays?|gel retardation",
    "SPR": r"SPR|surface plasmon resonance",
    "BLI": r"BLI|bio[ -]?layer interferometry",
    "ITC": r"ITC|isothermal titration calorimetry",
    "MST": r"MST|microscale thermophoresis",
    "fluorescence": r"fluorescen(?:ce|t)[ -](?:polarization|polarisation|anisotropy|titrations?|quenching|binding assays?)|fluorescence[ -]based binding assays?|anisotropy assays?",
    "filter binding": r"filter[ -]binding|nitrocellulose filter retention|double[ -]filter assays?",
    "other": r"(?:NMR|chemical shift) titrations?|equilibrium dialysis|analytical ultracentrifugation|(?:competition|displacement) (?:binding )?assays?|(?:time.resolved |sm)?FRET",
}
affinity = {
    "KD": r"K[ _-]?d(?:[ ,_-]?(?:app|apparent))?|K[ _-]?D[ ,_-]?obs",
    "constant": r"(?:(?:equilibrium|apparent) )?(?:dissociation|binding|association|affinity) constants?",
    "kinetics": r"k[ _-]?(?:on|off|dis)|(?:association|dissociation) rate constants?",
    "affinity": r"(?:binding|apparent|relative|equilibrium|RNA[- ]binding) affinit(?:y|ies)|affinit(?:y|ies) (?:of|for|to)",
}
rna = {"RNA": r"(?:[a-zA-Z0-9]{0,10}RNA(?:s)?|ribonucleic acids?)"}
interaction = {
    "interaction": r"RNA[ -](?:binding|bound|recognition|protein|ligand)|(?:binds?|binding|bound) (?:directly )?(?:to )?(?:(?:a|the|an) )?(?:[a-z0-9-]+ ){0,3}[a-z]{0,6}RNAs?|protein[ -]RNA|ribonucleoprotein|RBP[s]?"
}


def compile_set(group):
    return {
        k: re.compile(r"(?<![a-zA-Z0-9])(?:" + v + r")(?![a-zA-Z0-9])", re.I)
        for k, v in group.items()
    }


def scan():
    groups = [compile_set(g) for g in (methods, affinity, rna, interaction)]
    with (root / "index/xml_ready.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            text = content(root / r["file"])
            a, b, c, d = [{k for k, v in group.items() if v.search(text)} for group in groups]
            yield r, a, b, c, d


if __name__ == "__main__":
    import json

    out.mkdir(exist_ok=True)
    total = Counter()
    candidates = []
    audit = []
    title_re = compile_set(rna)["RNA"]
    for r, a, b, c, d in scan():
        title = bool(title_re.search(r["title"]))
        broad = bool(a and b and c)
        focused = bool(a and b and (title or d))
        strict = bool(a and b - {"affinity"} and (title or d))
        for name, flag in [("wide", broad), ("v1", focused), ("strict", strict)]:
            if flag:
                total[(name, r["journal"])] += 1
        row = {k: r[k] for k in ("journal", "pmid", "pmcid", "doi", "published", "title", "file")}
        row.update(
            methods=sorted(a),
            affinity=sorted(b),
            rna_in_title=title,
            interaction=bool(d),
            wide=broad,
            v1=focused,
            strict=strict,
        )
        audit.append(row)
        if focused:
            candidates.append(row)
    for name, data in [("candidates", candidates), ("comparison", audit)]:
        (out / (name + ".jsonl")).write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf8"
        )
    print(total, len(audit), len(candidates))
    print("added", [(r["title"][:64]) for r in candidates if not r["interaction"]])
    lines = [
        "# RNAffinityDB 全文预筛 v1",
        "",
        f"共 {len(audit)} 篇，保留 {len(candidates)} 篇。仅为待核验文献，尚未提取实验数据。",
        "",
        "检索标题、摘要、正文（含图注及表格），排除文末参考文献。方法词、亲和力词、RNA 相关线索三组均需命中，组内任选。RNA 线索指标题含 RNA 类词或全文含相互作用表述。",
        "",
        "| 版本 | NAR | RNA | 合计 |",
        "|---|---:|---:|---:|",
    ]
    for name, label in [
        ("wide", "宽松 · 全文含 RNA 类词"),
        ("v1", "推荐 · 改用 RNA 相关线索"),
        ("strict", "严格 · 在推荐版中去掉泛亲和力词"),
    ]:
        n, m = total[(name, "NAR")], total[(name, "RNA")]
        lines.append(f"| {label} | {n} | {m} | {n + m} |")
    lines += [
        "",
        "候选清单见 candidates.jsonl，三版命中详情见 comparison.jsonl。文件路径相对于上一级目录。精确关键词见 [筛选脚本](../../scripts/screen.py)。",
    ]
    for j in ["NAR", "RNA"]:
        lines += ["", "## " + j, ""]
        for r in candidates:
            if r["journal"] == j:
                lines.append(
                    f"- [{r['pmcid']}](../{r['file']})  {r['title']}  ·  {', '.join(r['methods'] + r['affinity'])}"
                )
    (out / "README.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    assert len({r["pmcid"] for r in candidates}) == len(candidates) and all(
        (root / r["file"]).exists() for r in candidates
    )
