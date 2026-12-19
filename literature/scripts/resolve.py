from fulltext import *


def extra(j):
    md = ROOT / j / "metadata"
    for tag, lo, hi in [("early", "2025-12-01", "2026-05-22"), ("links", first, last)]:
        url = (
            "https://api.crossref.org/journals/"
            + J[j]
            + "/works?filter=from-pub-date:"
            + lo
            + ",until-pub-date:"
            + hi
            + "&rows=1000&select=DOI,title,published-online,published,type,license,link,resource"
        )

        def parse(b):
            o = json.loads(b)["message"]
            log(tag, j, len(o["items"]), o["total-results"])
            return o["items"]

        cached(md / (tag + ".json"), url, parse)


def convert(j):
    md = ROOT / j / "metadata"
    rr = rows(j)
    cr = json.load((md / "crossref.json").open())["message"]["items"]
    ids = [r["doi"] for r in rr if not r["pmcid"] and r["doi"]] + [
        r["DOI"] for r in cr if r["DOI"].lower() not in {x["doi"].lower() for x in rr}
    ]
    for n in range(0, len(ids), 70):
        url = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/?" + urlencode(
            dict(ids=",".join(ids[n : n + 70]), format="json", idtype="doi"), safe="/,"
        )
        data = cached(md / ("ids_%03d.json" % n), url, lambda b: json.loads(b)["records"])
        log(j, "PMC linked", sum("pmcid" in x for x in data), len(data))
        time.sleep(1)


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        for f in as_completed([pool.submit(fn, j) for fn in (extra, convert) for j in J]):
            if f.exception():
                log(repr(f.exception()))
