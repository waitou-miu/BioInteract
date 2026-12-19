from screen_v2 import *
import zipfile, io, openpyxl, re, pypdfium2 as pdf

work = root.parents[1] / "pilot" / "work"
work.mkdir(parents=True, exist_ok=True)


def pages(b, key):
    doc = pdf.PdfDocument(b)
    for n, page in enumerate(doc, 1):
        t = page.get_textpage().get_text_range()
        (work / f"{key}{n}.txt").write_text(t)
        print(
            key,
            n,
            " ".join(t.split())[:50],
            re.findall(
                ".{0,18}(?:anisotropy|affinity|polarization|K[dD] |S2P|dissociation).{0,18}",
                t,
                re.I,
            )[:2],
        )


def book(z):
    for n in z.namelist():
        if n.endswith("xlsx"):
            for wi, ws in enumerate(
                openpyxl.load_workbook(io.BytesIO(z.read(n)), read_only=True, data_only=True)
            ):
                vals = list(ws.values)
                data = vals[:3] + (vals[5996:] if len(vals) == 6019 else [])
                (work / (n + str(wi) + ".txt")).write_text(
                    "\n".join(" | ".join(str(x or "") for x in row) for row in data)
                )
                print(n, str(data[-1])[:90])


if __name__ == "__main__":
    for p, key in zip(["PMC13659232", "PMC13501134", "PMC13309791"], ["P", "G", "F"]):
        folder = root / "supplements" / p
        if key == "F":
            pages(next(folder.glob("*.pdf")).read_bytes(), key)
        elif key == "G":
            z = zipfile.ZipFile(next(folder.glob("*.zip")))
            book(z)
            pages(z.read("stG4_SI_Reviews_v4.pdf"), key)
        else:
            z = zipfile.ZipFile(next(folder.glob("*.zip")))
            x = ET.fromstring(
                zipfile.ZipFile(io.BytesIO(z.read("Supplementary-Data.docx"))).read(
                    "word/document.xml"
                )
            )
            pars = [
                "".join(t.text or "" for t in el.findall(".//{*}t")) for el in x.findall(".//{*}p")
            ]
            (work / "P.txt").write_text("\n".join(pars))
            print([s[:80] for s in pars if "S3" in s or "polarization" in s][:8])


def figures():
    for p, key, nums in [("PMC13501134", "G", [8]), ("PMC13309791", "F", [4, 7])]:
        d = root / "supplements" / p
        b = (
            next(d.glob("*.pdf")).read_bytes()
            if key == "F"
            else zipfile.ZipFile(next(d.glob("*.zip"))).read("stG4_SI_Reviews_v4.pdf")
        )
        doc = pdf.PdfDocument(b)
        for n in nums:
            im = doc[n - 1].render(scale=3).to_pil()
            im.save(work / f"{key}{n}.png")
            im.thumbnail((790, 1000))
            im.save(work / f"{key}{n}sm.png")


if __name__ == "__main__":
    figures()
if __name__ == "__main__":
    from PIL import Image

    d = root / "supplements" / "PMC13659232"
    z = zipfile.ZipFile(
        io.BytesIO(zipfile.ZipFile(next(d.glob("*.zip"))).read("Supplementary-Data.docx"))
    )
    im = Image.open(io.BytesIO(z.read("word/media/image3.png")))
    im.thumbnail((1050, 1000))
    im.save(work / "P3sm.png")
    boxes = {
        "F4": [(0.085, 0.64, 0.32, 0.78), (0.68, 0.64, 0.92, 0.78)],
        "F7": [(0.08, 0.30, 0.35, 0.422), (0.08, 0.56, 0.35, 0.69)],
        "G8": [(0.145, 0.175, 0.55, 0.317)],
    }
    for name, regions in boxes.items():
        im = Image.open(work / (name + ".png"))
        for n, box in enumerate(regions):
            im.crop([int(x * y) for x, y in zip(box, im.size * 2)]).save(
                work / (name + str(n) + ".png")
            )
    z = zipfile.ZipFile(next((root / "supplements/PMC13501134").glob("*.zip")))
    ws = openpyxl.load_workbook(
        io.BytesIO(z.read(next(s for s in z.namelist() if "Sequences.xlsx" in s))),
        read_only=True,
        data_only=True,
    ).active
    (work / "S1head.txt").write_text(
        "\n".join(
            " | ".join(str(t or "") for t in r) for r in ws.iter_rows(max_row=5, values_only=True)
        )
    )
