from archive_si import *
from concurrent.futures import as_completed

chunks = out / ".chunks"
chunks.mkdir(exist_ok=True)


def part(job):
    url, st, end, fp = job
    for i in range(5):
        size = fp.stat().st_size if fp.exists() else 0
        if st + size == end:
            return True
        if st + size > end:
            raise ValueError(fp)
        tmp = fp.with_suffix(".work")
        x = subprocess.run(
            [
                "curl",
                "-fsS",
                "--max-time",
                "100",
                "--connect-timeout",
                "12",
                "--max-filesize",
                str(end - st - size),
                "-r",
                str(st + size) + "-" + str(end - 1),
                url,
                "-o",
                str(tmp),
                "-w",
                "%{http_code}",
            ],
            capture_output=True,
        )
        if x.stdout == b"206" and tmp.exists() and tmp.stat().st_size <= end - st - size:
            with fp.open("ab") as f:
                f.write(tmp.read_bytes())
            tmp.unlink()
            if fp.stat().st_size == end - st:
                return True
        elif i == 1:
            print(fp.name, x.stdout, x.stderr[:100], flush=True)
        time.sleep(i + 1)
    return False


def jobs():
    for r in papers:
        folder = out / r["pmcid"]
        manifest = folder / "s3.xml"
        if not manifest.exists():
            continue
        for it in ET.parse(manifest).findall("{*}Contents"):
            k = it.findtext("{*}Key")
            if "supp" not in k:
                continue
            url = "https://pmc-oa-opendata.s3.amazonaws.com/" + k
            name = Path(k).name
            path = folder / name
            length = int(it.findtext("{*}Size"))
            etag = it.findtext("{*}ETag").strip('"')
            step = 240 * 1024
            parts = [
                (url, s, min(length, s + step), chunks / (name + "-" + str(s) + ".chunk"))
                for s in range(0, length, step)
            ]
            yield path, url, length, etag, parts


def finish(job):
    path, url, length, etag, parts = job
    if path.exists():
        data = path.read_bytes()
    else:
        if not all(f.exists() and f.stat().st_size == b - a for _, a, b, f in parts):
            return
        data = b"".join(f.read_bytes() for *_, f in parts)
    assert len(data) == length
    if "-" not in etag:
        assert hashlib.md5(data).hexdigest() == etag
    temp = path.with_suffix(path.suffix + ".verified")
    temp.write_bytes(data)
    members = check(temp, path.name)
    temp.replace(path)
    meta = dict(
        name=path.name,
        url=url,
        bytes=length,
        etag=etag,
        sha256=hashlib.sha256(data).hexdigest(),
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        members=members,
    )
    (path.parent / (path.name + ".source.json")).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2)
    )
    for *_, f in parts:
        f.unlink(missing_ok=True)
    print("Verified", path.name, flush=True)


if __name__ == "__main__":
    tasks = sorted(jobs(), key=lambda j: j[2])
    with ThreadPoolExecutor(16) as pool:
        fs = {pool.submit(part, q): j for j in tasks if not j[0].exists() for q in j[4]}
        for n, f in enumerate(as_completed(fs), 1):
            if not f.result():
                print("incomplete", fs[f][0], flush=True)
            if n % 30 == 0:
                print(n, len(fs), flush=True)
            if not fs[f][0].exists():
                finish(fs[f])
