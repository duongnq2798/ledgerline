"""The load benchmark's made-up miners: valid, wrong as often as asked, the same every time."""

import json
import pathlib
import random

from ledgerline.gen.augment import ALL_TIERS
from ledgerline.gen.round import FAMILIES_V2, build_truth, plan_round
from ledgerline.schemas import validate
from ledgerline.score.document import score_document
from scripts import scale_bench as sb

EVIDENCE = pathlib.Path(__file__).parents[1] / "docs/evidence/scale"


def _truths():
    for seed in range(12):
        for plan in plan_round(bytes([seed]) * 32, 8, ALL_TIERS, FAMILIES_V2):
            yield plan.schema_id, build_truth(plan).truth


def test_answers_are_valid_and_wrong_as_often_as_asked():
    truths = list(_truths())
    for rate, lo, hi in ((0.0, 1.0, 1.0), (0.1, 0.8, 0.95), (1.0, 0.0, 0.5)):
        scores = []
        for n, (sid, truth) in enumerate(truths):
            got = sb.answer(sid, truth, rate, random.Random(n))
            assert validate(sid, got) == []
            scores.append(score_document(sid, truth, got).doc_acc)
        assert lo <= sum(scores) / len(scores) <= hi, (rate, sum(scores) / len(scores))


def test_the_window_is_as_wrong_as_the_live_one():
    obs = [o for i in range(1, 7) for o in sb.window_round((i, 1, [f"h{n}" for n in range(16)]))[1]]
    assert abs(sb.wrong_per_field(obs) - sb.WRONG_LIVE) < 0.04


def test_miners_tend_to_miss_the_same_fields():
    cells = []
    for i in range(1, 7):
        for o in sb.window_round((i, 1, [f"h{n}" for n in range(16)]))[1]:
            cells += [sum(e) for e in zip(*o.errors.values(), strict=True)]
    cells.sort(reverse=True)
    # Independent mistakes at the same rate put 46% of them in the most missed quarter.
    assert sum(cells[:len(cells) // 4]) > 0.52 * sum(cells)


def test_window_is_deterministic_and_covers_every_miner():
    hotkeys = [f"h{i}" for i in range(5)]
    i, obs = sb.window_round((3, 1, hotkeys))
    assert (i, obs) == sb.window_round((3, 1, hotkeys))
    assert i == 3 and len(obs) == 8
    for o in obs:
        assert list(o.scores) == list(o.fps) == list(o.values) == list(o.errors) == hotkeys
        assert all(len(v) == len(o.fields) for v in o.values.values())
        assert all((o.scores[h] < 1.0) == any(o.errors[h]) for h in hotkeys)


def test_each_miner_has_its_own_address_and_a_wait_in_range():
    assert len({sb.address(i) for i in range(1000)}) == 1000
    lo, hi = sb.WAIT_S
    assert sb.wait_s("0" * 32) == lo and lo < sb.wait_s("8" + "0" * 31) < sb.wait_s("f" * 32) < hi


def test_the_published_numbers_are_the_measured_ones():
    page = (EVIDENCE / "README.md").read_text(encoding="utf-8")
    text = " ".join(page.split())

    def load(name):
        return json.loads((EVIDENCE / f"{name}.json").read_text(encoding="utf-8"))

    runs = [load(f"scale-{n}") for n in (16, 64, 256)]
    rounds = [r["rounds"][1] for r in runs]

    def row(name, cell):
        assert f"| {name} | " + " | ".join(cell(r) for r in rounds) + " |" in page

    def secs(*names):
        def cell(r):
            x = sum(r["phases_s"][n] for n in names) if names else r["wall_s"]
            return f"{x:.0f} s" if x >= 10 else f"{x:.1f} s"
        return cell

    row("Whole round", secs())
    row("Render the documents and run the baseline", secs("documents", "baseline"))
    row("Query every miner", secs("query"))
    row("Link copies and compute weights", secs("clusters_and_weights"))
    row("Build requests, score, write and publish the log", secs("build_and_judge", "write", "rest"))
    row("Requests answered and scored", lambda r: f"{r['valid']:,} of {r['requests']:,}")
    row("Answer time beyond the simulated wait, 99th percentile",
        lambda r: f"{r['added_latency_s']['p99']:.2f} s")
    row("Documents sent", lambda r: f"{r['sent_mb']:.0f} MB")
    row("Round log, the public record of the round", lambda r: f"{r['log_mb']:.2f} MB")
    for run in runs:  # the 8 missing answers are the silent miner's, in both rounds
        assert all(r["requests"] - r["valid"] == 8 == sum(r["failures"].values()) for r in run["rounds"])
    a, b, c = (f"{r['peak_memory_mb']:,}" for r in runs)
    assert f"{a}, {b} and {c} MB" in text
    # The columns can be compared: one processor model, one set of documents.
    assert len({r["machine"]["cpu"] for r in runs}) == len({r["seed"] for r in runs}) == 1
    assert len({r["baseline_score"] for r in rounds}) == 1
    light, big = runs[-1]["rounds"]
    linking = "clusters_and_weights"
    share = f"{big['phases_s'][linking] / big['wall_s']:.0%}"
    assert f"is {share} of the round at 256 miners" in text
    assert f"took {share} of that round" in (EVIDENCE.parents[1] / "JUDGING.md").read_text(encoding="utf-8")
    times = big["phases_s"][linking] / rounds[1]["phases_s"][linking]
    assert f"it took {times:.0f} times as long" in text
    assert f"lighter: {light['wall_s']:.0f} s and {light['sent_mb']:.0f} MB" in text
    assert f"about {50 * big['log_mb']:.0f} MB at 256 miners" in text
    assert f"{big['first_wave_mb']:.0f} MB in this round at 256 miners" in text
    assert f"about {big['first_wave_mb'] * 8 / 10:.0f} Mbit/s" in text
    assert f"{runs[-1]['wrong_per_field']} of the fields wrong" in text
    assert f"the average was {sb.WRONG_LIVE:.3f}" in text
    first, second = (load(f"earlier/run-{n}-256")["rounds"][1] for n in (1, 2))
    assert f"took {first['wall_s']:.0f} s" in text and f"and {second['wall_s']:.0f} s" in text
    assert f"the query took {first['phases_s']['query']:.0f} s" in text
