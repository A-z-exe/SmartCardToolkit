# -*- coding: utf-8 -*-
"""Unit tests for the pure PC/SC & ISO 7816 helpers in cardlib."""
import cardlib


# ---------------------------------------------------------------- hex utils
def test_hex_str_basic():
    assert cardlib.hex_str([0xAB, 0x00, 0xFF]) == "AB 00 FF"


def test_hex_str_accepts_bytes():
    assert cardlib.hex_str(b"\x3B\x7C") == "3B 7C"


def test_hex_str_none():
    assert cardlib.hex_str(None) == ""


def test_parse_hex_roundtrip():
    assert cardlib.parse_hex("AB CD EF") == [0xAB, 0xCD, 0xEF]
    assert cardlib.parse_hex("abcd") == [0xAB, 0xCD]


# ---------------------------------------------------------------- status word
def test_sw_name_ok():
    assert cardlib.sw_name(0x90, 0x00) == "OK"


def test_sw_name_known_codes():
    assert "Function not supported" in cardlib.sw_name(0x6A, 0x81)
    assert "Security status not satisfied" in cardlib.sw_name(0x69, 0x82)
    assert "PIN" in cardlib.sw_name(0x63, 0xC3)
    assert cardlib.sw_name(0x63, 0xC3).endswith("3")


def test_sw_name_blocked_card():
    # field evidence: blocked fuel card answered 9303 to 80 CA 00 42 00
    assert "blocked" in cardlib.sw_name(0x93, 0x03)


def test_sw_name_unknown_falls_back_to_hex():
    assert cardlib.sw_name(0x5F, 0x00) == "5F00"


def test_sw_name_none():
    assert cardlib.sw_name(None, None) == "--"


# ---------------------------------------------------------------- ATR parsing
FUEL_ATR = "3B7C18000000868800000124CC2855018114"


def test_parse_atr_fuel_card():
    # 3B 7C | TB1=18 TC1=00 TD1=00 | 12 hist bytes | TCK
    a = cardlib.parse_atr(FUEL_ATR)
    assert a is not None
    assert a["TS"] == 0x3B
    assert a["T0"] == 0x7C
    assert a["K"] == 0x0C
    assert a["iface"]["TB1"] == 0x18
    assert a["hist"] == bytes.fromhex("00868800000124CC28550181")
    assert a["TCK"] == 0x14


def test_parse_atr_with_interface_bytes():
    # T0=0x91 -> TA1 + TD1 present, K=1
    a = cardlib.parse_atr("3B 91 00 00 55 14")
    assert a is not None
    assert "TA1" in a["iface"]
    assert a["iface"]["TD1"] == 0x00
    assert a["K"] == 1
    assert a["hist"] == b"\x55"
    assert a["TCK"] == 0x14


def test_parse_atr_invalid_hex():
    assert cardlib.parse_atr("3B ZZ") is None
    assert cardlib.parse_atr("") is None
    assert cardlib.parse_atr("3B") is None


def test_guess_chip_families():
    assert "JCOP" in cardlib.guess_chip("3B9F960080C7C0000001013146500000")
    assert "DESFire" in cardlib.guess_chip("3B7C18000000868800000124CC2855018114")
    assert "SLE" in cardlib.guess_chip("3B04")
    assert "SIM" in cardlib.guess_chip("3B81")
    assert cardlib.guess_chip("") == "Unknown"


# ---------------------------------------------------------------- TLV parsing
def test_parse_tlv_simple():
    # tag 0x50 len 4 "PBOC", then tag 0x01 len 1 value 0x05
    data = bytes([0x50, 0x04, 0x50, 0x42, 0x4F, 0x43, 0x01, 0x01, 0x05])
    tlv = cardlib.parse_tlv(data)
    assert tlv[0] == (0x50, b"PBOC")
    assert tlv[1] == (0x01, b"\x05")


def test_parse_tlv_long_length():
    # 0x81 form: tag 0x50, len 0x81 0x20 (32)
    payload = bytes(0x20)
    data = bytes([0x50, 0x81, 0x20]) + payload
    tag, val = cardlib.parse_tlv(data)[0]
    assert tag == 0x50 and len(val) == 0x20


def test_tlv_find_nested():
    # 6F > (5F 2D ...), find 0x5F2D through nested container
    inner = bytes([0x5F, 0x2D, 0x02, 0xAA, 0xBB])
    data = bytes([0x6F, len(inner)]) + inner
    assert cardlib.tlv_find(data, 0x5F2D) == b"\xAA\xBB"


def test_tlv_find_missing():
    assert cardlib.tlv_find(bytes([0x50, 0x01, 0x00]), 0x6F) is None


def test_ascii_str():
    assert cardlib.ascii_str(b"PBOC") == "PBOC"
    assert cardlib.ascii_str(b"\x01\x02P") == "..P"
