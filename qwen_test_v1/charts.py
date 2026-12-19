"""Standalone SVG charts and a local HTML viewer."""

import math

ink = "#152f48"
muted = "#51697e"
teal = "#007f78"
orange = "#be571c"
blue = "#3666a1"
grid = "#d6e1e9"


def text(x, y, s, size=16, color=ink, anchor="start", w=400):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" font-size="{size}" font-weight="{w}">{s}</text>'


def line(x, y, a, b, c=grid, width=1, dash="none"):
    return f'<line x1="{x}" y1="{y}" x2="{a}" y2="{b}" stroke="{c}" stroke-width="{width}" stroke-dasharray="{dash}"/>'


def dot(x, y, c, r=6, opacity=1):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}" opacity="{opacity}"/>'


def save(f, parts, h):
    f.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="{h}" viewBox="0 0 1100 {h}" font-family="Arial,Helvetica,sans-serif"><rect width="100%" height="100%" fill="white"/>'
        + "".join(parts)
        + "</svg>"
    )


def fmt(n):
    return "N/A" if n is None else f"{n:.3f}"


def training(path, epochs):
    s = [
        text(45, 46, "Qwen3-8B   /   LoRA training", 30, ink, w=700),
        text(
            45,
            80,
            "VALIDATION    •    214 pairs    /    1,709 training pairs    /    Dashed lines show the training-mean baseline",
            18,
            muted,
        ),
    ]
    for j, (title, key, hi, c) in enumerate(
        [
            ("MAE  (pKd)", "mae", 1.6, teal),
            ("RMSE  (pKd)", "rmse", 1.6, blue),
            ("Pearson r", "r", 1, orange),
        ]
    ):
        left = 88 + j * 355
        y = lambda v: 395 - 230 * v / hi
        s.append(text(left - 36, 133, title, 21, ink, w=700))
        for i in range(5):
            v = hi * i / 4
            s.extend(
                [
                    line(left, y(v), left + 250, y(v)),
                    text(left - 9, y(v) + 5, f"{v:.2f}", 14, muted, "end"),
                ]
            )
        if j < 2:
            b = epochs[0]["baseline"][key]
            s.append(line(left, y(b), left + 250, y(b), muted, 2, "6 5"))
        prev = None
        for i, e in enumerate(epochs):
            v = e["pearson_valid"] if j == 2 else e["valid_only"][key]
            x = left + 25 + i * 100
            if prev:
                s.append(line(*prev, x, y(v), c, 3))
            prev = (x, y(v))
            s.extend(
                [
                    dot(x, y(v), c),
                    text(x, y(v) - 13, fmt(v), 17, c, "middle", 700),
                    text(x, 425, "Epoch " + str(i + 1), 15, muted, "middle"),
                ]
            )
    s.append(
        text(
            45,
            478,
            "All three epochs returned 214 valid predictions. Epoch 3 was selected by validation MAE.",
            17,
            muted,
        )
    )
    save(path, s, 510)


def render(out, m, epochs, records):
    training(out / "validation.svg", epochs)
    a = m["epoch-3"]
    pts = [(x["target"], x["prediction"]) for x in records if x["prediction"] is not None]
    vals = [v for pair in pts for v in pair] or [0, 1]
    lo = math.floor(min(vals) - 0.1)
    hi = math.ceil(max(vals) + 0.1)
    x = lambda v: 105 + (v - lo) * 520 / (hi - lo)
    y = lambda v: 630 - (v - lo) * 520 / (hi - lo)
    s = [
        text(50, 47, "Predicted vs measured affinity", 30, ink, w=700),
        text(50, 79, "HELD-OUT TEST    /    Qwen3-8B + LoRA    /    Epoch 3", 17, muted),
    ]
    for i in range(6):
        v = lo + (hi - lo) * i / 5
        s.extend(
            [
                line(x(v), 110, x(v), 630),
                line(105, y(v), 625, y(v)),
                text(x(v), 657, f"{v:g}", 16, muted, "middle"),
                text(90, y(v) + 6, f"{v:g}", 16, muted, "end"),
            ]
        )
    s.append(line(105, 630, 625, 110, orange, 2, "8 6"))
    s.extend(dot(x(t), y(p), teal, 5, 0.58) for t, p in pts)
    s.extend(
        [
            text(365, 697, "Measured pKd", 19, ink, "middle"),
            '<g transform="translate(34 370) rotate(-90)">'
            + text(0, 0, "Predicted pKd", 19, ink, "middle")
            + "</g>",
            text(704, 160, "Valid predictions", 19, muted),
            text(704, 216, f"{a['valid']} / {a['n']}", 42, teal, w=700),
        ]
    )
    for i, (label, v) in enumerate(
        [
            ("MAE", (a["valid_only"] or {}).get("mae")),
            ("RMSE", (a["valid_only"] or {}).get("rmse")),
            ("Pearson r", a["pearson"]),
            ("Spearman ρ", a["spearman"]),
        ]
    ):
        yy = 290 + 60 * i
        s.extend(
            [
                text(704, yy, label, 20),
                text(1024, yy, fmt(v), 22, teal, "end", 700),
                line(704, yy + 14, 1024, yy + 14),
            ]
        )
    s.extend(
        [
            line(704, 551, 754, 551, orange, 2, "8 6"),
            text(769, 557, "Perfect agreement", 18, muted),
            text(704, 602, "Metrics use valid predictions only.", 17, muted),
        ]
    )
    save(out / "test_scatter.svg", s, 730)
    s = [
        text(45, 45, "Prediction error on the held-out test set", 30, ink, w=700),
        text(
            45,
            81,
            "214 sequence pairs    /    Lower is better    /    Invalid outputs replaced by the training mean",
            18,
            muted,
        ),
    ]
    series = [
        ("Training mean", m["baseline"], muted),
        ("Zero-shot", m["zero"]["fallback"], blue),
        ("LoRA epoch 3", a["fallback"], teal),
    ]
    high = max(v[k] for _, v, _ in series for k in ("mae", "rmse")) or 1
    for j, k in enumerate(("mae", "rmse")):
        top = 140 + j * 202
        s.append(text(45, top, k.upper() + "  (pKd)", 20, ink, w=700))
        for i, (label, d, c) in enumerate(series):
            yy = top + 40 + i * 44
            w = 730 * d[k] / high
            s.extend(
                [
                    text(45, yy + 6, label, 18),
                    f'<rect x="217" y="{yy - 12}" width="{w}" height="24" fill="{c}" rx="3"/>',
                    text(231 + w, yy + 6, fmt(d[k]), 18, c, w=700),
                ]
            )
    save(out / "test_errors.svg", s, 520)
    page = """<!doctype html><meta charset="utf-8"><title>RNAffinityDB | Qwen3-8B</title>
<style>body{max-width:1100px;margin:24px auto;background:#eff3f6;font-family:sans-serif}img{width:100%}section{margin-bottom:24px;background:white;padding:12px}button{padding:8px}</style>
<script>function png(b){let im=b.previousElementSibling,c=document.createElement('canvas');c.width=im.naturalWidth*3;c.height=im.naturalHeight*3;c.getContext('2d').drawImage(im,0,0,c.width,c.height);let a=document.createElement('a');a.href=c.toDataURL();a.download=im.alt+'.png';a.click()}</script>"""
    import base64

    for name in ["validation", "test_scatter", "test_errors"]:
        enc = base64.b64encode((out / (name + ".svg")).read_bytes()).decode()
        page += f'<section><img alt="{name}" src="data:image/svg+xml;base64,{enc}"><button onclick="png(this)">下载高清 PNG</button></section>'
    (out / "report.html").write_text(page)
