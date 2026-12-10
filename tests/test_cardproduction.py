# -*- coding: utf-8 -*-
"""Unit tests for the cardproduction spec-sheet model and renderers."""
import cardproduction as cp


def _spec():
    s = cp.new_spec("Fuel card", customer="FuelCo", batch_size=1000)
    s.chip = {"vendor": "V", "os": "PBOC 3.0", "memory": "64 KB"}
    s.applets = [cp.Applet("E-purse", "A000000333010101", size_kb=32)]
    s.certifications = ["PBOC"]
    s.personalization = [cp.PersonalizationField("PAN", "Issuer pool")]
    return s


# ------------------------------------------------------------------- AID rules
def test_aid_valid_min_max():
    assert cp.aid_valid("A0" * 5)            # 5 bytes
    assert cp.aid_valid("A0" * 16)           # 16 bytes
    assert not cp.aid_valid("A0" * 4)        # too short
    assert not cp.aid_valid("A0" * 17)       # too long
    assert not cp.aid_valid("ZZ00")          # not hex


def test_aid_normalize_and_format():
    assert cp.normalize_aid("a0 00 00 03:33") == "A000000333"
    assert cp.aid_formatted("a000000333") == "A0 00 00 03 33"


def test_aid_plan_detects_duplicate():
    a = [cp.Applet("X", "A000000333"), cp.Applet("Y", "a0 00 00 03 33")]
    plan = cp.aid_plan(a)
    assert plan["conflict"] is True
    assert any("duplicate" in e for e in plan["errors"])


def test_aid_plan_clean_when_unique():
    a = [cp.Applet("X", "A000000333"), cp.Applet("Y", "A000000444")]
    plan = cp.aid_plan(a)
    assert plan["conflict"] is False and len(plan["entries"]) == 2


# ------------------------------------------------------------------- validation
def test_validate_flags_capacity_overflow():
    s = _spec()
    s.chip["memory"] = "16 KB"
    s.applets[0].size_kb = 32
    issues = cp.validate(s)
    assert any("capacity" in i for i in issues)


def test_validate_clean_spec_has_no_issues():
    assert cp.validate(_spec()) == []


def test_validate_requires_batch_and_chip():
    s = _spec()
    s.batch_size = 0
    s.chip = {}
    issues = cp.validate(s)
    assert any("batch_size" in i for i in issues)
    assert any("chip" in i for i in issues)


# ----------------------------------------------------------------- test plan
def test_test_plan_generated_from_cert():
    s = _spec()
    plan = cp.generate_test_plan(s)
    assert any("PBOC" in c for c in plan)
    assert any("E-purse" in c for c in plan)   # applet functional case


def test_test_plan_includes_batch_witness():
    plan = cp.generate_test_plan(_spec())
    assert any("ATR" in c for c in plan)


# ------------------------------------------------------------------- rendering
def test_markdown_has_sections():
    md = cp.to_markdown(_spec())
    for sec in ["Production Specification", "AID plan", "Test plan",
                "Personalization", "Certification"]:
        assert sec in md, sec


def test_html_is_document_and_has_table():
    html = cp.to_html(_spec())
    assert html.startswith("<!DOCTYPE html>")
    assert "<table>" in html and "<tr>" in html


def test_write_spec_chooses_format_by_extension(tmp_path):
    s = _spec()
    md = cp.write_spec(s, str(tmp_path / "x.md"))
    assert open(md, encoding="utf-8").read().startswith("# Smart Card")
    html = cp.write_spec(s, str(tmp_path / "x.html"))
    assert open(html, encoding="utf-8").read().startswith("<!DOCTYPE")


# ------------------------------------------------------------------- samples
def test_samples_roundtrip_and_are_valid():
    for name, s in cp.samples().items():
        assert cp.ProductionSpec.from_dict(s.to_dict()).to_dict() == s.to_dict()
        assert cp.validate(s) == [], (name, cp.validate(s))


def test_sample_spec_unknown_raises():
    import pytest
    with pytest.raises(KeyError):
        cp.sample_spec("does-not-exist")
