"""Rebuild using original project snapshots, from the sibling project directory."""

from engine import *
import hashlib

base = ROOT.parent
DATA.mkdir(exist_ok=True)
papers = {
    x["csv_row"]: x
    for x in map(json.loads, (base / "batch17/evidence.jsonl").read_text().splitlines())
}
corpus = {}
splits = {k: [] for k in ["train", "validation", "test"]}


def start(r, group, sections, acc=None):
    global card, split, keys
    split = group
    pid = str(r["pmid"])
    keys = {k: hashlib.sha256((pid + k).encode()).hexdigest()[:6] for k in sections}
    cat = dict(cite="PMID:" + pid, keys=keys)
    if acc:
        cat["accession"] = acc
    card = dict(pmid=pid, doi=r["doi"], pmcid=r["pmcid"], catalog=cat, cards={})
    corpus[pid] = card
    for k, v in sections.items():
        card["cards"][keys[k]] = dict(cite=keys[k], **v)


def task(kind, question, steps, answer):
    pid = card["pmid"]
    msg = [
        dict(role="system", content=system),
        dict(role="user", content="PMID " + pid + ". " + question),
    ]
    cites = []
    for i, k in enumerate(["catalog"] + steps):
        if k == "catalog":
            name, arg = "catalog", dict(pmid=pid)
        elif k == "uniprot":
            name, arg = "uniprot", dict(accession=card["catalog"]["accession"])
        else:
            name, arg = "read_card", dict(key=keys[k])
        call = dict(name=name, arguments=arg)
        ob = invoke(card, call)
        cites.append(ob["cite"])
        msg.extend([message(call, i), observation(ob, i)])
    msg.append(dict(role="assistant", content=dump(dict(answer=answer, evidence=cites))))
    splits[split].append(
        dict(
            id=pid + "-" + kind,
            pmid=pid,
            doi=card["doi"],
            kind=kind,
            origin="reconstructed_snapshot_replay",
            tools=tools,
            messages=msg,
        )
    )


def screen(label):
    task(
        "screen",
        "Check scope. Classify this evidence for a direct single-strand RNA–protein equilibrium measurement. Return decision (include, exclude or review if suggestive but inconclusive).",
        ["scope"],
        dict(decision=label),
    )


