# tests/score/test_llr.py
import dataclasses
import math

import pytest

from ledgerline.score.clusters import find_clusters
from ledgerline.score.llr import is_linked, llr_evidence, pair_evidence, same_ip
from ledgerline.score.mechanism import mechanism
from ledgerline.score.window import DocObs

V3 = mechanism("v3-syn-hard")
HONEST = ("c", "d", "e", "f")


def doc(i, **answers):
    """answers[h] = tuple of value tokens; "t" is the true value."""
    n = len(next(iter(answers.values())))
    return DocObs(i, f"d{i}", tuple(f"f{k}" for k in range(n)),
                  {h: sum(v == "t" for v in vs) / n for h, vs in answers.items()},
                  {h: "|".join(vs) for h, vs in answers.items()}, dict(answers),
                  {h: tuple(v != "t" for v in vs) for h, vs in answers.items()})


def shared_error(i):  # a and b both answer the rare wrong "x"; four honest miners are right
    return doc(i, a=("x", "t"), b=("x", "t"), **{h: ("t", "t") for h in HONEST})


def test_shared_rare_wrong_value_is_informative_evidence():
    ev = pair_evidence([shared_error(i) for i in range(10)], "a", "b", V3)
    p = 1 / 6  # (n + 1) / (M + 2): none of the M = 4 OTHER miners gave "x"
    assert (ev.docs, ev.informative) == (10, 10)
    assert ev.llr == round(10 * math.log((0.5 + 0.5 * p) / p), 9)


def test_misses_and_common_errors():
    lone = doc(0, a=("x", "t"), b=("t", "t"), **{h: ("t", "t") for h in HONEST})
    common = doc(1, a=("y", "t"), b=("y", "t"), **{h: ("y", "t") for h in HONEST})
    both = doc(2, a=("x", "t"), b=("z", "t"), **{h: ("t", "t") for h in HONEST})
    ev = pair_evidence([lone, common, both], "a", "b", V3)
    assert ev.informative == 0  # "y" is everyone's mistake: p-hat = 5/6 > 0.5, skipped
    # a -> b: a's two rare mistakes were not repeated (2 log 0.5); b -> a: one (log 0.5)
    assert ev.llr == round(math.log(0.5), 9)


def test_a_copys_own_noise_does_not_hide_it():
    """b repeats a's rare mistakes and adds rare mistakes of its own (perturbation): the
    a -> b direction only tests a's mistakes, so b's noise costs nothing there."""
    w = [shared_error(i) for i in range(10)]
    w += [doc(10 + i, a=("t", "t"), b=("t", f"n{i}"), **{h: ("t", "t") for h in HONEST})
          for i in range(30)]
    ev = pair_evidence(w, "a", "b", V3)
    p = 1 / 6
    assert ev.informative == 10
    assert ev.llr == round(10 * math.log((0.5 + 0.5 * p) / p), 9)  # max(a->b, b->a) = a->b


def test_documents_without_both_responses_are_skipped():
    o = doc(0, a=("x", "t"), **{h: ("t", "t") for h in HONEST})
    assert pair_evidence([o], "a", "b", V3).docs == 0


def test_ip_evidence_alone_never_links():
    """Review Focus 1: every demo miner shares one IP. IP equality adds log 10 but is never a
    link on its own: a link needs >= 10 informative shared errors as well."""
    mech = dataclasses.replace(V3, llr_tau=0.0)
    w = [doc(i, a=("t", "t"), b=("t", "t"), **{h: ("t", "t") for h in HONEST})
         for i in range(400)]
    ips = dict.fromkeys(("a", "b", *HONEST), "77.216.230.5")
    ev = llr_evidence(w, ["a", "b", *HONEST], mech, ips)
    assert ev[("a", "b")].llr == round(math.log(10), 9) and not is_linked(ev[("a", "b")], mech)
    clu = find_clusters(w, ["a", "b", *HONEST], {}, dataclasses.replace(mech, identity_share=2.0),
                        ips=ips)
    assert all(len(c) == 1 for c in clu.clusters) and clu.links == ()


def test_llr_link_needs_both_thresholds():
    mech = dataclasses.replace(V3, llr_tau=5.0, identity_share=2.0)  # identity off
    hks = ["a", "b", *HONEST]
    linked = find_clusters([shared_error(i) for i in range(10)], hks, {}, mech)
    assert linked.cluster_of("a") == ("a", "b")
    (lk,) = linked.links
    assert (lk.kind, lk.informative, lk.docs, lk.same_ip) == ("llr", 10, 10, False)
    nine = find_clusters([shared_error(i) for i in range(9)], hks, {},
                         dataclasses.replace(mech, llr_tau=0.0))
    assert nine.links == ()
    high = find_clusters([shared_error(i) for i in range(10)], hks, {},
                         dataclasses.replace(mech, llr_tau=12.6))  # 10 log 3.5 = 12.53
    assert high.links == ()


