from pathlib import Path
import json, csv, os, subprocess, time, threading, datetime, hashlib, re, sys
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor, as_completed
import xml.etree.ElementTree as E

ROOT = Path(__file__).resolve().parents[1] / "20260523-20261217"
J = {"NAR": "0305-1048", "RNA": "1355-8382"}
first, last = "2026-05-23", "2026-12-17"


def write(p, b):
    t = p.with_suffix(p.suffix + ".part")
    t.write_bytes(b)
    t.replace(p)


lock = threading.Lock()


def log(*args):
    with lock:
        line = " ".join(map(str, args))
        print(line, flush=True)
        with (ROOT / "index" / "run.log").open("a") as f:
            print(datetime.datetime.now().isoformat(timespec="seconds"), line, file=f)


gate = threading.Lock()
lastreq = 0


def get(url, timeout=65):
    global lastreq
    if "eutils.ncbi." in url:
        with gate:
            time.sleep(max(0, lastreq + 0.48 - time.monotonic()))
            lastreq = time.monotonic()
    r = subprocess.run(
        [
            "curl",
            "--compressed",
            "-fsSL",
            "--connect-timeout",
            "12",
            "--max-time",
            str(timeout),
            url,
        ],
        capture_output=True,
    )
    if r.returncode:
        raise ValueError(r.stderr.decode().strip()[:120])
    return r.stdout


def ncbi(tool, **kwargs):
    return (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
        + tool
        + ".fcgi?"
        + urlencode(kwargs, safe=",")
    )


def cached(path, url, parse):
    if path.exists():
        return parse(path.read_bytes())
    for n in range(4):
        try:
            b = get(url)
            v = parse(b)
            write(path, b)
            return v
        except Exception as exc:
            log(path.name, exc)
            if n == 3:
                raise
            time.sleep(2**n)


def date(x):
    if x is None:
        return ""
    m = x.findtext("Month", "")
    if m.isalpha():
        try:
            m = str(datetime.datetime.strptime(m[:3], "%b").month)
        except:
            pass
    return "-".join(v.zfill(2) for v in [x.findtext("Year"), m, x.findtext("Day")] if v)


def readp(x, j):
    a = x.find("MedlineCitation/Article")
    ids = {i.get("IdType"): i.text for i in x.findall("PubmedData/ArticleIdList/ArticleId")}
    return dict(
        journal=j,
        pmid=x.findtext("MedlineCitation/PMID"),
        pmcid=ids.get("pmc", ""),
        doi=ids.get("doi", ""),
        online=date(a.find("ArticleDate")),
        issue=date(a.find("Journal/JournalIssue/PubDate")),
        title="".join(a.find("ArticleTitle").itertext()),
        types=";".join(k.text or "" for k in a.findall("PublicationTypeList/PublicationType")),
    )


def catalog(j):
    md = ROOT / j / "metadata"
    q = J[j] + "[issn] AND 2026/05/23:2026/12/17[dp]"
    url = ncbi("esearch", db="pubmed", term=q, retmode="json", retmax=9999)
    info = cached(md / "search.json", url, lambda b: json.loads(b)["esearchresult"])
    ids = info["idlist"]
    assert int(info["count"]) == len(ids)
    log(j, "PubMed", len(ids))

    def part(n):
        chunk = ids[n : n + 100]
        url = ncbi("efetch", db="pubmed", id=",".join(chunk), retmode="xml")

        def parse(b):
            rows = [readp(x, j) for x in E.fromstring(b).findall("PubmedArticle")]
            assert set(x["pmid"] for x in rows) == set(chunk)
            return rows

        return cached(md / ("pmids_%04d.xml" % n), url, parse)

    with ThreadPoolExecutor(3) as pool:
        rows = sum(pool.map(part, range(0, len(ids), 100)), [])
    keep = []
    for r in rows:
        dt = r["online"] or r["issue"]
        # Keep unresolved dates separately; use first online date when present.
        r["scope"] = (
            "prior"
            if len(dt) == 10 and dt < first
            else "later"
            if dt > last
            else "in"
            if len(dt) == 10
            else "check"
        )
        if r["scope"] == "in":
            keep.append(r)
    savecsv(md / "pubmed.csv", rows)
    log(
        j,
        len(keep),
        "in range, PMC",
        sum(bool(x["pmcid"]) for x in keep),
        "missing dates",
        sum(x["scope"] == "check" for x in rows),
    )
    return keep


def savecsv(p, rows):
    if not rows:
        return
    import io

    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=rows[0])
    w.writeheader()
    w.writerows(rows)
    write(p, f.getvalue().encode("utf-8-sig"))


def cr(j):
    md = ROOT / j / "metadata"
    url = (
        "https://api.crossref.org/journals/"
        + J[j]
        + "/works?filter=from-pub-date:"
        + first
        + ",until-pub-date:"
        + last
        + "&rows=1000&select=DOI,title,published-online,published,ISSN,type,license"
    )

    def parse(b):
        o = json.loads(b)["message"]
        assert len(o["items"]) == o["total-results"]
        return o["items"]

    items = cached(md / "crossref.json", url, parse)
    log(j, "Crossref", len(items))


def main():
    for path in [ROOT / "index"] + [ROOT / j / sub for j in J for sub in ("xml", "metadata")]:
        path.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(task, j) for task in (catalog, cr) for j in J]
        for job in as_completed(jobs):
            if job.exception():
                log("error", repr(job.exception()))


if __name__ == "__main__":
    main()
