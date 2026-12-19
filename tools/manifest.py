"""Create a provenance-only inventory from an existing research workspace."""

import csv, datetime, hashlib, sys, json, re, collections, xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit


def date(f):
    return datetime.datetime.fromtimestamp(f.stat().st_mtime, datetime.timezone.utc).isoformat()


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def read(p):
    return [json.loads(x) for x in p.read_text().splitlines()]


def write(p, items):
    p.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items))


def main():
    base, book, dest = map(Path, sys.argv[1:])
    dest.mkdir(exist_ok=True, parents=True)
    t = base / "literature/20260523-20261217"
    inventory = []
    batches = []
    links = []

    def add(key, url, method, stamp, version, h, terms, scope):
        inventory.append(
            dict(
                id=key,
                source=url,
                method=method,
                time_utc=stamp,
                version=version,
                sha256=h,
                terms=terms,
                scope=scope,
            )
        )

    add(
        "DB1",
        book.name,
        "local workbook / file mtime",
        date(book),
        "v1.0_20261004",
        sha(book),
        "Author-provided research copy. Redistribution permission not verified.",
        "Local derivation. Review terms before sharing.",
    )
    for row in csv.DictReader((t / "index/xml_ready.csv").open(encoding="utf-8-sig")):
        f = t / row["file"]
        assert sha(f) == row["sha256"]
        tree = ET.parse(f)
        plain = " ".join("".join(x.itertext()) for x in tree.iter("license"))
        license_urls = sorted(
            set(re.findall(r"https?://creativecommons.org/licenses/[a-z-]+/[0-9.]+/", plain))
        )
        terms = " ".join(license_urls) or (
            "Text mining notice"
            if "text mining" in plain.lower()
            else row["license"] or "unverified"
        )
        key = row["pmcid"]
        add(
            key,
            "https://doi.org/" + row["doi"],
            urlsplit(row["source"]).hostname + " / XML file mtime",
            date(f),
            tree.findtext('.//article-id[@pub-id-type="pmcid-ver"]') or key,
            row["sha256"],
            terms,
            "Metadata and literature review. Full text excluded. Check article terms.",
        )
    for r in read(t / "supplements/manifest.jsonl"):
        for f in r["files"]:
            add(
                r["pmcid"] + "/SI",
                f["url"],
                "PMC supplement",
                f["utc"],
                f["name"],
                f["sha256"],
                "Check article and attachment terms separately",
                "Evidence verification only. Original attachment excluded.",
            )
    for f in list((base / "batch17").glob("*.ref.json")) + [
        base / "pilot/work" / (x + ".json") for x in ["FUS", "PML", "G3BP1", "Fmr1"]
    ]:
        ref = json.loads(f.read_text())["results"][0]
        k = ref["primaryAccession"]
        add(
            k,
            "https://www.uniprot.org/uniprotkb/" + k,
            "UniProt REST file mtime",
            date(f),
            str(ref["sequence"].get("version", "local snapshot")),
            sha(f),
            "https://www.uniprot.org/help/license",
            "Parent-reference metadata checks only.",
        )
    for f in (base / "batch17").glob("*fig*"):
        if f.suffix not in [".jpg", ".webp"]:
            continue
        key = "PMC" + f.name[:8]
        item = next(
            i.text
            for i in ET.parse(t / "supplements" / key / "s3.xml").findall(".//{*}Key")
            if i.text.endswith(f.name[8:])
        )
        add(
            key + "/" + f.stem[8:],
            "https://pmc-oa-opendata.s3.amazonaws.com/" + item,
            "PMC figure file mtime",
            date(f),
            item,
            sha(f),
            "Check article and image terms separately",
            "Visual verification only. Image excluded.",
        )
    write(dest / "sources.jsonl", inventory)
    print(collections.Counter(x["terms"] for x in inventory))
    for r in read(t / "screen_v1/qwen_v2/screened.jsonl"):
        f = t / "screen_v1/qwen_v2" / (r["pmcid"] + ".json")
        batches.append(
            dict(
                batch="screen-v2",
                source=r["pmcid"],
                model=r["model"],
                time_utc=date(f),
                request_sha256=r["sha256"],
                generated=r["label"],
                paragraphs=r["paragraphs"],
                reviewed=r["review_group"],
                note=r.get("note"),
            )
        )
    for row in read(base / "batch17/evidence.jsonl"):
        f = base / "batch17" / row["raw_file"] if row.get("raw_file") else None
        raw = json.loads(f.read_text()) if f else {}
        proposal = raw["records"][row["raw_index"]] if f else {}

        def length(r):
            return len(r.get("RNA_sequence") or "") or None

        batch = "manual" if not f else "pilot" if f.parent.name == "pilot" else "extract17"
        batches.append(
            dict(
                batch=batch,
                source=row["pmcid"],
                csv_row=row["csv_row"],
                panel=row["panel"],
                model=raw.get("model"),
                time_utc=date(f) if f else None,
                request_sha256=raw.get("sha256"),
                raw_index=row.get("raw_index"),
                generated_length=length(proposal),
                reviewed_length=length(row["record"]),
                note=row["review"],
            )
        )
    write(dest / "batches.jsonl", batches)
    for split in ["train", "validation", "test"]:
        for row in read(base / "scientific_agent_v1/data" / (split + ".jsonl")):
            c = json.loads((base / "scientific_agent_v1/data/cards.json").read_text())[row["pmid"]]
            links.append(
                dict(
                    task="agent",
                    id=row["id"],
                    split=split,
                    source=c["pmcid"],
                    row=c.get("source_row"),
                    supervision="reconstruction" if "source_row" in c else "screen-v2 weak label",
                )
            )
    for r in read(base / "rnaffinity_sft_v1/audit.jsonl"):
        links.append(
            dict(
                task="affinity",
                id=r["pair_sha256"],
                split=r["split"],
                line=r["line"],
                source="DB1",
                pmids=r["pmids"],
                rows=r["source_rows"],
            )
        )
    write(dest / "samples.jsonl", links)
    assert len(links) == 2197 and len(batches) == 112


if __name__ == "__main__":
    main()
