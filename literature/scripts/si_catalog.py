"""Offline audit and index of original supplements. Never execute archive contents."""

from si_resume import jobs, papers, out, root, ET, check, hashlib, json, Path
from collections import Counter
import sys, html

esc = html.escape
items = []
pending = []
counts = Counter()
for r in papers:
    p = r["pmcid"]
    d = out / p
    x = ET.parse(root / r["journal"] / "xml" / (p + ".xml"))
    cited = sorted(
        {
            e.get("{http://www.w3.org/1999/xlink}href")
            for e in x.iter()
            if e.tag in ("media", "supplementary-material", "inline-supplementary-material")
        }
        - {None}
    )
    links = sorted(
        {
            u.replace("http://", "https://")
            for e in x.iter("ext-link")
            for u in [e.get("{http://www.w3.org/1999/xlink}href", "")]
            if "/lookup/suppl/" in u
        }
    )
    meta = dict(
        pmcid=p,
        doi=r["doi"],
        journal=r["journal"],
        title=r["title"],
        xml="../" + r["journal"] + "/xml/" + p + ".xml",
        cited=cited,
        links=links,
        files=[],
    )
    for path, url, length, etag, parts in jobs():
        if path.parent != d or not path.exists():
            continue
        assert path.name in cited
        b = path.read_bytes()
        assert len(b) == length
        calc = hashlib.md5(b).hexdigest()
        if "-" in etag:
            for m in (8, 5, 6, 7, 9, 10):
                step = m * 1024**2
                digests = [hashlib.md5(b[i : i + step]).digest() for i in range(0, length, step)]
                calc = hashlib.md5(b"".join(digests)).hexdigest() + "-" + str(len(digests))
                if calc == etag:
                    break
        assert calc == etag, (path.name, etag, calc)
        members = check(path, path.name)
        origin = json.loads((d / (path.name + ".source.json")).read_text())
        assert origin["sha256"] == hashlib.sha256(b).hexdigest()
        origin.update(etag=etag, members=members)
        meta["files"].append(origin)
        counts.update([path.suffix])
    if not meta["files"]:
        pending.append(p)
        meta["status"] = "未取得附件"
        if r["journal"] == "RNA":
            meta["note"] = "PMC 开放存储未列附件，Europe PMC 未返回附件包。" + (
                "期刊附件页返回 HTTP 403。"
                if links
                else "XML 列有 6 项附件，待从有权限的来源补齐。"
            )
    else:
        meta["status"] = "已校验"
    items.append(meta)
    if "--final" in sys.argv:
        (d / "inventory.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
n = sum(len(i["files"]) for i in items)
size = sum(f["bytes"] for i in items for f in i["files"])
print(n, size, counts, pending)
if "--final" not in sys.argv:
    sys.exit()
(out / "manifest.jsonl").write_text(
    "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items)
)
lines = [
    "# RNAffinityDB 文献补充材料",
    "",
    f"范围为第一阶段保留的 {len(items)} 篇论文。{len(items) - len(pending)} 篇已取得附件，共 {n} 个原文件，{size / 1024**2:.2f} MiB。",
    "",
    "文件按 PMCID 保存。已比对 PMC 存储对象的长度和 ETag，记录 SHA-256，检查 PDF 文件头尾及 ZIP 内部 CRC。ZIP 保留原包，包内文件未重复计数。未检查附录内容是否足够入库。",
    "",
    "## 待补齐",
    "",
]
for i in items:
    if i["files"]:
        continue
    lines.extend(
        [
            f"### [{i['pmcid']}](https://doi.org/{i['doi']})",
            i["title"],
            "",
            i.get("note", "") + "  " + " ".join("[期刊附件入口](" + u + ")" for u in i["links"]),
            "",
        ]
    )
    lines.extend("- " + s for s in i["cited"])
    lines.append("")
lines.extend(["## 已校验的附件", ""])
for i in items:
    for f in i["files"]:
        p = i["pmcid"]
        name = f["name"]
        lines.extend(
            [
                f"### [{p}](https://doi.org/{i['doi']})",
                i["title"],
                "",
                f"[正文 XML]({i['xml']}) · [{name}]({p}/{name}) · {f['bytes'] / 1024**2:.2f} MiB",
                "",
            ]
        )
        if f["members"]:
            lines.extend(["包内目录", ""] + ["- " + m for m in f["members"]] + [""])
(out / "README.md").write_text("\n".join(lines))
