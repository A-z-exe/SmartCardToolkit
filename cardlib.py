# -*- coding: utf-8 -*-
"""cardlib - pure PC/SC & ISO 7816 helpers, with no GUI or reader dependency.

This module is intentionally free of ``tkinter`` and ``pyscard`` so it can be
imported anywhere (tests, CI, notebooks, other tools) and unit-tested. The
SmartCart GUI (``smartcard1.py``) builds on it; it does not own this logic.

Public API
----------
    hex_str(data)        -> "AB CD EF"
    sw_name(sw1, sw2)    -> human-readable status-word text
    guess_chip(atr)      -> family hint from the ATR alone
    parse_atr(atr)      -> decoded ATR dict (TS/T0/interface/hist/TCK)
    parse_tlv(data)     -> list of (tag, value)
    tlv_find(data, tag) -> recursive FCI/TLV lookup
    ascii_str(data)     -> printable ASCII (non-printable -> '.')
"""


def hex_str(data):
    """bytes/iterable of ints -> 'AB CD' style hex string (pyscard-style)."""
    if data is None:
        return ""
    try:
        seq = list(data)
    except TypeError:
        seq = [data]
    return " ".join("%02X" % b for b in seq)


def parse_hex(s):
    """'AB CD' / 'abcd' -> list of int bytes."""
    s = (s or "").replace(" ", "")
    return [int(s[i:i + 2], 16) for i in range(0, len(s) - 1, 2)]


# ---------------------------------------------------------------------------
# ISO 7816-4 status words
# ---------------------------------------------------------------------------
SW_TEXT = {
    0x9000: "OK", 0x6100: "More data available", 0x6281: "Partial data",
    0x6300: "Counter / warning", 0x6700: "Wrong length", 0x6800: "CLA not supported",
    0x6981: "Command incompatible with file structure", 0x6982: "Security status not satisfied",
    0x6983: "Authentication blocked", 0x6984: "Reference data invalid",
    0x6985: "Conditions of use not satisfied", 0x6986: "No current EF",
    0x6A80: "Incorrect data in field", 0x6A81: "Function not supported",
    0x6A82: "File / application not found", 0x6A83: "Record not found",
    0x6A84: "Not enough space", 0x6A86: "Incorrect P1/P2", 0x6A88: "Reference not found",
    0x6B00: "Wrong P1/P2", 0x6C00: "Wrong Le", 0x6D00: "INS not supported",
    0x6E00: "CLA not supported", 0x6F00: "No precise diagnosis",
}


def sw_name(sw1, sw2):
    """Return a human-readable description of an ISO status word pair.

    Covers the standard 6x/90/63 codes plus two proprietary families seen in
    the field: 93xx (card blocked / out of service) and 94xx (PIN / auth)."""
    if sw1 is None or sw2 is None:
        return "--"
    v = (sw1 << 8) | sw2
    if v in SW_TEXT:
        return SW_TEXT[v]
    if sw1 == 0x63 and (sw2 & 0xF0) == 0xC0:
        return "Wrong PIN, tries left: %d" % (sw2 & 0x0F)
    if sw1 == 0x94:
        text = {
            0x00: "No EF / PIN reference selected",
            0x01: "Address out of range / invalidated",
            0x02: "Out of range",
            0x03: "No PIN reference / PIN data rejected",
        }.get(sw2)
        if text:
            return "94%02X - %s" % (sw2, text)
        return "Proprietary 94%02X (PIN / auth)" % sw2
    if sw1 == 0x93:
        return "Proprietary 93%02X (card blocked / out of service)" % sw2
    return "%02X%02X" % (sw1, sw2)


