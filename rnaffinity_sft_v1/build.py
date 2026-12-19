"""Build the curated research subset. Requires Python 3.10+ and openpyxl."""

import csv, hashlib, json, math, re, statistics, sys
from collections import Counter, defaultdict
from pathlib import Path
import openpyxl

base = Path(__file__).resolve().parent
src = Path(sys.argv[1])
data = base / "data"
data.mkdir(exist_ok=True)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


species = {
    "Homo sapiens",
    "Mus musculus",
    "Arabidopsis thaliana",
    "Drosophila melanogaster",
    "Caenorhabditis elegans",
    "Xenopus laevis",
    "Saccharomyces cerevisiae",
    "Schizosaccharomyces pombe",
    "Danio rerio",
    "Rattus norvegicus",
    "Bos taurus",
}
rna_sources = species | {
    "synthetic",
    "synthetic RNA oligonucleotide",
    "synthetic RNA",
    "Aptamer",
    "synthetic branchpoint 22-mer RNA",
    "synthetic SELEX-derived RNA ligand",
    "synthetic Homo sapiens Ron/MST1R ESE-derived RNA",
    "in vitro transcribed Homo sapiens SECIS element RNA",
    "Arabidopsis-thaliana",
    "synthetic Arabidopsis thaliana telomerase RNA-derived in vitro transcript",
    "synthetic Arabidopsis chloroplast psbH-petB region-derived RNA",
}
omit = re.compile(
    r"virus|viral|virion|phage|toxin|pathogen|infect|SARS|covid|HIV|HTLV|HCV|HBV|H1N1|ebola|dengue|influenza|zika|herpes|retrovir|\b(?:TAR|RRE|IRES|Rev|Gag|Tat|NS[1-5]|LTR|HPV|EBV|HSV|WNV|DENV|HCMV)\b",
    re.I,
)


def org(s):
    return str(s).split("_")[0].split(" (strain")[0].strip()


book = openpyxl.load_workbook(src, read_only=True, data_only=True)
header, *rows = book.active.values
assert header[4:9] == (
    "protein_sequence",
    "RNA_name",
    "RNA_source",
    "RNA_sequence",
    "Affinity_mean(nM)",
)
bad = {str(r[0]) for r in rows if omit.search(" ".join(str(r[i]) for i in [2, 3, 5, 6]))}
groups = defaultdict(list)
counts = Counter()
for line, r in enumerate(rows, 2):

    def reject():
        if str(r[0]) in bad or org(r[3]) not in species or org(r[6]) not in rna_sources:
            return "outside_subset"
        if not re.fullmatch(r"(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?", str(r[8]).strip()):
            return "non_point_or_text"
        kd = float(r[8])
        if not math.isfinite(kd) or kd <= 0:
            return "not_positive_finite"
        p, a = ["".join(str(r[i]).split()).upper() for i in (4, 7)]
        if not re.fullmatch("[ACDEFGHIKLMNPQRSTVWY]+", p) or not re.fullmatch("[ACGU]+", a):
            return "sequence_alphabet"
        groups[p, a].append((line, str(r[0]), 9 - math.log10(kd)))
        return "included_rows"

    counts[reject()] += 1
assert groups
instruction = "Predict the binding affinity (pKd) between the protein and RNA. Return only a number with two decimal places."
pairs = sorted(groups, key=lambda x: digest("rnaffinity-v1|" + "|".join(x)))
m = len(pairs)
sizes = Counter()
audit = []
for split, part in [
    ("train", pairs[: 8 * m // 10]),
    ("validation", pairs[8 * m // 10 : 9 * m // 10]),
    ("test", pairs[9 * m // 10 :]),
]:
    with (data / (split + ".jsonl")).open("w") as out:
        for j, (p, a) in enumerate(part, 1):
            values = groups[p, a]
            labels = [v[2] for v in values]
            y = statistics.median(labels)
            item = dict(
                instruction=instruction,
                input=f"Protein sequence: {p}\nRNA sequence: {a}",
                output=f"{y:.2f}",
            )
            out.write(json.dumps(item) + "\n")
            sizes[split] += 1
            audit.append(
                dict(
                    split=split,
                    line=j,
                    pair_sha256=digest(p + "|" + a),
                    source_rows=[v[0] for v in values],
                    pmids=sorted(set(v[1] for v in values)),
                    n=len(values),
                    pKd_span=round(max(labels) - min(labels), 5),
                    protein_length=len(p),
                    rna_length=len(a),
                )
            )
(base / "audit.jsonl").write_text("".join(json.dumps(x) + "\n" for x in audit))
stats = dict(
    source=src.name,
    sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
    source_rows=len(rows),
    counts=counts,
    unique_pairs=m,
    split=sizes,
    repeated_pairs=sum(x["n"] > 1 for x in audit),
    span_over_one=sum(x["pKd_span"] > 1 for x in audit),
    max_combined_chars=max(len(p) + len(a) for p, a in pairs),
)
(base / "stats.json").write_text(json.dumps(stats, indent=2) + "\n")
print(stats)
