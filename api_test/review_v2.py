"""Build a local, offline paper-level triage report. No API requests."""

from screen_v2 import rows, blocks, out, Counter, json
import html

esc = html.escape
labels = {"eligible": "建议保留", "uncertain": "待定", "ineligible": "建议排除"}
notes = json.loads(__import__("pathlib").Path(__file__).with_name("notes_v2.json").read_text())
items = []
for p, r in rows.items():
    f = out / (p + ".json")
    if not f.exists():
        continue
    a = json.loads(f.read_text())
    assert a["pmcid"] == p
    d = blocks(r)
    refs = [(i, d.get(i, "")) for i in a["paragraphs"]]
    flags = []
    if not a["valid_ids"]:
        flags.append("编号异常")
    if any(i == 1 or len(s) < 45 or s.startswith("\\documentclass") for i, s in refs):
        flags.append("含标题、短段或公式")
    a["flags"] = flags
    a["review_group"] = "uncertain" if not a["valid_ids"] else a["label"]
    if p in notes:
        a["review_group"], a["note"] = notes[p]
    items.append((a, refs))
print(
    "papers",
    len(items),
    "valid",
    sum(x["valid_ids"] for x, _ in items),
    "flags",
    sum(bool(x["flags"]) for x, _ in items),
    "tokens",
    sum(x["usage"]["total_tokens"] for x, _ in items),
)
print(Counter((x["journal"], x["label"]) for x, _ in items))
if len(items) != len(rows):
    raise SystemExit()
page = [
    """<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>RNAffinityDB · 文献细筛</title>
<style>body{font:16px/1.6 system-ui;margin:3em auto;max-width:900px;padding:0 16px;color:#182b41}h2{color:#12685d;margin-top:2em}article{border-top:1px solid #ccc;padding:18px 0}a,summary{color:#086768}summary{cursor:pointer}small{color:#99491b}blockquote{margin:1em 0;background:#f4f7f7;padding:12px;overflow-wrap:anywhere}h3{font-size:17px;margin:4px 0}nav{display:flex;gap:1.5em}</style>
<body><h1>RNAffinityDB · 文献细筛</h1><p>V1 候选集 · Qwen3.5-27B · 64 篇 · 仅作文章级判断 · 分组已对部分明显冲突作初步调整</p><p>下列理由由模型生成，点击可查看对应的本地原文段落。编号有效只代表能定位。待定和引用异常的论文需复核。</p>"""
]
counts = Counter(a["review_group"] for a, _ in items)
print(counts)
(out / "screened.jsonl").write_text(
    "".join(json.dumps(a, ensure_ascii=False) + "\n" for a, _ in items)
)
page.append(
    "<nav>" + "".join(f'<a href="#{k}">{v} {counts[k]}</a>' for k, v in labels.items()) + "</nav>"
)
for k, v in labels.items():
    page.append(f'<h2 id="{k}">{v} · {counts[k]}</h2>')
    for a, refs in items:
        if a["review_group"] != k:
            continue
        p = a["pmcid"]
        page.append(f'''<article id="{p}"><a href="https://doi.org/{esc(a["doi"])}">{p}</a> · {a["journal"]} · {rows[p]["published"]} <small>{" · ".join(a["flags"])}</small>
<h3>{esc(a["title"])}</h3><p>模型初判 {a["label"]} · {esc(a["reason"])}</p><strong>{esc(a.get("note", ""))}</strong><details><summary>核对原文 {a["paragraphs"]}</summary>''')
        for i, s in refs:
            page.append(f"<blockquote>[{i}] {esc(s or '未找到编号')}</blockquote>")
        page.append("</details></article>")
page.append("</body></html>")
(out / "review.html").write_text("\n".join(page))
(out / "shortlist.jsonl").write_text(
    "".join(
        json.dumps(a, ensure_ascii=False) + "\n"
        for a, _ in items
        if a["review_group"] != "ineligible"
    )
)