# ---------------------------------------------------------------------------
# ATR family heuristics (indicative only; always confirm by probing)
# ---------------------------------------------------------------------------
# (prefix, required substring, family hint). An ATR can look DESFire-like while
# the card still exposes a full ISO filesystem, so treat these as hints.
CARD_SIGNATURES = [
    ("3B7C", "8688", "NXP DESFire / Faraday-like ATR (check both native and ISO modes)"),
    ("3B7C", "8680", "NXP DESFire-like ATR"),
    ("3B7F", "8688", "NXP DESFire / JCOP-like ATR"),
    ("3B8F", "", "NXP JCOP / Secure Element ATR"),
    ("3B9F", "", "NXP JCOP / Secure Element ATR"),
    ("3B02", "", "SLE4442/4428-like memory card ATR"),
    ("3B03", "", "SLE-like memory card ATR"),
    ("3B81", "", "Gemalto / Oberthur SIM/USIM-like ATR"),
    ("3B82", "", "SIM/USIM-like ATR"),
    ("3B74", "", "Contactless / hybrid card ATR (MIFARE-classic like)"),
    ("3B8F", "80 01", "MIFARE Classic 1K on some contact adapters"),
    ("3A", "", "SLE 4442 memory card (old ATR)"),
    ("3B04", "", "SLE 4428 memory card"),
]


def guess_chip(atr_hex):
    """Return a family hint from the ATR alone. Always confirm with probing."""
    s = (atr_hex or "").replace(" ", "").upper()
    if not s:
        return "Unknown"
    for pref, contains, name in CARD_SIGNATURES:
        pref_c = pref.replace(" ", "")
        cont_c = contains.replace(" ", "")
        if s.startswith(pref_c) and (not cont_c or cont_c in s):
            return name
    return "Unrecognised ATR - proprietary / non-standard chip"


def parse_atr(atr_hex):
    """Decode TS / T0 / interface bytes / historical bytes / TCK from an ATR.

    Returns a dict with keys raw/TS/T0/Y1/K/iface/hist/TCK/T, or None when the
    input is not decodable hex."""
    s = (atr_hex or "").replace(" ", "")
    try:
        b = bytes.fromhex(s)
    except Exception:
        return None
    if len(b) < 2:
        return None
    d = {"raw": b, "TS": b[0], "T0": b[1]}
    t0 = b[1]
    d["Y1"] = t0 >> 4
    d["K"] = t0 & 0x0F
    i = 2
    iface = {}
    if t0 & 0x80:
        iface["TA1"] = b[i]; i += 1
    if t0 & 0x40:
        iface["TB1"] = b[i]; i += 1
    if t0 & 0x20:
        iface["TC1"] = b[i]; i += 1
    if t0 & 0x10:
        iface["TD1"] = b[i]; i += 1
    d["iface"] = iface
    d["hist"] = b[i:i + d["K"]]
    d["TCK"] = b[-1] if len(b) > i + d["K"] else None
    d["T"] = iface.get("TD1", 0) & 0x0F
    return d


# ---------------------------------------------------------------------------
# TLV (FCI / PSE) parsing
# ---------------------------------------------------------------------------
def parse_tlv(data, start=0, end=None):
    """Parse ISO/proprietary TLV: returns a list of (tag:int, value:bytes)."""
    if end is None:
        end = len(data)
    out, i = [], start
    while i < end:
        tag = data[i]; i += 1
        if (tag & 0x1F) == 0x1F:
            while i < end:
                b = data[i]; i += 1; tag = (tag << 8) | b
                if not (b & 0x80):
                    break
        if i >= end:
            break
        lb = data[i]; i += 1
        if lb == 0x81 and i < end:
            ln = data[i]; i += 1
        elif lb == 0x82 and i + 1 < end:
            ln = (data[i] << 8) | data[i + 1]; i += 2
        elif lb < 0x80:
            ln = lb
        else:
            break
        out.append((tag, bytes(data[i:i + ln])))
        i += ln
    return out


def tlv_find(data, tag):
    """Recursively find a TLV tag inside (nested) FCI containers (0x6F/0x61/0xA5)."""
    for t, v in parse_tlv(data):
        if t == tag:
            return v
        if t in (0x6F, 0x61, 0xA5, 0xBF0C):
            sub = tlv_find(v, tag)
            if sub is not None:
                return sub
    return None


def ascii_str(data):
    """Render bytes as printable ASCII; non-printable bytes become '.'."""
    return "".join(chr(b) if 32 <= b <= 126 else "." for b in data)
