from engine import *
from report import merge, report
import os, random, contextlib, datetime


def render(tok, msgs):
    return tok.apply_chat_template(
        msgs, tools=tools, tokenize=False, add_generation_prompt=True, enable_thinking=False
    )


def examples(tok, rows):
    pairs = []
    for row in rows:
        ms = row["messages"]
        for i in range(2, len(ms), 2):
            m = ms[i]
            target = (
                ("<tool_call>\n" + dump(m["tool_calls"][0]["function"]) + "\n</tool_call>")
                if m.get("tool_calls")
                else m["content"]
            )
            ids = tok.encode(render(tok, ms[:i]), add_special_tokens=False)
            ans = tok.encode(target, add_special_tokens=False) + [tok.eos_token_id]
            pairs.append((ids + ans, [-100] * len(ids) + ans))
    return pairs


def main():
    import torch, torch.distributed as dist
    from torch.nn.parallel import DistributedDataParallel as DDP
    from peft import LoraConfig, get_peft_model, PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, GenerationConfig

    rank = int(os.environ["SLURM_PROCID"])
    count = torch.cuda.device_count()
    if count not in (1, 4):
        raise RuntimeError("GPU visibility mismatch")
    idx = 0 if count == 1 else int(os.environ["SLURM_LOCALID"])
    torch.cuda.set_device(idx)
    dev = torch.device("cuda", idx)
    dist.init_process_group("nccl", rank=rank, world_size=4, timeout=datetime.timedelta(minutes=25))
    root = Path(os.environ["RUN_DIR"])
    model = Path("models/Qwen3-8B")
    seed = 20261218
    torch.manual_seed(seed)
    tok = AutoTokenizer.from_pretrained(model, local_files_only=True)
    pairs = examples(tok, load("train"))
    val = load("validation")
    db = json.loads((DATA / "cards.json").read_text())

    def base():
        return AutoModelForCausalLM.from_pretrained(
            model, dtype=torch.bfloat16, device_map={"": str(dev)}, local_files_only=True
        )

    net = base()
    cfg = GenerationConfig(
        do_sample=False,
        max_new_tokens=192,
        pad_token_id=tok.pad_token_id,
        eos_token_id=net.generation_config.eos_token_id,
    )
    if max(len(x) for x, y in pairs) > net.config.max_position_embeddings:
        raise ValueError("context overflow")
    if not rank:
        print("training turns", len(pairs), "longest", max(len(x) for x, y in pairs))

    def evaluate(model_net, rows, path):
        path.mkdir(exist_ok=True)
        model_net.eval()

        def generate(history):
            x = tok(render(tok, history), return_tensors="pt", add_special_tokens=False).to(dev)
            length = x.input_ids.shape[1]
            if length + 192 > model_net.config.max_position_embeddings:
                raise ValueError("context overflow")
            y = model_net.generate(**x, generation_config=cfg, use_cache=True)[0, length:].tolist()
            eos = cfg.eos_token_id
            if y and y[-1] in (eos if isinstance(eos, list) else [eos]):
                y = y[:-1]
            return tok.decode(y, skip_special_tokens=False).strip()

        with torch.inference_mode(), (path / f"part-{rank}.jsonl").open("w") as f:
            for row in rows[rank::4]:
                run = rollout(row["messages"][:2], db[row["pmid"]], generate)
                result = dict(id=row["id"], kind=row["kind"], scores=grade(row, run), **run)
                print(dump(result), file=f, flush=True)
        dist.barrier()
        if rank == 0:
            merge(path, rows)
        dist.barrier()
        return json.loads((path / "metrics.json").read_text())

    cfg_lora = LoraConfig(
        task_type="CAUSAL_LM",
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )
    net = get_peft_model(net, cfg_lora)
    net.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    ddp = DDP(net, device_ids=[idx], broadcast_buffers=False, find_unused_parameters=False)
    params = [p for p in net.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=1e-4, weight_decay=0.0)
    torch.manual_seed(seed + rank)
    scores = []
    for epoch in range(1, 4):
        ddp.train()
        acc = 2
        indices = list(range(len(pairs)))
        random.Random(seed + epoch).shuffle(indices)
        indices += indices[: (-len(indices)) % (4 * acc)]
        order = indices[rank::4]
        loss_sum = torch.zeros((), device=dev)
        for start in range(0, len(order), acc):
            opt.zero_grad(set_to_none=True)
            for j, index in enumerate(order[start : start + acc]):
                ids, labels = pairs[index]
                x = torch.tensor([ids], device=dev)
                y = torch.tensor([labels], device=dev)
                with ddp.no_sync() if j < acc - 1 else contextlib.nullcontext():
                    with torch.autocast("cuda", dtype=torch.bfloat16):
                        loss = ddp(
                            input_ids=x,
                            attention_mask=torch.ones_like(x),
                            labels=y,
                            use_cache=False,
                        ).loss
                    loss_sum += loss.detach()
                    (loss / acc).backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
            opt.step()
            if rank == 0 and start % 10 == 0:
                print(
                    "epoch",
                    epoch,
                    "step",
                    start // acc + 1,
                    "local loss",
                    loss_sum.item() / (start + acc),
                )
        dist.all_reduce(loss_sum)
        d = root / f"epoch-{epoch}"
        if rank == 0:
            d.mkdir(exist_ok=True)
            net.save_pretrained(str(d / "adapter"), safe_serialization=True)
            (d / "loss.txt").write_text(str(loss_sum.item() / len(indices)))
        dist.barrier()
        m = evaluate(net, val, d)
        scores.append(tuple(m[k] for k in ("completed", "evidence", "answer", "tool_sequence")))
    best = scores.index(max(scores)) + 1
    if rank == 0:
        (root / "selected.txt").write_text(str(best))
    dist.barrier()
    del opt, ddp, params, net, loss
    import gc

    gc.collect()
    torch.cuda.empty_cache()
    frozen = base().eval()
    test = load("test")
    evaluate(frozen, test, root / "zero-test")
    tuned = PeftModel.from_pretrained(
        frozen, str(root / f"epoch-{best}" / "adapter"), is_trainable=False, local_files_only=True
    )
    evaluate(tuned, test, root / "lora-test")
    if rank == 0:
        report(root, best)
    dist.barrier()
    dist.destroy_process_group()


if __name__ == "__main__":
    main()
