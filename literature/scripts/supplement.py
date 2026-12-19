from fulltext import *


def day(x):
    return "-".join(
        str(n).zfill(2) for n in x.get("published-online", x["published"])["date-parts"][0]
    )


def db(j):
    md = ROOT / j / "metadata"
    a = {r["doi"].lower(): r for r in rows(j)}
    cr = {
        r["DOI"].lower(): r
        for tag in ["early", "links", "online"]
        if (md / (tag + ".json")).exists()
        for r in json.load((md / (tag + ".json")).open())["message"]["items"]
    }
    for k, v in cr.items():
        if k not in a and first <= day(v) <= last:
            a[k] = dict(
                journal=j,
                pmid="",
                pmcid="",
                doi=v["DOI"],
                online="",
                issue="",
                title=" ".join(re.sub("<[^>]+>", "", " ".join(v.get("title", []))).split()),
                types=v["type"],
                scope="in",
            )
    for k, r in a.items():
        c = cr.get(k)
        r["published"] = day(c) if c else r["online"] or r["issue"]
        r["date_source"] = (
            "Crossref online"
            if c and "published-online" in c
            else "Crossref published"
            if c
            else "PubMed"
        )
        r["scope"] = "in" if first <= r["published"] <= last else "outside"
        r["release"] = ""
        r["license"] = ";".join(
            sorted({x["URL"] for x in (c or {}).get("license", []) if x.get("URL")})
        )
        r["pdf_url"] = next(
            (x["URL"] for x in (c or {}).get("link", []) if x["content-type"] == "application/pdf"),
            "",
        )
    for f in sorted(md.glob("ids*.json")):
        for v in json.load(f.open())["records"]:
            r = a.get(v["requested-id"].lower())
            if r and v.get("pmcid"):
                r["pmcid"] = v["pmcid"]
                r["pmid"] = str(v.get("pmid") or r["pmid"])
                r["release"] = v.get("release-date", "")
    return a


def add(j):
    md = ROOT / j / "metadata"
    url = (
        "https://api.crossref.org/journals/"
        + J[j]
        + "/works?filter=from-online-pub-date:"
        + first
        + ",until-online-pub-date:"
        + last
        + "&rows=1000&select=DOI,title,published-online,published,type,license,link,resource"
    )
    try:
        cached(md / "online.json", url, lambda b: json.loads(b)["message"]["total-results"])
    except:
        pass
    known = {
        v["requested-id"].lower()
        for f in md.glob("ids*.json")
        for v in json.load(f.open())["records"]
    }
    ids = [k for k, r in db(j).items() if not r["pmcid"] and r["scope"] == "in" and k not in known]
    if ids:
        url = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/?" + urlencode(
            dict(ids=",".join(ids), format="json", idtype="doi"), safe="/,"
        )
        cached(
            md / ("ids_extra_" + hashlib.md5(url.encode()).hexdigest()[:8] + ".json"),
            url,
            lambda b: json.loads(b)["records"],
        )
    pending = [
        r
        for r in db(j).values()
        if r["pmcid"] and r["release"] <= last and r["scope"] == "in" and not xmlpath(r).exists()
    ]
    log(j, "additional XML queries", len(pending))
    for n in range(0, len(pending), 8):
        fetch(pending[n : n + 8])
    for r in pending:
        p = xmlpath(r)
        if p.exists():
            continue
        pmc = r["pmcid"]
        url = "https://www.ebi.ac.uk/europepmc/webservices/rest/" + pmc + "/fullTextXML"
        try:
            b = get(url, 20)
            el = E.fromstring(b)
            if check(el, r):
                write(p, b)
                write(md / (pmc + ".source"), url.encode())
                continue
            log(pmc, "Europe PMC no body")
        except Exception as e:
            log(pmc, str(e)[:130])
        url = "https://pmc-oa-opendata.s3.amazonaws.com/" + pmc + ".1/" + pmc + ".1.xml"
        try:
            b = get(url, 25)
            el = E.fromstring(b)
            if check(el, r):
                write(p, b)
                write(md / (pmc + ".source"), url.encode())
            else:
                log(pmc, "S3 no body")
        except Exception as e:
            log(pmc, "S3", str(e)[:130])


if __name__ == "__main__":
    for j in J:
        add(j)
