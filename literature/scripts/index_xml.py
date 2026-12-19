from supplement import *

idx = ROOT / "index"
valid = []
pending = []
outside = []
for j in J:
    md = ROOT / j / "metadata"
    archive = ROOT / "outside_window" / j
    archive.mkdir(parents=True, exist_ok=True)
    for r in db(j).values():
        p = xmlpath(r)
        r.update(
            status="", file="", source="", sha256="", body_chars="", epub_xml="", xml_license=""
        )
        if r["scope"] != "in":
            r["status"] = "outside_window"
            if p.exists() and not (archive / p.name).exists():
                p.rename(archive / p.name)
            if (archive / p.name).exists():
                r["file"] = str((archive / p.name).relative_to(ROOT))
            outside.append(r)
            continue
        if not p.exists():
            r["status"] = (
                "embargo"
                if r["release"] > last
                else "xml_unavailable"
                if r["pmcid"]
                else "no_pmcid"
            )
            pending.append(r)
            continue
        b = p.read_bytes()
        el = E.fromstring(b)
        ids = {x.get("pub-id-type"): x.text for x in el.findall("./front/article-meta/article-id")}
        assert (
            ids["pmcid"] == r["pmcid"] and ids["doi"].lower() == r["doi"].lower() and check(el, r)
        )
        sf = md / (r["pmcid"] + ".source")
        r.update(
            status="xml",
            file=str(p.relative_to(ROOT)),
            source=sf.read_text()
            if sf.exists()
            else ncbi("efetch", db="pmc", id=r["pmcid"][3:], retmode="xml"),
            sha256=hashlib.sha256(b).hexdigest(),
            body_chars=len("".join(el.find("body").itertext()).strip()),
            epub_xml=next(
                (
                    v.get("iso-8601-date", "")
                    for v in el.findall("./front/article-meta/pub-date")
                    if v.get("pub-type") == "epub"
                ),
                "",
            ),
            xml_license=";".join(
                x.get("{http://www.w3.org/1999/xlink}href", "")
                for x in el.findall("./front/article-meta/permissions/license")
            ),
        )
        if not r["epub_xml"] and r["date_source"] == "PubMed":
            print("verify date", r["doi"])
        if r["epub_xml"] and r["date_source"] == "PubMed":
            r.update(published=r["epub_xml"], date_source="PMC epub")
        valid.append(r)
    assert len(list((ROOT / j / "xml").glob("*.xml"))) == sum(r["journal"] == j for r in valid)
assert len(set(x["sha256"] for x in valid)) == len(valid)
for n, l in [
    ("articles", valid + pending),
    ("xml_ready", valid),
    ("pending", pending),
    ("outside_window", outside),
]:
    savecsv(idx / (n + ".csv"), sorted(l, key=lambda r: (r["journal"], r["published"], r["doi"])))
    print(n, Counter((r["journal"], r["status"]) for r in l))
print(
    "date diff outside",
    [
        (r["doi"], r["epub_xml"])
        for r in valid
        if r["epub_xml"] and not first <= r["epub_xml"] <= last
    ][:8],
)
print("types", Counter(x["types"].split(";")[0] for x in valid))
