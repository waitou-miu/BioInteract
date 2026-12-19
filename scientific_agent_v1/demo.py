from engine import *


def demo(task_id):
    db = json.loads((DATA / "cards.json").read_text())
    row = next(
        r for group in ["train", "validation", "test"] for r in load(group) if r["id"] == task_id
    )
    ms = row["messages"]

    def replay(history):
        m = ms[len(history)]
        if m.get("tool_calls"):
            return "<tool_call>" + dump(m["tool_calls"][0]["function"]) + "</tool_call>"
        return m["content"]

    trace = rollout(ms[:2], db[row["pmid"]], replay)
    print(ms[1]["content"])
    for c in trace["calls"]:
        print(dump(c), "→", dump(invoke(db[row["pmid"]], c)))
    print("Answer", dump(trace["final"]))
    print("Scores", grade(row, trace))
    return row, trace


if __name__ == "__main__":
    demo("42770329-audit")
