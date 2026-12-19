from archive_si import *


def query(r):
    p = r["pmcid"]
    folder = out / p
    if not (folder / "s3.xml").exists():
        u = "https://pmc-oa-opendata.s3.amazonaws.com/?list-type=2&prefix=" + p + ".1/"
        try:
            t, _ = fetch(u, folder / "s3.xml")
            t.replace(folder / "s3.xml")
        except Exception as e:
            print(p, str(e)[:100])
    if (folder / "s3.xml").exists():
        print(p, [c.text for c in ET.parse(folder / "s3.xml").findall(".//{*}Key")], flush=True)
    u = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest/"
        + p
        + "/supplementaryFiles?includeInlineImage=false"
    )
    try:
        tmp, _ = fetch(u, folder / "epmc.zip")
        if zipfile.is_zipfile(tmp):
            print(p, check(tmp, "epmc.zip")[:15])
            tmp.replace(folder / "epmc.zip")
        else:
            print(p, tmp.read_bytes()[:120])
            tmp.unlink()
    except Exception as e:
        print(p, str(e)[:100], flush=True)


with ThreadPoolExecutor(3) as pool:
    list(pool.map(query, [r for r in papers if r["journal"] == "RNA"]))
