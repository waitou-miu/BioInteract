from trial_extract import *
import io, zipfile, re

dest = trial.parent / "batch17"
dest.mkdir(exist_ok=True)
docs = {
    f.name[3:]: f
    for f in sorted((root / "supplements").glob("PMC*"))
    if any(q.suffix in [".pdf", ".zip"] for q in f.iterdir())
}
assert len(docs) == 17


def source(n):
    f = docs[n]
    if list(f.glob("*.pdf")):
        q = next(f.glob("*.pdf"))
        yield q.name, q.read_bytes()
    else:
        z = zipfile.ZipFile(next(f.glob("*.zip")))
        for q in z.namelist():
            if q.endswith((".pdf", ".docx", ".xlsx")):
                yield q, z.read(q)


def prepare(n):
    import pypdfium2 as pdf, openpyxl

    data = {}
    for q, b in source(n):
        if q.endswith(".pdf"):
            doc = pdf.PdfDocument(b)
            for i, page in enumerate(doc, 1):
                t = page.get_textpage().get_text_bounded()
                data[q + "#" + str(i)] = t
                if re.search(
                    r"\bK\s*d\b|affinit|dissociation|oligonucleotide|RNA sequence|anisotropy|binding constants?",
                    t,
                    re.I,
                ):
                    print(n, i, " ".join(t.split())[:66])
        elif q.endswith(".docx"):
            x = ET.fromstring(zipfile.ZipFile(io.BytesIO(b)).read("word/document.xml"))
            data[q] = "\n".join(
                " ".join(t.text or "" for t in el.findall(".//{*}t")) for el in x.findall(".//{*}p")
            )
        elif n in ("13809887", "13401040"):
            for ws in openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True):
                data[q + "#" + ws.title] = "\n".join(
                    " | ".join(str(x or "") for x in row)
                    for row in ws.iter_rows(max_row=100, max_col=8, values_only=True)
                )
    (dest / (n + ".input.json")).write_text(json.dumps(data))


active = "13231165 13385996 13401040 13434342 13575423 13586536 13594976 13809887 13862906 13551039".split()
if __name__ == "__main__" and "--prepare" in sys.argv:
    for n in active:
        prepare(n)
images = {"13231165": [4], "13385996": [1, 2], "13434342": [2], "13594976": [4], "13809887": [3]}


def fetch(pair):
    n, j = pair
    entry = next(
        x
        for x in ET.parse(docs[n] / "s3.xml").findall(".//{*}Contents")
        if "fig" + str(j) + "." in x.findtext("{*}Key")
    )
    keypath = entry.findtext("{*}Key")
    assert re.fullmatch(r"PMC\d+\.\d+/\w+\.(jpg|webp)", keypath)
    f = dest / (n + "fig" + str(j) + "." + keypath.split(".")[-1])
    if f.exists():
        return
    try:
        with urllib.request.urlopen(
            "https://pmc-oa-opendata.s3.amazonaws.com/" + keypath, timeout=35
        ) as h:
            b = h.read()
        assert len(b) == int(entry.findtext("{*}Size"))
        f.write_bytes(b)
        print(f.name, len(b), flush=True)
    except Exception as e:
        print(n, str(e)[:100])


if __name__ == "__main__" and "--images" in sys.argv:
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, [(n, j) for n in images for j in images[n]]))
scopes = {
    "13231165": ([40, 74, 76], [7], "Fig 4A RNA rows only."),
    "13385996": ([27, 31, 37, 48, 50, 55, 57], [], "Fig 1F and 2H/I."),
    "13434342": ([30, 58, 70, 73], [5], "Fig 2 crRNA only."),
    "13575423": ([14, 71, 73, 93], [6, 7], "Supplementary Fig S6B."),
    "13586536": (
        [33, 35, 51, 54],
        [23, 24],
        "S7 and S8 Dhh1 alone only. Separate nucleotide conditions.",
    ),
    "13594976": (
        [20, 24, 25, 29, 65, 67, 69, 70, 71] + list(range(90, 100)),
        [4],
        "Table 1 rightmost RNA column, E1 in text and Fig 4C. Exclude duplexes.",
    ),
    "13809887": ([59, 90, 92], [], "Fig 3 RNA affinity only."),
    "13862906": ([27, 87, 92], [], "Linear RNA only."),
}


