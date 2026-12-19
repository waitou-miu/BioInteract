"""Offline Qwen3 test inference. Run from project root."""

import hashlib, json, math, os, re, statistics as stats, sys
from pathlib import Path

data = Path("rnaffinity_sft_v1/data")
model = Path("models/Qwen3-8B")
out = Path(os.getenv("RUN_DIR", "results/zero-local"))


def read(f):
    return [json.loads(s) for s in f.read_text().splitlines()]


def numeric(s):
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", s.strip()):
        return None
    x = float(s)
    return x if math.isfinite(x) and abs(x) < 1e100 else None


def predict(rows, adapter):
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM, GenerationConfig

    rank = int(os.environ["SLURM_PROCID"])
    count = torch.cuda.device_count()
    if count not in (1, 4):
        raise RuntimeError(f"Unexpected GPU count {count}")
    device = "cuda:" + str(0 if count == 1 else int(os.environ["SLURM_LOCALID"]))
    torch.cuda.set_device(device)
    tok = AutoTokenizer.from_pretrained(model, local_files_only=True)
    net = AutoModelForCausalLM.from_pretrained(
        model, dtype=torch.bfloat16, device_map={"": device}, local_files_only=True
    ).eval()
    print(rank, device, os.getenv("CUDA_VISIBLE_DEVICES"), torch.cuda.get_device_name())
    cfg = GenerationConfig(
        do_sample=False,
        max_new_tokens=24,
        pad_token_id=tok.pad_token_id,
        eos_token_id=net.generation_config.eos_token_id,
    )
    from peft import PeftModel

    net = PeftModel.from_pretrained(
        net, str(adapter), is_trainable=False, local_files_only=True
    ).eval()
    if not any(
        "lora_B" in n and torch.count_nonzero(p).item() > 0 for n, p in net.named_parameters()
    ):
        raise RuntimeError("No trained LoRA parameters loaded")
    for name in ("zero", "epoch-3"):
        from contextlib import nullcontext

        context = net.disable_adapter() if name == "zero" else nullcontext()
        with context, torch.inference_mode(), (out / f"{name}-{rank}.jsonl").open("w") as f:
            for i in range(rank, len(rows), 4):
                r = rows[i]
                prompt = r["instruction"] + "\n" + r["input"]
                text = tok.apply_chat_template(
                    [dict(role="user", content=prompt)],
                    tokenize=False,
                    add_generation_prompt=True,
                    enable_thinking=False,
                )
                x = tok(text, add_special_tokens=False, return_tensors="pt").to(device)
                length = x.input_ids.shape[1]
                if length + 24 > net.config.max_position_embeddings:
                    raise ValueError(i)
                ids = net.generate(**x, generation_config=cfg)[0, length:].tolist()
                raw = tok.decode(ids, skip_special_tokens=True)
                eos = cfg.eos_token_id
                ended = ids[-1] in (eos if isinstance(eos, list) else [eos])
                print(
                    json.dumps(dict(line=i + 1, raw=raw, ended=ended, input_tokens=length)),
                    file=f,
                    flush=True,
                )


def errors(pred, truth):
    if not truth:
        return None
    e = [a - b for a, b in zip(pred, truth, strict=True)]
    return dict(mae=stats.mean(map(abs, e)), rmse=math.sqrt(stats.mean(x * x for x in e)))


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def ranks(values):
    from bisect import bisect_left, bisect_right

    s = sorted(values)
    return [(bisect_left(s, v) + bisect_right(s, v) + 1) / 2 for v in values]


def score(rows, name, mu):
    records = sorted(
        [r for j in range(4) for r in read(out / f"{name}-{j}.jsonl")], key=lambda x: x["line"]
    )
    if [x["line"] for x in records] != list(range(1, len(rows) + 1)):
        raise ValueError("Incomplete shard set")
    truth = []
    pred = []
    fallback = []
    all_y = []
    for x, r in zip(records, rows, strict=True):
        y = float(r["output"])
        p = numeric(x["raw"]) if x["ended"] else None
        x.update(target=y, prediction=p)
        all_y.append(y)
        fallback.append(mu if p is None else p)
        if p is not None:
            truth.append(y)
            pred.append(p)
    (out / (name + "-predictions.jsonl")).write_text("".join(json.dumps(x) + "\n" for x in records))
    ok = len(set(truth)) > 1 and len(set(pred)) > 1
    return dict(
        n=len(rows),
        valid=len(pred),
        valid_rate=len(pred) / len(rows),
        valid_only=errors(pred, truth),
        baseline_same_valid=errors([mu] * len(pred), truth),
        fallback=errors(fallback, all_y),
        unique_predictions=len(set(pred)),
        pearson=stats.correlation(pred, truth) if ok else None,
        spearman=stats.correlation(ranks(pred), ranks(truth)) if ok else None,
    )


def main():
    import charts

    src = Path(os.environ["LORA_DIR"])
    adapter = src / "epoch-3" / "adapter"
    weights = adapter / "adapter_model.safetensors"
    summary = json.loads((src / "summary.json").read_text())
    if summary["lowest_mae_full_coverage"] != "epoch-3":
        raise ValueError("Unexpected selected checkpoint")
    if abs(summary["epochs"][2]["valid_only"]["mae"] - 0.6808878504672897) > 1e-8:
        print("Validation MAE differs from the reported run. Recording this run separately.")
    hashes = {k: digest(data / (k + ".jsonl")) for k in ["train", "validation", "test"]}
    if hashes != dict(
        train="19f97ca54e607436b4afd5a10fd5b443a631129a72ba1535ef076595e334862c",
        validation="bd415a66dffc721cb0e2e53d6186a2ff1b626bd526f109c67d0e5aa2ea870adf",
        test="8287b76478ce562149809172c749571b5deff50fd9899d436ee44107ae296411",
    ):
        raise ValueError("Split hash mismatch")
    rows = read(data / "test.jsonl")
    if len(rows) != 214:
        raise ValueError(len(rows))
    if sys.argv[1] == "predict":
        predict([{"input": r["input"], "instruction": r["instruction"]} for r in rows], adapter)
        return
    mu = stats.mean(float(r["output"]) for r in read(data / "train.jsonl"))
    report = dict(
        split="test",
        n=len(rows),
        train_mean=mu,
        hashes=hashes,
        adapter=str(adapter),
        adapter_sha256=digest(weights),
        baseline=errors([mu] * len(rows), [float(r["output"]) for r in rows]),
    )
    for name in ["zero", "epoch-3"]:
        report[name] = score(rows, name, mu)
    text = json.dumps(report, indent=2, allow_nan=False)
    (out / "metrics.json").write_text(text + "\n")
    print(text)
    charts.render(out, report, summary["epochs"], read(out / "epoch-3-predictions.jsonl"))
    import tarfile

    with tarfile.open(str(out) + ".tar.gz", "w:gz") as z:
        z.add(out, arcname=out.name)


if __name__ == "__main__":
    main()
