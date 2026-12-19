"""Run one held-out example or an entire test split with an already downloaded PEFT adapter."""

import argparse, os, sys, json, statistics
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=["affinity", "agent"])
    p.add_argument("adapter", type=Path)
    p.add_argument("--model", type=Path, default=root / "models/Qwen3-8B")
    p.add_argument(
        "--all",
        action="store_true",
        help="Evaluate the whole held-out split instead of one example",
    )
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    for file in ("adapter_model.safetensors", "adapter_config.json"):
        if not (args.adapter / file).is_file():
            p.error("Missing local adapter file: " + file)
    if not (args.model / "config.json").is_file():
        p.error("Missing local base model")
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM, GenerationConfig
    from peft import PeftModel

    sys.path[:0] = [str(root / "qwen_test_v1"), str(root / "scientific_agent_v1")]
    import engine, report, run

    tok = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    base = AutoModelForCausalLM.from_pretrained(
        args.model, local_files_only=True, dtype=torch.bfloat16, device_map={"": "cuda:0"}
    )
    net = PeftModel.from_pretrained(
        base, str(args.adapter), is_trainable=False, local_files_only=True
    ).eval()
    agent = args.task == "agent"
    cfg = GenerationConfig(
        do_sample=False,
        max_new_tokens=192 if agent else 24,
        pad_token_id=tok.pad_token_id,
        eos_token_id=base.generation_config.eos_token_id,
    )

    def generate(history):
        text = tok.apply_chat_template(
            history,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
            **({"tools": engine.tools} if agent else {}),
        )
        x = tok(text, return_tensors="pt", add_special_tokens=False).to("cuda:0")
        with torch.inference_mode():
            ids = net.generate(**x, generation_config=cfg)[0, x.input_ids.shape[1] :].tolist()
        eos = cfg.eos_token_id
        ended = ids[-1] in (eos if isinstance(eos, list) else [eos])
        if agent:
            return tok.decode(ids[:-1] if ended else ids, skip_special_tokens=False).strip()
        return tok.decode(ids, skip_special_tokens=True), ended

    records = []
    if agent:
        rows = engine.load("test")
        db = json.loads((engine.DATA / "cards.json").read_text())
        for row in rows if args.all else rows[:1]:
            run_data = engine.rollout(row["messages"][:2], db[row["pmid"]], generate)
            records.append(dict(id=row["id"], scores=engine.grade(row, run_data), **run_data))
        summary = report.summarize(records)
    else:
        data = root / "rnaffinity_sft_v1/data"
        rows = run.read(data / "test.jsonl")
        mu = statistics.mean(float(r["output"]) for r in run.read(data / "train.jsonl"))
        for i, row in enumerate(rows if args.all else rows[:1], 1):
            raw, ended = generate(
                [dict(role="user", content=row["instruction"] + "\n" + row["input"])]
            )
            records.append(
                dict(
                    line=i,
                    raw=raw,
                    prediction=run.numeric(raw) if ended else None,
                    target=float(row["output"]),
                )
            )
        ys = [r["target"] for r in records if r["prediction"] is not None]
        ps = [r["prediction"] for r in records if r["prediction"] is not None]
        ok = len(set(ys)) > 1 and len(set(ps)) > 1
        summary = dict(
            n=len(records),
            valid=len(ps),
            valid_only=run.errors(ps, ys),
            baseline_same_valid=run.errors([mu] * len(ys), ys),
            pearson=statistics.correlation(ps, ys) if ok else None,
            spearman=statistics.correlation(run.ranks(ps), run.ranks(ys)) if ok else None,
        )
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("x") as f:
        json.dump(
            dict(task=args.task, full_test=args.all, summary=summary, predictions=records),
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(summary)


if __name__ == "__main__":
    main()
