# -*- coding: utf-8 -*-
"""cardproduction - professional smart-card production spec sheets.

Build, validate and render (Markdown / HTML / JSON) a complete production
specification for a smart-card batch: chip & OS, applet set with AID plan,
personalization, key management, certification scope and a generated test
plan. Pure and dependency-free: no tkinter, no pyscard.

Quick start::

    import cardproduction
    spec = cardproduction.new_spec("PBOC fuel card", customer="...", ...)
    cardproduction.write_spec(spec, "fuel_card_spec.md")
"""
from .spec import (
    Applet, PersonalizationField, ProductionSpec,
    normalize_aid, aid_valid, aid_bytes, aid_formatted, aid_plan,
    generate_test_plan, validate, to_markdown, to_html,
)

__all__ = [
    "Applet", "PersonalizationField", "ProductionSpec",
    "normalize_aid", "aid_valid", "aid_bytes", "aid_formatted", "aid_plan",
    "generate_test_plan", "validate", "to_markdown", "to_html",
    "new_spec", "write_spec", "samples",
]


def new_spec(project, customer, document_id=None, batch_size=10000, **kw):
    """Convenience constructor: a pre-filled, quote-ready spec skeleton."""
    spec = ProductionSpec(document_id=document_id or ("SPEC-" + (project or "spec").upper()[:24]),
                          project=project, customer=customer, batch_size=batch_size, **kw)
    return spec


def write_spec(spec, path) -> str:
    """Write the spec as Markdown or HTML, chosen by the file extension."""
    text = to_html(spec) if str(path).lower().endswith((".html", ".htm")) else to_markdown(spec)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


# ---------------------------------------------------------------------------
# ready-made sample orders (used by the CLI --template flag and the GUI)
# ---------------------------------------------------------------------------

SAMPLES = {
    "pocbc_fuel_card": lambda: ProductionSpec(
        document_id="SPEC-FC-001", project="PBOC National Fuel Card",
        customer="National Fuel Co.", revision="1.0",
        form_factor="PVC credit-size, ISO/IEC 7810 ID-1, 80 kHz contact",
        chip={"vendor": "Faraday F105A class", "family": "Fudan/Faraday PBOC silicon",
              "os": "PBOC-3.0 OS, 64 KB EEPROM", "memory": "64 KB",
              "security": "CC EAL4+ targeted evaluation",
              "interface": "ISO/IEC 7816-3 contact"},
        batch_size=500000,
        applets=[
            Applet("Fuel e-purse (on-line)", "A000000333010101",
                   standard="PBOC MR / CN 3.0", version="1.1", size_kb=32,
                   notes="Main fuel wallet, on-line top-up via POS terminal"),
            Applet("Off-line emergency credit", "A000000333010102",
                   standard="PBOC off-line emergency", version="1.1", size_kb=8,
                   notes="Emergency credit limit per PBOC scheme rulebook"),
        ],
        personalization=[
            PersonalizationField("Card PAN (85B8)", "Issuer PAN pool, 12..16 digits", "RFU 5F20"),
            PersonalizationField("Card number / serial", "Unique per card", "EF 0x03"),
            PersonalizationField("PIN (3 attempts)", "Encrypted with card PIN key at P1", "PIN EF"),
            PersonalizationField("Cardholder name", "Operator data, BCD", "5F20"),
        ],
        certifications=["PBOC", "Common Criteria"],
        security={"Key injection": "HSM-based, per-batch key schedule, two-person rule",
                  "Master keys": "Generated at card factory, distributed to issuer host",
                  "PIN policy": "3 attempts then permanent block"},
        packaging="Shrink-wrapped strips of 10, 1000 per carton, tamper-evident seal",
        delivery={"Location": "Customer data center, secure logistics",
                  "SLA": "4 weeks after key material exchange"},
    ),
    "emv_bank_card": lambda: ProductionSpec(
        document_id="SPEC-EMB-001", project="EMV Co-Badge Contactless Card",
        customer="Commercial Bank X", revision="0.9",
        form_factor="Polyester contactless, ISO/IEC 7810 ID-1, ISO/IEC 14443A 13.56 MHz",
        chip={"vendor": "NXP", "family": "JCOP / SmartMX",
              "os": "SmartMX (Java Card 3.1)", "memory": "64 KB EEPROM + 4 KB RAM",
              "security": "Common Criteria EAL5+",
              "interface": "ISO/IEC 14443A contactless + contact via hybrid option"},
        batch_size=200000,
        applets=[
            Applet("EMV Co-Badge", "A000000333010101",
                   standard="EMV 4.3 / JDA", version="3.2", size_kb=28),
            Applet("Domestic PBOC applet", "A000000333010102",
                   standard="PBOC MR 2012", version="2.0", size_kb=24),
        ],
        personalization=[
            PersonalizationField("PAN", "Issuer pool", "5F20"),
            PersonalizationField("Expiry date", "Issuer data", "5F24"),
            PersonalizationField("DDOL/ADDC", "Bank configuration", "65 / 69"),
        ],
        certifications=["EMV L1", "EMV L2", "EMV L3"],
        packaging="Bundles of 100, anti-ESD sleeves",
    ),
    "usim_operator_sku": lambda: ProductionSpec(
        document_id="SPEC-USIM-001", project="Operator USIM (Nano + Adapter)",
        customer="Teleco Operator Y", revision="1.2",
        form_factor="Nano-USIM (FF4) with full-size adapter, ISO/IEC 7810 ID-000",
        chip={"vendor": "Renesas", "family": "Renesas AE / M3000",
              "os": "M3000 USIM OS, 32 KB EEPROM", "memory": "32 KB",
              "security": "Common Criteria EAL4+",
              "interface": "ISO/IEC 7816 contact"},
        batch_size=1000000,
        applets=[
            Applet("USIM application (3GPP 31.102)", "A00000008780",
                   standard="3GPP TS 31.102", version="3.3", size_kb=16),
        ],
        personalization=[
            PersonalizationField("IMSI", "Operator numbering plan", "EF_IMSI"),
            PersonalizationField("Ki (256-bit)", "Random, HSM injected", "EF_KI"),
            PersonalizationField("SPN / OPLMN", "Operator data", "EF_SPN / EF_OPLMN"),
        ],
        certifications=["Common Criteria"],
        packaging="Nano cards, strips of 100",
    ),
}


def samples() -> dict:
    """Build all sample specs (template -> ProductionSpec)."""
    return {k: v() for k, v in SAMPLES.items()}


def sample_spec(name) -> ProductionSpec:
    """Return a fresh copy of a named sample spec."""
    if name not in SAMPLES:
        raise KeyError("unknown sample %r; available: %s" % (name, ", ".join(SAMPLES)))
    return SAMPLES[name]()
