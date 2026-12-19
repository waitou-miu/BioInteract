"""Run from rrm_tokenizer via the bundled Slurm script."""

import os, random, json, hashlib, math, statistics
from contextlib import nullcontext
from pathlib import Path
from datetime import timedelta
import baseline as b

seed = 20261218
world = 4
accum = 4


def read_sets():
    sets = []
    for name, h in [
        ("train", "19f97ca54e607436b4afd5a10fd5b443a631129a72ba1535ef076595e334862c"),
        ("validation", "bd415a66dffc721cb0e2e53d6186a2ff1b626bd526f109c67d0e5aa2ea870adf"),
    ]:
        path = b.data / (name + ".jsonl")
        if hashlib.sha256(path.read_bytes()).hexdigest() != h:
            raise ValueError("Unexpected data: " + name)
        sets.append(b.read(path))
    return sets


def schedule(n, epoch, rank):
    order = list(range(n))
    random.Random(seed + epoch).shuffle(order)
    order += order[: (-n) % (world * accum)]
    return order[rank::world]


def prompt(tok, r):
    return tok.apply_chat_template(
        [dict(role="user", content=r["instruction"] + "\n" + r["input"])],
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )


def encode(tok, r):
    prefix = tok.encode(prompt(tok, r), add_special_tokens=False)
    target = tok.encode(r["output"], add_special_tokens=False) + [tok.eos_token_id]
    return prefix + target, [-100] * len(prefix) + target


def summarize(paths, root):
    reports = []
    for d in paths:
        m = json.loads((d / "metrics.json").read_text())
        rs = b.read(d / "predictions.jsonl")
        ps = [r["prediction"] for r in rs if r["prediction"] is not None]
        ys = [r["target"] for r in rs if r["prediction"] is not None]
        corr = statistics.correlation(ps, ys) if len(set(ps)) > 1 and len(set(ys)) > 1 else None
        reports.append(
            dict(
                epoch=d.name,
                valid=m["valid"],
                n=m["n"],
                valid_rate=m["valid_rate"],
                valid_only=m["qwen_valid_only"],
                fallback=m["qwen_invalid_replaced_by_train_mean"],
                baseline=m["baseline_all"],
                unique_predictions=len(set(ps)),
                pearson_valid=corr,
            )
        )
    complete = [r for r in reports if r["valid"] == r["n"]]
    best = min(complete, key=lambda r: r["valid_only"]["mae"])["epoch"] if complete else None
    (root / "summary.json").write_text(
        json.dumps(dict(lowest_mae_full_coverage=best, epochs=reports), indent=2) + "\n"
    )


def main():
    import torch, torch.distributed as dist
    from torch.nn.parallel import DistributedDataParallel as DDP
    from transformers import AutoModelForCausalLM, AutoTokenizer, GenerationConfig
    from peft import LoraConfig, get_peft_model

    rank = int(os.environ["SLURM_PROCID"])
    count = torch.cuda.device_count()
    if count not in (1, 4):
        raise RuntimeError(f"Unexpected visible devices: {count}")
    idx = 0 if count == 1 else int(os.environ["SLURM_LOCALID"])
    torch.cuda.set_device(idx)
    device = torch.device("cuda", idx)
    dist.init_process_group("nccl", rank=rank, world_size=world, timeout=timedelta(minutes=15))
    root = Path(os.environ["RUN_DIR"])
    train, val = read_sets()
    torch.manual_seed(seed)
    tok = AutoTokenizer.from_pretrained(b.model, local_files_only=True)
    pairs = [encode(tok, r) for r in train]
    net = AutoModelForCausalLM.from_pretrained(
        b.model, dtype=torch.bfloat16, device_map={"": str(device)}, local_files_only=True
    )
    limit = net.config.max_position_embeddings
    longest = max(len(x) for x, _ in pairs)
    if longest > limit:
        raise ValueError("Training input exceeds model context")
    gen = GenerationConfig(
        do_sample=False,
        max_new_tokens=24,
        pad_token_id=tok.pad_token_id,
        eos_token_id=net.generation_config.eos_token_id,
    )
    cfg = LoraConfig(
        task_type="CAUSAL_LM",
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )
    net = get_peft_model(net, cfg)
    net.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    ddp = DDP(net, device_ids=[idx], broadcast_buffers=False, find_unused_parameters=False)
    params = [p for p in net.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=1e-4, weight_decay=0.0)
    torch.manual_seed(seed + rank)
    if rank == 0:
        net.print_trainable_parameters()
        print("train", len(train), "validation", len(val), "longest tokens", longest)
    paths = []
    for epoch in range(1, 4):
        ddp.train()
        order = schedule(len(train), epoch, rank)
        total = torch.zeros((), device=device)
        for start in range(0, len(order), accum):
            opt.zero_grad(set_to_none=True)
            for j, index in enumerate(order[start : start + accum]):
                ids, labels = pairs[index]
                x = torch.tensor([ids], device=device)
                y = torch.tensor([labels], device=device)
                with ddp.no_sync() if j < accum - 1 else nullcontext():
                    with torch.autocast("cuda", dtype=torch.bfloat16):
                        loss = ddp(
                            input_ids=x,
                            attention_mask=torch.ones_like(x),
                            labels=y,
                            use_cache=False,
                        ).loss
                    total += loss.detach()
                    (loss / accum).backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
            opt.step()
            step = start // accum + 1
            if rank == 0 and (step == 1 or step % 10 == 0):
                print("epoch", epoch, "step", step, "rank0 avg loss", total.item() / (step * accum))
        dist.all_reduce(total)
        d = root / f"epoch-{epoch}"
        paths.append(d)
        ddp.eval()
        if rank == 0:
            d.mkdir(exist_ok=True)
            net.save_pretrained(str(d / "adapter"), safe_serialization=True)
            (d / "loss.txt").write_text(str(total.item() / (world * len(order))) + "\n")
        dist.barrier()
        with torch.inference_mode(), (d / f"part-{rank}.jsonl").open("w") as f:
            for i in range(rank, len(val), world):
                x = tok(prompt(tok, val[i]), add_special_tokens=False, return_tensors="pt").to(
                    device
                )
                length = x.input_ids.shape[1]
                if length + 24 > limit:
                    raise ValueError(i)
                ids = net.generate(**x, generation_config=gen)[0, length:].tolist()
                eos = gen.eos_token_id
                ended = ids[-1] in (eos if isinstance(eos, list) else [eos])
                print(
                    json.dumps(
                        dict(
                            line=i + 1,
                            raw=tok.decode(ids, skip_special_tokens=True),
                            ended=ended,
                            input_tokens=length,
                        )
                    ),
                    file=f,
                )
        dist.barrier()
        if rank == 0:
            b.out = d
            b.score(val)
            summarize(paths, root)
        dist.barrier()
    dist.destroy_process_group()


if __name__ == "__main__":
    main()
