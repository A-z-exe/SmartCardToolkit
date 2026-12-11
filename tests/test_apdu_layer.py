# -*- coding: utf-8 -*-
"""Regression tests for the APDU transport layer in smartcart1.

These run headless: no Tk window, no reader. They guard the two bugs seen on
real hardware:

  * ``toHexString`` in pyscard rejects ``bytes`` ("not a list of bytes"), so
    ``_send`` must hand back the raw list returned by ``transmit``.
  * a card reset (SCARD_W_RESET_CARD, 0x80100068) must be detected so the
    caller can reconnect instead of dying.
"""
import pytest

smartcart1 = pytest.importorskip("smartcart1")
pytest.importorskip("smartcard.util")


class FakeConn:
    """Minimal CardConnection stand-in."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.sent = []

    def transmit(self, apdu):
        self.sent.append(list(apdu))
        return self.responses.pop(0)


def test_send_returns_a_list_pyscard_can_format():
    from smartcard.util import toHexString

    conn = FakeConn([([0x6F, 0x00], 0x90, 0x00)])
    data, sw1, sw2 = smartcart1.SmartCardApp._send(
        None, conn, [0x00, 0xA4, 0x04, 0x00, 0x02, 0x3F, 0x00])

    assert (sw1, sw2) == (0x90, 0x00)
    assert data == [0x6F, 0x00]
    # regression: returning bytes() here raised "not a list of bytes"
    assert toHexString(data) == "6F 00"


def test_send_chases_61xx_with_get_response():
    conn = FakeConn([([], 0x61, 0x04), ([0xAA, 0xBB], 0x90, 0x00)])
    data, sw1, sw2 = smartcart1.SmartCardApp._send(
        None, conn, [0x00, 0xB0, 0x00, 0x00, 0x00])

    assert (sw1, sw2) == (0x90, 0x00)
    assert data == [0xAA, 0xBB]
    assert conn.sent[1] == [0x00, 0xC0, 0x00, 0x00, 0x04]


def test_is_card_reset_detects_windows_error_code():
    exc = Exception("The smart card has been reset, so any shared state "
                    "information is invalid. (0x80100068)")
    assert smartcart1.SmartCardApp._is_card_reset(exc) is True


def test_is_card_reset_ignores_other_errors():
    assert smartcart1.SmartCardApp._is_card_reset(
        Exception("No card inserted")) is False
