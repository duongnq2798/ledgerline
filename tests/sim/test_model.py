import random

from ledgerline.score.fingerprint import NULL_DIGEST, is_abstention
from ledgerline.sim.model import NULL, F, K, Miner, run_world, simulate_round, wrong_value


def test_rounds_are_seeded_and_shaped():
    ms = [Miner("a", 0.2), Miner("b", kind="exact", source="a"), Miner("h", 0.1, kind="hidden")]
    d1, b1 = simulate_round(random.Random("s"), 1, ms)
    d2, b2 = simulate_round(random.Random("s"), 1, ms)
    assert d1 == d2 and b1 == b2 and len(d1) == len(b1) == K
    o = d1[0]
    assert set(o.values) == {"a", "b"} and len(o.fields) == F  # hidden miners are not observed
    assert o.values["a"] == o.values["b"] and o.fps["a"] == o.fps["b"]
    assert o.scores["a"] == sum(not e for e in o.errors["a"]) / F


def test_wrong_values_follow_a_zipf_law():
    r = random.Random(0)
    draws = [wrong_value(r) for _ in range(6000)]
    assert draws.count(NULL) > draws.count("w1") > draws.count("w5") > 0
    assert "t" not in draws


def test_the_simulated_null_is_the_production_abstention():
    """Final review I4: the simulator's empty field is the digest field_digests gives an
    empty field, so the LLR (and tau's calibration) treat it as they treat a live one."""
    assert NULL == NULL_DIGEST and is_abstention("f0", NULL)


def test_partition_copies_answer_uncertain_fields_in_turn():
    ms = [Miner("src", 0.0, kind="hidden")]
    ms += [Miner(f"p{j}", kind="partition", source="src", index=j, k=2) for j in range(2)]
    docs, _ = simulate_round(random.Random(1), 1, ms)
    for o in docs:
        for a, b in zip(o.values["p0"], o.values["p1"], strict=True):
            assert NULL in (a, b) or a == b == "t"  # never both answer an uncertain field
    assert any(o.values["p0"] != o.values["p1"] for o in docs)


def test_perturb_copies_drift_from_their_source():
    ms = [Miner("a", 0.1), Miner("b", kind="perturb", source="a", noise=0.5)]
    docs, _ = simulate_round(random.Random(2), 1, ms)
    assert any(o.fps["a"] != o.fps["b"] for o in docs)


def test_run_world_uses_the_production_mechanism():
    ms = [Miner("a", 0.05), Miner("b", kind="exact", source="a"), Miner("c", 0.2)]
    run = run_world(ms, "v3-syn-hard", "w", rounds=4, evaluate_from=3)
    assert len(run.results) == 2  # rounds 3 and 4
    last = run.results[-1]
    assert last.clustering.cluster_of("a") == ("a", "b")  # 4 rounds x 8 docs >= 20 shared
    assert last.weights["a"] == last.weights["b"] and last.top == ("a", "b")


def test_blank_copies_empty_one_answered_field_on_some_documents():
    ms = [Miner("a", 0.1), Miner("b", kind="blank", source="a", noise=0.5)]
    docs, _ = simulate_round(random.Random(3), 1, ms, k=40)
    changed = [o for o in docs if o.values["a"] != o.values["b"]]
    assert 0 < len(changed) < len(docs)
    for o in changed:
        diff = [(x, y) for x, y in zip(o.values["a"], o.values["b"], strict=True) if x != y]
        assert len(diff) == 1 and diff[0][0] != NULL and diff[0][1] == NULL
    assert simulate_round(random.Random(3), 1, ms, k=40)[0] == docs


def test_blank_copies_leave_the_honest_world_unchanged():
    """Blanking draws from the noise stream only, so the source's answers are the same with
    and without a blanking copy (common random numbers)."""
    one = run_world([Miner("a", 0.1)], "v4-syn-llr", "crn", rounds=2)
    two = run_world([Miner("a", 0.1), Miner("b", kind="blank", source="a", noise=0.5)],
                    "v4-syn-llr", "crn", rounds=2)
    assert one.skills[-1]["a"] == two.skills[-1]["a"]