# Reviewed comparisons are summaries, not verbatim quotations.
cases = [
    (
        2,
        "PML",
        "A PML-1 fragment is described.",
        "The assay construct is a fragment with a deletion; the deletion boundary is unresolved.",
        "hold",
        "train",
    ),
    (
        3,
        "G3BP1",
        "Supplementary Table S1 gives one oligo for Strong rG4.",
        "The labeled probe printed in S7B has different ends despite the same name.",
        "hold",
        "train",
    ),
    (
        7,
        "FUS",
        "Table S1 names a single S1 probe.",
        "Panel S2P gives independent values for two buffer ions.",
        "split",
        "validation",
    ),
    (
        15,
        "ECD",
        "Initial extraction left probe A sequence missing.",
        "Table S1 FP lists the complete probe A, distinct from the modification used in EMSA.",
        "correct",
        "test",
    ),
    (
        22,
        "TRM10",
        "Text names a deletion of 63 residues in a separate variant.",
        "Supplemental panel B axis says 64 for that variant; panel A says 63.",
        "hold",
        "test",
    ),
    (
        28,
        "DHH1",
        "S7 lists a control with a nucleotide analog.",
        "S8 reports the same named control in another experiment with a different estimate.",
        "split",
        "train",
    ),
    (
        40,
        "MECP2",
        "Main Table 1 lists the patient variant at position 167.",
        "S1 labels that variant at 168 and lists adjacent identical wild-type residues.",
        "hold",
        "train",
    ),
    (
        49,
        "PABPC1",
        "Preliminary extraction kept only the 30-nt homopolymer.",
        "Supplement p.34 lists the full linear probe with 56 nucleotides.",
        "correct",
        "train",
    ),
]
for i, g, left, right, decision, group in cases:
    e = papers[i]
    a = e["record"]
    acc = e["uniprot_reference"]
    f = base / (
        "pilot/work/" + g + ".json"
        if g in ["PML", "G3BP1", "FUS"]
        else "batch17/" + g + ".ref.json"
    )
    (u,) = json.loads(f.read_text())["results"]
    assert u["primaryAccession"] == acc
    kd = a["Affinity_mean(nM)"]
    typ = e.get("error_type", "未定")
    err = (
        {"未定": "unspecified", "传播误差": "propagated"}.get(typ, typ)
        if e["reported_error"] is not None
        else "not reported"
    )
    val, unit = (kd / 1000, "µM") if i in [15, 28] else (kd, "nM")
    where = e["panel"]
    sections = dict(
        scope=dict(
            source=where,
            summary="Original "
            + a["measure_method"]
            + " titration, one protein construct and one folded or linear RNA strand. Numeric "
            + e["endpoint"]
            + " printed.",
        ),
        measurement=dict(
            source=where,
            assay=a["measure_method"],
            endpoint=e["endpoint"],
            value=val,
            unit=unit,
            error_kind=err,
            condition=e["condition_label"] or None,
        ),
        comparison=dict(note_a=left, note_b=right),
        construct=dict(
            source=where,
            assay_name=a["protein_name"],
            candidate_gene=g,
            qualification="Parent reference only. Full experimental sequence and tags not certified.",
        ),
    )
    start(dict(pmid=a["PMID"], doi=e["doi"], pmcid=e["pmcid"]), group, sections, acc)
    card["source_row"] = i
    card["reference"] = dict(
        cite="UniProt:" + acc,
        entry=u["uniProtkbId"],
        species=u["organism"]["scientificName"],
        length=u["sequence"]["length"],
    )
    screen("include")
    task(
        "normalize",
        "Read measurement. Convert the printed value to nM. Return kd_nm (number) and apparent (boolean for Kd,app).",
        ["measurement"],
        dict(kd_nm=kd, apparent=e["endpoint"] == "Kd,app"),
    )
    task(
        "uncertainty",
        "Inspect measurement. Return error_kind exactly as printed and use_as_sd (boolean, true only for explicit SD).",
        ["measurement"],
        dict(error_kind=err, use_as_sd=err == "SD"),
    )
    task(
        "reconcile",
        "Review comparison notes. Return action (hold for unresolved conflict, correct for an unambiguous source correction, split for separate observations).",
        ["comparison"],
        dict(action=decision),
    )
    task(
        "reference",
        "Check protein identity. Return accession, species and parent_length from the reference, plus construct_verified (boolean for exact sequence evidence).",
        ["construct", "uniprot"],
        dict(
            accession=acc,
            species=card["reference"]["species"],
            parent_length=u["sequence"]["length"],
            construct_verified=False,
        ),
    )
    task(
        "audit",
        "Audit this paper. Read measurement then comparison. Return kd_nm for the measurement, use_as_sd (only explicit SD), and action for the comparison (hold if unresolved, correct if resolvable, split if separate observations).",
        ["measurement", "comparison"],
        dict(kd_nm=kd, use_as_sd=err == "SD", action=decision),
    )
folder = next((base / "literature").glob("*/screen_v1"))
records = {
    r["pmcid"]: r for r in map(json.loads, (folder / "candidates.jsonl").read_text().splitlines())
}
for j, n in enumerate(
    "13316431 13343191 13389306 13494561 13501129 13725139 13752514 13774862 13347266 13793706 13778631 13862894".split()
):
    p = "PMC" + n
    item = json.loads((folder / "qwen_v2" / (p + ".json")).read_text())
    start(
        records[p],
        ["train", "validation", "test"][int(j >= 8) + int(j >= 10)],
        dict(
            scope=dict(
                summary=item["reason"],
                paragraph_ids=item["paragraphs"],
                source="prior Qwen screening note",
            )
        ),
    )
    screen({"uncertain": "review", "ineligible": "exclude"}[item["label"]])
(DATA / "cards.json").write_text(json.dumps(corpus, ensure_ascii=False, indent=2))
for name, rs in splits.items():
    (DATA / (name + ".jsonl")).write_text("".join(dump(r) + "\n" for r in rs))
    print(name, len(rs))
