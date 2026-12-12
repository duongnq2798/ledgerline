from ledgerline.gateway.accuracy import BASIS, BookCache, load_book, schema_stats
from ledgerline.validator.logs import log_name, publish_due, write_log

DOCS = [{"doc_id": "d1", "schema_id": "receipt.v1"}, {"doc_id": "d2", "schema_id": "receipt.v1"},
        {"doc_id": "d3", "schema_id": "commercial_invoice.v1"}]


def ok(doc_id, score=1.0, fields=None, f1=1.0):
    return {"doc_id": doc_id, "score": score, "valid": True, "reason": "", "latency_s": 2.0,
            "f1_rows": f1, "field_values": fields if fields is not None else {"total": 1.0}}


def failed(doc_id, reason="timeout"):
    return {"doc_id": doc_id, "score": 0.0, "valid": False, "reason": reason, "latency_s": 20.0,
            "f1_rows": 0.0, "field_values": {}}


def round_log(i, miners, validator="vali"):
    """miners: hotkey -> (uid, skill, results)."""
    return {
        "version": "ll-round/3", "round": i, "end_block": 100 * i, "formula": "v4-syn-llr",
        "validator": {"hotkey": validator, "uid": 0}, "registered": sorted([*miners, validator]),
        "docs": DOCS,
        "miners": [{"uid": uid, "hotkey": hk, "coldkey": "ck-" + hk, "results": res}
                   for hk, (uid, _s, res) in miners.items()],
        "skills": {hk: s for hk, (_u, s, _r) in miners.items()},
        "weights": {"status": "not_due"},
        "post_state": {"miners": {hk: {"n": {"syn": i}, "ema": {"syn": 0.9},
                                       "latencies": [[2.0]]} for hk in miners}},
    }


def publish(tmp_path, *logs):
    priv, pub = tmp_path / "data" / "rounds", tmp_path / "public"
    for lg in logs:
        write_log(priv, lg)
    publish_due(priv, pub, current_block=10**9, tempo=10)
    return pub


def fleet(i, *, a=0.8, b=0.9, off=0.99):
    good = [ok("d1"), ok("d2"), ok("d3")]
    return round_log(i, {"a": (11, a, good), "b": (12, b, good), "off": (8, off, good)})


def test_order_is_best_published_skill_among_the_trusted_only(tmp_path):
    book = load_book(publish(tmp_path, fleet(1)), ["a", "b", "c"])
    assert book.order(["a", "b", "c"]) == ["b", "a", "c"]  # c: no published skill, last
    assert "off" not in book.order(["a", "b", "c"])  # 0.99, but not trusted: never routed to
    assert book.order(["c", "a"]) == ["a", "c"]


def test_without_published_rounds_the_configured_order_stands(tmp_path):
    book = load_book(tmp_path / "public", ["a", "b"])
    assert book.latest_round is None and book.order(["b", "a"]) == ["b", "a"]
    ctx = book.context("a", "receipt.v1")
    assert ctx["miner"] is None and ctx["schema"] is None and ctx["basis"] == BASIS


def test_schema_stats_count_failures_as_zero_and_fields_over_valid_answers():
    lg = round_log(1, {"a": (11, 0.8, [
        ok("d1", score=0.9, fields={"total": 1.0, "seller.name": 0.5}, f1=0.8),
        failed("d2"),
        ok("d3", score=1.0, fields={"total": -3.0}),
    ])})
    s = schema_stats([lg], "a")
    r = s["receipt.v1"]
    assert (r["docs"], r["valid_docs"], r["mean_doc_acc"], r["line_items_f1"]) == (2, 1, 0.45, 0.8)
    assert r["fields"] == {"seller.name": {"n": 1, "exact": 0.0, "mean_value": 0.5},
                           "total": {"n": 1, "exact": 1.0, "mean_value": 1.0}}
    assert s["commercial_invoice.v1"]["fields"]["total"] == {"n": 1, "exact": 0.0,
                                                             "mean_value": -3.0}
    assert schema_stats([lg], "nobody") == {}


def test_context_names_its_basis_round_and_sample(tmp_path):
    pub = publish(tmp_path, fleet(1), fleet(2), fleet(3))
    book = load_book(pub, ["a", "b"], last=2)
    assert book.latest_round == 3 and book.rounds == (2, 3)
    assert book.validator == "vali" and "off" in book.registered
    ctx = book.context("b", "receipt.v1")
    assert ctx["basis"] == BASIS and ctx["published_round"] == 3
    assert ctx["formula"] == "v4-syn-llr"
    assert ctx["miner"]["uid"] == 12 and ctx["miner"]["skill"] == 0.9
    assert ctx["miner"]["rounds_scored"] == 3 and ctx["miner"]["median_latency_s"] == 2.0
    assert ctx["schema"]["rounds"] == [2, 3] and ctx["schema"]["docs"] == 4  # 2 docs x 2 rounds
    assert book.context("b", "vn_einvoice.v1")["schema"] is None
    assert "off" not in book.stats and "off" not in book.rows


def test_an_unreadable_log_is_skipped(tmp_path):
    pub = publish(tmp_path, fleet(1), fleet(2))
    (pub / "rounds" / log_name(2)).write_bytes(b"not gzip")
    book = load_book(pub, ["a"])
    assert book.latest_round == 1 and book.rounds == (1,)


def test_cache_reloads_when_a_round_is_published(tmp_path):
    pub = publish(tmp_path, fleet(1, a=0.5, b=0.4))
    cache = BookCache(pub, ["a", "b"])
    assert cache.get().latest_round == 1 and cache.get().order(["a", "b"]) == ["a", "b"]
    publish(tmp_path, fleet(1, a=0.5, b=0.4), fleet(2, a=0.1, b=0.6))
    assert cache.get().latest_round == 2 and cache.get().order(["a", "b"]) == ["b", "a"]


def test_malformed_published_logs_are_skipped_not_raised(tmp_path):
    good = publish(tmp_path, fleet(1), fleet(3))
    want = load_book(good, ["a", "b", "c"])
    bad_score = fleet(2)
    bad_score["miners"][0]["results"][0]["score"] = "x"
    bad_list = fleet(4)
    priv = tmp_path / "data" / "rounds"
    write_log(priv, bad_score)
    write_log(priv, bad_list)
    publish_due(priv, good, current_block=10**9, tempo=10)
    # round 4 becomes a JSON list (a well-formed but oddly shaped log)
    import gzip
    import json
    (good / "rounds" / log_name(4)).write_bytes(gzip.compress(json.dumps([1, 2]).encode()))
    book = load_book(good, ["a", "b", "c"])
    assert 4 not in book.rounds and book.latest_round == 3
    assert book.order(["a", "b", "c"]) == want.order(["a", "b", "c"]) == ["b", "a", "c"]
    ctx, ref = book.context("b", "receipt.v1"), want.context("b", "receipt.v1")
    assert ctx["miner"] == ref["miner"]
    assert ctx["schema"]["mean_doc_acc"] == ref["schema"]["mean_doc_acc"]


def test_garbage_index_gives_the_configured_order(tmp_path):
    pub = publish(tmp_path, fleet(1))
    (pub / "rounds" / "index.json").write_text('[{"round": 1}]')
    book = load_book(pub, ["a", "b"])
    assert book.latest_round is None and book.order(["a", "b"]) == ["a", "b"]
