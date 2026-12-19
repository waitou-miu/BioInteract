"""No network, API key, model or original research records required."""

from pathlib import Path
import sys, math, tempfile

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(root / f) for f in ["scientific_agent_v1", "literature/scripts", "qwen_eval_v1"]
]
import engine, screen
from eval import numeric, errors


def run():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "mini.xml"
        f.write_text(
            "<article><body><p>RNA binding measured by EMSA, Kd = 100 nM.</p></body></article>"
        )
        content = screen.content(f)
        assert all(
            any(r.search(content) for r in screen.compile_set(g).values())
            for g in (screen.methods, screen.affinity, screen.interaction)
        )
    print("1. XML screen passed for synthetic example.")
    y = 9 - math.log10(100)
    assert numeric(">100") is None and y == 7
    print("2. 100 nM → pKd", y, "  Example error:", errors([numeric("7.25")], [y]))
    card = dict(
        pmid="DEMO",
        catalog=dict(cite="PMID:DEMO", keys={"measurement": "a1"}),
        cards={"a1": dict(cite="a1", value=100, unit="nM", error_kind="SEM")},
    )
    actions = [
        dict(name="catalog", arguments=dict(pmid="DEMO")),
        dict(name="read_card", arguments=dict(key="a1")),
    ]
    messages = [
        dict(role="system", content=engine.system),
        dict(role="user", content="PMID DEMO. Report whether the error is a standard deviation."),
    ]
    for i, call in enumerate(actions):
        messages.extend([engine.message(call, i), engine.observation(engine.invoke(card, call), i)])
    answer = dict(answer=dict(use_as_sd=False), evidence=["PMID:DEMO", "a1"])
    messages.append(dict(role="assistant", content=engine.dump(answer)))

    def reply(history):
        index = (len(history) - 2) // 2
        return engine.dump(actions[index] if index < 2 else answer)

    trace = engine.rollout(messages[:2], card, reply)
    row = dict(messages=messages)
    scores = engine.grade(row, trace)
    assert all(scores.values())
    print("3. Scripted tool replay:", scores)
    trace["final"]["evidence"] = []
    assert not engine.grade(row, trace)["completed"]
    print("PASS: wrong citation rejected. This is a software check, not a model result.")


if __name__ == "__main__":
    run()
