from archive_si import *


def probe(r):
    pm = r["pmcid"]
    (out / pm).mkdir(exist_ok=True)
    if pm in ("PMC13492117", "PMC13772755"):
        return
    path = out / pm / "s3.xml"
    if not path.exists():
        tmp, end = fetch(
            "https://pmc-oa-opendata.s3.amazonaws.com/?list-type=2&prefix=" + pm + ".1/", path
        )
        tmp.replace(path)
    for it in ET.parse(path).findall("{*}Contents"):
        key = it.findtext("{*}Key")
        if "supp" in key:
            print(pm, key, it.findtext("{*}Size"), flush=True)


with ThreadPoolExecutor(6) as pool:
    list(pool.map(probe, papers[::-1]))
