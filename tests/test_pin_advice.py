# -*- coding: utf-8 -*-
"""VERIFY response interpretation - wording and the "stop retrying" rules.

Observed on a real Iranian PBOC fuel card: 9403 (no ISO PIN reference),
6700 (8-byte PIN block rejected) and finally 6983 (PIN blocked). The GUI
must never encourage more VERIFY attempts after any of those.
"""
import pytest

smartcart1 = pytest.importorskip("smartcart1")

advice = smartcart1.pin_sw_advice


def test_success():
    kind, title, text = advice(0x90, 0x00)
    assert kind == "ok"
    assert "9000" in text


def test_wrong_pin_reports_remaining_tries():
    kind, _title, text = advice(0x63, 0xC2)
    assert kind == "wrong"
    assert "2" in text


def test_pin_blocked_is_a_hard_stop():
    kind, title, text = advice(0x69, 0x83)
    assert kind == "blocked"
    assert "6983" in text
    assert "issuer" in text.lower()
    assert "do not" in text.lower()


def test_94xx_means_no_chip_pin_not_a_bad_pin():
    kind, _title, text = advice(0x94, 0x03)
    assert kind == "unsupported"
    assert "9403" in text
    assert "not asking for a pin" in text.lower()
    assert "do not retry" in text.lower()


def test_6700_explains_non_emv_length():
    kind, _title, text = advice(0x67, 0x00)
    assert kind == "length"
    assert "6700" in text
    assert "do not" in text.lower()


def test_6a86_points_at_p2_only():
    kind, _title, text = advice(0x6A, 0x86)
    assert kind == "other"
    assert "P2=00" in text


def test_6a88_means_no_reference():
    kind, _title, text = advice(0x6A, 0x88)
    assert kind == "unsupported"
    assert "no" in text.lower() and "pin" in text.lower()


def test_unknown_sw_still_returns_named_status():
    kind, _title, text = advice(0x6D, 0x00)
    assert kind == "other"
    assert "6D00" in text