def test_rarity_counts_a_hard_linked_group_once():
    """c1 and c2 are exact copies (one hard-link group) that also answer "x": counted as two
    operators they would make "x" look twice as common."""
    w = [doc(i, a=("x", "t"), b=("x", "t"), c1=("x", "t"), c2=("x", "t"), d=("t", "t"),
             e=("t", "t")) for i in range(3)]
    hks = ["a", "b", "c1", "c2", "d", "e"]
    alone = llr_evidence(w, hks, V3, {})[("a", "b")]
    grouped = llr_evidence(w, hks, V3, {}, [("c1", "c2")])
    assert alone.llr == round(3 * math.log(0.75 / 0.5), 9)  # p = (2 + 1) / (4 + 2)
    assert grouped[("a", "b")].llr == round(3 * math.log(0.7 / 0.4), 9)  # p = (1 + 1) / (3 + 2)
    assert ("c1", "c2") not in grouped  # already linked: not tested again


def test_no_tau_means_no_statistical_links():
    w = [shared_error(i) for i in range(30)]
    clu = find_clusters(w, ["a", "b", *HONEST], {}, dataclasses.replace(V3, identity_share=2.0))
    assert clu.links == ()


def test_same_ip_needs_two_known_equal_addresses():
    assert same_ip({"a": "1.2.3.4", "b": "1.2.3.4"}, "a", "b")
    assert not same_ip({"a": None, "b": None}, "a", "b")
    assert not same_ip({"a": "1.2.3.4"}, "a", "b")


@pytest.mark.parametrize("phi", [0.0, 1.0])
def test_fidelity_must_leave_both_hypotheses_possible(phi):
    with pytest.raises(ValueError):
        pair_evidence([shared_error(0)], "a", "b", dataclasses.replace(V3, llr_fidelity=phi))


# -- Final review I4: an abstention is not a value ----------------------------------------------


def abstaining(i, n_rare=0):
    """a and b leave the buyer empty and return no rows (abstentions) where four honest miners
    are right; on the first `n_rare` documents they also share the rare wrong total "x"."""
    from ledgerline.score.fingerprint import LINE_FIELD, NO_ROWS_DIGEST, NULL_DIGEST

    fields = ("buyer", "total", LINE_FIELD)
    total = "x" if i < n_rare else "t"
    ans = {"a": (NULL_DIGEST, total, NO_ROWS_DIGEST), "b": (NULL_DIGEST, total, NO_ROWS_DIGEST),
           **{h: ("t", "t", "t") for h in HONEST}}
    return DocObs(i, f"d{i}", fields, {h: sum(v == "t" for v in vs) / 3 for h, vs in ans.items()},
                  {h: "|".join(vs) for h, vs in ans.items()}, ans,
                  {h: tuple(v != "t" for v in vs) for h, vs in ans.items()})


def test_shared_abstentions_never_link_two_miners():
    """Two honest miners that abstain on the same fields share no wrong value: an abstention
    is never tested, never counted as shared and never in p-hat's numerator."""
    w = [abstaining(i) for i in range(50)]
    ev = pair_evidence(w, "a", "b", V3)
    assert (ev.docs, ev.informative, ev.llr) == (50, 0, 0.0)
    mech = dataclasses.replace(V3, llr_tau=0.0, identity_share=2.0)  # any evidence would link
    assert find_clusters(w, ["a", "b", *HONEST], {}, mech).links == ()


def test_a_copy_repeating_rare_non_null_mistakes_still_links():
    w = [abstaining(i, n_rare=10) for i in range(50)]
    ev = pair_evidence(w, "a", "b", V3)
    p = 1 / 6
    assert ev.informative == 10 and ev.llr == round(10 * math.log((0.5 + 0.5 * p) / p), 9)
    mech = dataclasses.replace(V3, llr_tau=5.0, identity_share=2.0)
    (lk,) = find_clusters(w, ["a", "b", *HONEST], {}, mech).links
    assert (lk.kind, lk.a, lk.b, lk.informative) == ("llr", "a", "b", 10)


def test_an_abstention_after_a_rare_mistake_is_a_miss():
    """b abstains where a gave a rare wrong value: a's value is still tested, and missed."""
    from ledgerline.score.fingerprint import NULL_DIGEST

    o = doc(0, a=("x", "t"), b=(NULL_DIGEST, "t"), **{h: ("t", "t") for h in HONEST})
    # b's own rare mistake, which a misses: L(b -> a) = log 0.5. The pair's LLR is the max of
    # both directions, so it is log 0.5 only if L(a -> b) holds the miss on document 0 too.
    other = doc(1, a=("t", "t"), b=("y", "t"), **{h: ("t", "t") for h in HONEST})
    ev = pair_evidence([o, other], "a", "b", V3)
    assert (ev.informative, ev.llr) == (0, round(math.log(0.5), 9))