def payload(n):
    from PIL import Image
    import pypdfium2 as pdf

    p = "PMC" + n
    d = blocks(rows[p])
    idx, pages, scope = scopes[n]
    a = json.loads((dest / (n + ".input.json")).read_text())
    t = scope + " PMID " + rows[p]["pmid"] + "\n" + "\n".join(f"[{i}] {d[i]}" for i in idx)
    for q, v in a.items():
        if q.endswith(tuple("#" + str(j) for j in pages)):
            t += "\n" + q + "\n" + v[:4500]
    if n == "13594976":
        x = ET.parse(root / rows[p]["file"])
        t += "\n" + "\n".join(" | ".join("".join(c.itertext()) for c in tr) for tr in x.iter("tr"))
    if n in ("13575423", "13231165"):
        doc = pdf.PdfDocument(next(b for q, b in source(n) if q.endswith(".pdf")))
        for j in [6, 7] if n == "13575423" else [7]:
            doc[j - 1].render(scale=2).to_pil().save(dest / f"{n}si{j}.png")
    c = [dict(type="text", text=t)]
    for f in sorted(dest.glob(n + "*")):
        if f.suffix not in [".jpg", ".webp", ".png"]:
            continue
        b = io.BytesIO()
        Image.open(f).convert("RGB").save(b, "PNG")
        c.extend(
            [
                dict(type="text", text=f.name),
                dict(
                    type="image_url",
                    image_url={
                        "url": "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
                    },
                ),
            ]
        )
    instructions = (
        prompt
        + " Include explicitly printed apparent KD labelled as such. Convert µM to nM by multiplying by 1000. Exclude approximations, duplex and multi-protein combinations. Keep original value, unit, error and location in evidence. Do not duplicate across sources. Do not reconstruct incomplete sequences. For ambiguous measurements return flags only."
    )
    return json.dumps(
        dict(
            model=MODEL,
            temperature=0,
            enable_thinking=False,
            max_tokens=9500,
            response_format={"type": "json_object"},
            messages=[dict(role="system", content=instructions), dict(role="user", content=c)],
        )
    ).encode()


def run_one(n):
    f = dest / (n + ".json")
    raw = payload(n)
    digest = hashlib.sha256(raw).hexdigest()
    if f.exists():
        assert json.loads(f.read_text())["sha256"] == digest
        return
    if "--run" not in sys.argv:
        print(n, len(raw))
        return
    req = urllib.request.Request(
        "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        data=raw,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=220) as h:
            res = json.load(h)
        item = json.loads(res["choices"][0]["message"]["content"])
        item.update(model=MODEL, usage=res["usage"], sha256=digest)
        f.write_text(json.dumps(item, ensure_ascii=False, indent=2))
        print(n, len(item["records"]), item["usage"]["total_tokens"], flush=True)
    except Exception as e:
        print(n, type(e).__name__, getattr(e, "code", None), flush=True)


if __name__ == "__main__" and ("--run" in sys.argv or "--check" in sys.argv):
    if "--run" in sys.argv:
        token = api_key()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(run_one, scopes))


def lookup(g):
    import urllib.parse

    name, org = g
    f = dest / (name + ".ref.json")
    if f.exists():
        return
    query = f"(gene_exact:{name}) AND (organism_id:{org}) AND (reviewed:true)"
    url = "https://rest.uniprot.org/uniprotkb/search?" + urllib.parse.urlencode(
        dict(
            query=query,
            format="json",
            fields="accession,id,gene_names,organism_name,length,sequence",
        )
    )
    try:
        with urllib.request.urlopen(url, timeout=35) as h:
            b = h.read()
        print(
            name,
            [(a["primaryAccession"], a["sequence"]["length"]) for a in json.loads(b)["results"]],
        )
        f.write_bytes(b)
    except Exception as e:
        print(name, type(e).__name__)


if __name__ == "__main__" and "--refs" in sys.argv:
    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                lookup,
                [
                    ("ECD", 9606),
                    ("MECP2", 9606),
                    ("TRM10", 559292),
                    ("DHH1", 284812),
                    ("PABPC1", 9606),
                ],
            )
        )
