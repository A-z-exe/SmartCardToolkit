# -*- coding: utf-8 -*-
"""Unit tests for the carddb catalog / identification engine."""
import carddb


def test_catalog_loads_with_1000_plus_models():
    c = carddb.load()
    assert len(c) >= 1000


def test_stats_shape():
    s = carddb.stats()
    assert s["total"] >= 1000
    assert "families" in s and "confidence" in s


def test_families_sorted_unique():
    fams = carddb.families()
    assert fams == sorted(set(fams))
    assert len(fams) >= 10


# ------------------------------------------------------------------- identify
def test_jcop21_atr_exact_match():
    m = carddb.identify("3B9F960080C7C0000001013146500000")[0]
    assert m.score == 100
    assert "JCOP" in m.family
    assert "exact" in m.evidence or "ATR exact" in m.evidence


def test_atr_prefix_match_scores_positive():
    m = carddb.identify("3B7C868800000124CC2855")[0]
    assert m.score > 0
    assert "MIFARE" in m.family


def test_aids_matched_even_with_empty_atr():
    m = carddb.identify("", aids=["A000000333010101"])[0]
    assert "PBOC" in m.family
    assert m.score >= 70


def test_unrecognised_atr_returns_empty_or_low():
    res = carddb.identify("1F2E")
    # no catalog entry should claim a strong match on nonsense ATR
    assert not res or res[0].score < 70


def test_results_sorted_best_first():
    res = carddb.identify("3B9F")
    scores = [m.score for m in res]
    assert scores == sorted(scores, reverse=True)


# --------------------------------------------------------------------- search
def test_search_by_family_text():
    hits = carddb.search("DESFire")
    assert any("DESFire" in h.family or "DESFire" in h.model for h in hits)


def test_search_empty_returns_empty():
    assert carddb.search("") == []


def test_search_limits_results():
    assert len(carddb.search("SIM", limit=5)) <= 5


# ------------------------------------------------------------------ confidence
def test_confidence_levels_reported_honestly():
    conf = carddb.stats()["confidence"]
    total = carddb.stats()["total"]
    # the catalog is mostly family/prefix level; only a minority are 'exact'
    assert conf.get("exact", 0) < total
    assert sum(conf.values()) == total
