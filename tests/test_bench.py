from bench.tanglebench.generate import generate
from bench.tanglebench.run import run


def test_generator_is_deterministic_and_labelled():
    a, b = generate(3), generate(3)
    assert a == b
    assert len(a["conversation"]) == len(a["labels"]) >= 240
    assert a["conversation"][0]["mid"] == "M-0001"
    mids = {m["mid"] for m in a["conversation"]}
    for q in a["questions"]:
        assert set(q["gold_mids"]) <= mids
    kinds = [t["kind"] for t in a["topics"]]
    assert kinds[0] == kinds[-1]  # the similar-project trap
    assert a["topics"][0]["owner"] != a["topics"][-1]["owner"]


def test_small_run_produces_summary(tmp_path):
    s = run([0], [1000], tmp_path, 240)
    assert (tmp_path / "summary.json").exists()
    assert set(s["conditions"]) == {
        "truncate",
        "vector_rag",
        "contextmux_threads",
        "contextmux_notes",
    }
    for per in s["conditions"].values():
        assert 0.0 <= per["1000"]["evidence_recall"] <= 1.0
