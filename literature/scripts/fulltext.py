from download import *
from collections import Counter


def rows(j):
    return list(csv.DictReader((ROOT / j / "metadata/pubmed.csv").open(encoding="utf-8-sig")))


def xmlpath(r):
    return ROOT / r["journal"] / "xml" / (r["pmcid"] + ".xml")


def check(el, r):
    ids = {i.get("pub-id-type"): i.text for i in el.findall("./front/article-meta/article-id")}
    idok = (
        any(ids.get(k, "").lstrip("PMC") == r["pmcid"][3:] for k in ["pmc", "pmcid", "pmcaid"])
        or ids.get("doi", "").lower() == r["doi"].lower()
    )
    body = el.find("body")
    return idok and body is not None and bool("".join(body.itertext()).strip())


def fetch(rr):
    url = ncbi("efetch", db="pmc", id=",".join(r["pmcid"][3:] for r in rr), retmode="xml")
    for i in range(3):
        try:
            root = E.fromstring(get(url, 90))
            if root.tag not in ("pmc-articleset", "article", "book-part-wrapper"):
                raise ValueError(str(root.tag))
            break
        except Exception as exc:
            log("efetch", rr[0]["pmcid"], str(exc)[:140])
            if i == 2:
                return
            time.sleep(2 + i * 3)
    cnt = 0
    for el in [root] if root.tag == "article" else root.findall("article"):
        for r in rr:
            if check(el, r):
                write(xmlpath(r), E.tostring(el, encoding="utf-8", xml_declaration=True))
                cnt += 1
                break
    log(rr[0]["journal"], rr[0]["pmcid"], cnt, "/", len(rr), "PMC XML")


if __name__ == "__main__":
    batches = []
    for j in J:
        rr = [r for r in rows(j) if r["pmcid"] and not xmlpath(r).exists() and r["scope"] == "in"]
        batches.extend(rr[n : n + 12] for n in range(0, len(rr), 12))
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, batches))
