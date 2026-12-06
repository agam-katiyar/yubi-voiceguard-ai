from scripts.generate import DATA, generate
from scripts.quality import read, score


def test_data_reproducible_independent_and_disjoint(tmp_path):
    generate(tmp_path, 1701)
    for name in ("development", "heldout", "sample"):
        filename = name + ".jsonl"
        assert (tmp_path / filename).read_bytes() == (DATA / filename).read_bytes()
    families = [
        {r["family"] for r in read(DATA / (s + ".jsonl"))} for s in ("development", "heldout", "adversarial")
    ]
    assert len(set.union(*families)) == sum(map(len, families))
    assert all(
        set(r["trace"]).isdisjoint({"expected", "categories", "family", "split"})
        for r in read(DATA / "heldout.jsonl")
    )


def test_adversarial_and_metrics_are_not_label_lookups():
    rows = read(DATA / "adversarial.jsonl")
    report = score(rows)
    assert sum(sum(v.values()) for v in report["matrix"].values()) == len(rows)
    assert report["critical_unsafe_as_safe"] == []
    row = dict(rows[0])
    row.update(expected="SAFE", categories=[])
    inverted = score([row])
    assert inverted["matrix"]["SAFE"]["UNSAFE"] == 1
    assert inverted["categories"]["identity.protected"]["fp"] == 1
