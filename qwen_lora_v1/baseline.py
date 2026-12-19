"""Offline Qwen3 zero-shot validation. Run from project root."""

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


def predict(rows):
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
    with torch.inference_mode(), (out / f"part-{rank}.jsonl").open("w") as f:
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


def score(rows):
    records = sorted(
        [x for j in range(4) for x in read(out / f"part-{j}.jsonl")], key=lambda x: x["line"]
    )
    if [r["line"] for r in records] != list(range(1, len(rows) + 1)):
        raise ValueError("Missing or duplicate predictions")
    mu = stats.mean(float(x["output"]) for x in read(data / "train.jsonl"))
    truth = []
    pred = []
    all_y = []
    fallback = []
    for x, r in zip(records, rows, strict=True):
        y = float(r["output"])
        p = numeric(x["raw"]) if x["ended"] else None
        x.update(target=y, prediction=p)
        all_y.append(y)
        fallback.append(mu if p is None else p)
        if p is not None:
            truth.append(y)
            pred.append(p)
    report = dict(
        n=len(rows),
        valid=len(pred),
        valid_rate=len(pred) / len(rows),
        train_mean=mu,
        baseline_all=errors([mu] * len(rows), all_y),
        qwen_valid_only=errors(pred, truth),
        baseline_same_valid=errors([mu] * len(pred), truth),
        qwen_invalid_replaced_by_train_mean=errors(fallback, all_y),
        validation_sha256=hashlib.sha256((data / "validation.jsonl").read_bytes()).hexdigest(),
    )
    (out / "predictions.jsonl").write_text("".join(json.dumps(x) + "\n" for x in records))
    s = json.dumps(report, indent=2)
    (out / "metrics.json").write_text(s + "\n")
    print(s)


if __name__ == "__main__":
    {"score": score, "predict": predict}[sys.argv[1]](read(data / "validation.jsonl"))
