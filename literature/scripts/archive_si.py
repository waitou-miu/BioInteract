from pathlib import Path
import xml.etree.ElementTree as ET
import json, hashlib, zipfile, subprocess, datetime, sys, os, time, html, re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit, quote

root = Path(__file__).resolve().parents[1] / "20260523-20261217"
out = root / "supplements"
out.mkdir(exist_ok=True)
papers = [
    r
    for r in map(json.loads, (root / "screen_v1/qwen_v2/screened.jsonl").read_text().splitlines())
    if r["review_group"] == "eligible"
]
assert len(papers) == 20


def fetch(url, path):
    tmp = path.with_suffix(path.suffix + ".part")
    z = subprocess.run(
        [
            "curl",
            "-fsSL",
            "--proto",
            "=https",
            "--max-time",
            "105",
            "--connect-timeout",
            "15",
            "--max-filesize",
            "536870912",
            "--retry",
            "1",
            "-o",
            str(tmp),
            "-w",
            "%{url_effective}",
            url,
        ],
        capture_output=True,
    )
    if z.returncode:
        tmp.unlink(missing_ok=True)
        raise ValueError(z.stderr.decode().strip()[:110])
    return tmp, z.stdout.decode()


def check(f, name):
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        with f.open("rb") as s:
            assert s.read(5) == b"%PDF-", "not PDF"
            s.seek(max(0, f.stat().st_size - 4096))
            assert b"%%EOF" in s.read(), "no EOF"
        return []
    if suffix in (".xlsx", ".zip", ".docx"):
        with zipfile.ZipFile(f) as z:
            assert sum(v.file_size for v in z.infolist()) < 2000000000
            assert z.testzip() is None
            if suffix == ".xlsx":
                assert "xl/workbook.xml" in z.namelist()
            return z.namelist() if suffix == ".zip" else []
    raise ValueError("unknown format")


def save(folder, name, urls):
    assert Path(name).name == name
    path = folder / name
    meta = folder / (name + ".source.json")
    if path.exists() and meta.exists():
        check(path, name)
        return json.loads(meta.read_text())
    errors = []
    for url in urls:
        try:
            tmp, end = fetch(url, path)
            members = check(tmp, name)
            data = dict(
                name=name,
                url=url,
                bytes=tmp.stat().st_size,
                sha256=hashlib.sha256(tmp.read_bytes()).hexdigest(),
                utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                members=members,
            )
            tmp.replace(path)
            meta.write_text(json.dumps(data, ensure_ascii=False, indent=2))
            print("OK", name, data["bytes"], flush=True)
            return data
        except Exception as exc:
            path.with_suffix(path.suffix + ".part").unlink(missing_ok=True)
            errors.append(str(exc))
    print("FAIL", name, errors, flush=True)
    return dict(name=name, errors=errors, urls=urls)


def run(r):
    p = r["pmcid"]
    folder = out / p
    folder.mkdir(exist_ok=True)
    el = ET.parse(root / r["journal"] / "xml" / (p + ".xml"))
    ver = el.findtext('.//article-id[@pub-id-type="pmcid-ver"]')
    assert ver == p + ".1"
    names = sorted(
        set(
            z.get("{http://www.w3.org/1999/xlink}href")
            for z in el.iter()
            if z.tag in ("media", "supplementary-material", "inline-supplementary-material")
        )
        - {None}
    )
    files = []
    for name in names:
        files.append(
            save(
                folder,
                name,
                ["https://pmc-oa-opendata.s3.amazonaws.com/" + ver + "/" + quote(name)],
            )
        )
    if not names:
        for host in ["rnajournal.cshlp.org", "www.rnajournal.org"]:
            url = "https://" + host + "/lookup/suppl/doi:" + r["doi"] + "/-/DC1"
            try:
                tmp, end = fetch(url, folder / "landing.html")
                b = tmp.read_bytes()
                if b.startswith(b"%PDF-"):
                    tmp.unlink()
                    files.append(save(folder, p + ".pdf", [url]))
                    break
                tmp.replace(folder / "landing.html")
                links = [
                    urljoin(end, html.unescape(v))
                    for v in re.findall(
                        r'href=["\x27]([^"\x27]+)', b.decode(errors="replace"), re.I
                    )
                    if re.search(r"\.(?:pdf|docx|xlsx|zip)(?:\?|$)", v, re.I)
                    and "suppl" in v.lower()
                ]
                print(p, end[:120], len(b), links, flush=True)
                for link in sorted(set(links)):
                    if urlsplit(link).hostname in ("rnajournal.cshlp.org", "www.rnajournal.org"):
                        files.append(save(folder, Path(urlsplit(link).path).name, [link]))
                if files:
                    break
            except Exception as e:
                print(p, str(e)[:120], flush=True)
    (folder / "inventory.json").write_text(
        json.dumps(
            dict(pmcid=p, doi=r["doi"], title=r["title"], files=files), indent=2, ensure_ascii=False
        )
    )


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(run, papers))
