from engine import *
import hashlib, collections


def check():
    for s in (ROOT / "SHA256SUMS").read_text().splitlines():
        h, n = s.split("  ")
        if hashlib.sha256((ROOT / n).read_bytes()).hexdigest() != h:
            raise ValueError(n)
    db = json.loads((DATA / "cards.json").read_text())
    seen = set()
    ids = set()
    counts = collections.Counter()
    steps = 0
    for group, size in [("train", 38), ("validation", 8), ("test", 14)]:
        items = load(group)
        assert len(items) == size
        pids = {x["pmid"] for x in items}
        assert not pids & seen
        seen.update(pids)
        for row in items:
            assert row["id"] not in ids and row["tools"] == tools
            ids.add(row["id"])
            counts[row["kind"]] += 1
            ms = row["messages"]
            assert len(ms) in (7, 9) and ms[0]["content"] == system

            def replay(history):
                assert history == ms[: len(history)]
                m = ms[len(history)]
                return (
                    "<tool_call>" + dump(m["tool_calls"][0]["function"]) + "</tool_call>"
                    if m.get("tool_calls")
                    else m["content"]
                )

            obj = rollout(ms[:2], db[row["pmid"]], replay)
            assert all(grade(row, obj).values())
            steps += len(obj["calls"])
            obj["final"]["evidence"] = []
            assert not grade(row, obj)["completed"]
            bad = rollout(
                ms[:2],
                db[row["pmid"]],
                lambda _: dump(dict(name="catalog", arguments=dict(pmid="unknown"))),
            )
            assert bad["status"] == "invalid_action"
    assert seen == set(db)
    print("PASS", len(ids), "trajectories", len(seen), "papers", steps, "calls", dict(counts))


if __name__ == "__main__":
    check()
