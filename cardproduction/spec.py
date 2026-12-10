# -*- coding: utf-8 -*-
"""cardproduction.spec - smart-card production order / spec-sheet model.

A production spec ("specification sheet") is the professional document a card
integrator or cardhouse needs in order to quote, build and certify a smart-card
batch: chip selection, OS, applet set with AID plan, personalization, key
management, certification scope, test plan, and delivery terms.

Everything in this module is pure (no tkinter, no pyscard, no filesystem)
except the small rendering helpers, so it is trivially unit-testable and can be
reused by the GUI tab, the CLI and any future backend.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from datetime import date, datetime

# ---------------------------------------------------------------------------
# model
# ---------------------------------------------------------------------------


@dataclass
class Applet:
    """One application (applet / logical record set) to be built on the chip."""
    name: str
    aid: str                      # hex, no spaces, e.g. "A000000333010101"
    standard: str = ""           # ISO/EMV/PBOC/OASIS reference
    version: str = ""
    size_kb: int = 0             # approximate applet+files footprint
    notes: str = ""


@dataclass
class PersonalizationField:
    """One field written at personalization time (P1/P2 or on-card file)."""
    name: str
    source: str                  # where the value comes from (random, MRZ, issuer pool...)
    location: str = ""           # e.g. "EF 0x0405", "RFU in 5F20", "AID bytes 5-7"


@dataclass
class ProductionSpec:
    """A complete card production request.

    ``chip`` is a dict with keys: vendor, family, os, memory, security.
    ``certifications`` / ``security`` / ``packaging`` / ``delivery`` keep free
    form so new requirements do not break old documents.
    """
    document_id: str
    project: str
    customer: str
    contact: str = ""
    revision: str = "0.1"
    date: str = field(default_factory=lambda: date.today().isoformat())
    form_factor: str = "Credit-size contact IC card, ISO/IEC 7810 ID-1 / 7816-1"
    chip: dict = field(default_factory=dict)
    batch_size: int = 0
    applets: list = field(default_factory=list)          # List[Applet]
    personalization: list = field(default_factory=list)   # List[PersonalizationField]
    certifications: list = field(default_factory=list)   # [str]
    security: dict = field(default_factory=dict)
    packaging: str = ""
    delivery: dict = field(default_factory=dict)
    notes: str = ""

    # ------------------------------------------------------------- (de)serialize
    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "ProductionSpec":
        d = dict(d or {})
        d["applets"] = [Applet(**a) for a in d.get("applets", [])]
        d["personalization"] = [PersonalizationField(**p)
                               for p in d.get("personalization", [])]
        keep = {k: v for k, v in d.items()
                if k in cls.__dataclass_fields__ and k not in
                ("applets", "personalization")}
        keep["applets"] = d["applets"]
        keep["personalization"] = d["personalization"]
        return cls(**keep)

    def to_json(self, indent=2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> "ProductionSpec":
        return cls.from_dict(json.loads(text))


# ---------------------------------------------------------------------------
# AID helpers
# ---------------------------------------------------------------------------

_AID_RE = re.compile(r"^[0-9A-Fa-f]{10,32}$")


def normalize_aid(aid: str) -> str:
    return (aid or "").replace(" ", "").replace(":", "").upper()


def aid_valid(aid: str) -> bool:
    a = normalize_aid(aid)
    return bool(_AID_RE.match(a))


def aid_bytes(aid: str) -> list:
    a = normalize_aid(aid)
    return [int(a[i:i + 2], 16) for i in range(0, len(a), 2)]


def aid_formatted(aid: str) -> str:
    a = normalize_aid(aid)
    return " ".join(a[i:i + 2] for i in range(0, len(a), 2)) if a else ""


def aid_plan(applets) -> list:
    """Return [{name, aid, bytes, offset}] plus a scheme note.

    Detects duplicate AIDs (a build-blocking conflict) and reports the free
    allocation of the 16-byte ISO 7816-4 AID space per application.
    """
    seen, rows, errors = {}, [], []
    for ap in applets:
        a = normalize_aid(ap.aid)
        if not aid_valid(a):
            errors.append("%s: AID %r is not valid 5..16-byte hex" % (ap.name, ap.aid))
            continue
        if a in seen:
            errors.append("duplicate AID %s (%s / %s)"
                          % (aid_formatted(a), seen[a], ap.name))
            continue
        seen[a] = ap.name
        rows.append({"name": ap.name, "aid": a, "aid_formatted": aid_formatted(a),
                     "bytes": len(a) // 2, "offset": 0,
                     "standard": ap.standard, "version": ap.version})
    return {"entries": rows, "errors": errors,
            "conflict": len(errors) > 0}


# ---------------------------------------------------------------------------
# test plan generation
# ---------------------------------------------------------------------------

_CERT_TESTS = {
    "EMV L1": "Chip conformance: ISO/IEC 7816 electrical & ATR; EMV 4.x L1 test cases",
    "EMV L2": "Applet conformance: EMV 4.x L2 test cases (contact + contactless if hybrid)",
    "EMV L3": "Host integration: L3 test script with acquirer/issuer STK scenarios",
    "PBOC": "PBOC MR transaction test cases: cash, non-cash, off-line + on-line PIN",
    "FIPS 140-2": "Cryptographic module security: validation test cases, key zeroization",
    "FIPS 140-3": "Cryptographic module security: FIPS 140-3 test cases (post-2024)",
    "Common Criteria": "CC EAL evaluation evidence pack (SD/SFR + TOE test log)",
    "NFC Forum": "NFC Forum Tag/Type conformance suite where applicable",
}

_PIN_TESTS = [
    "PIN: 3-fail block policy enforced (unblock vector verified per policy)",
    "PIN: verify/change/unblock flows return expected status words",
]

_BATCH_TESTS = [
    "100% ATR conformance check on the production line",
    "100% personalization verification (read-back + hash of critical fields)",
    "Sample audit rate: >= 1% full conformance suite on shipped batches",
    "ESD/handling witness batch retained for 12 months",
]


def generate_test_plan(spec) -> list:
    """Build the QA test plan as a list of case strings, driven by the spec."""
    cases = []
    for cert in spec.certifications or []:
        key = cert.strip()
        cases.append(_CERT_TESTS.get(key, "Custom certification: %s - test cases per scheme" % key))
    if any("PIN" in p.name.upper() for p in spec.personalization or []):
        cases.extend(_PIN_TESTS)
    for ap in spec.applets or []:
        cases.append("Applet '%s': functional test cases per %s"
                     % (ap.name, ap.standard or "its specification"))
    cases.extend(_BATCH_TESTS)
    return cases


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------

def validate(spec) -> list:
    """Return a list of human-readable issues (empty == valid for quoting)."""
    issues = []
    if not spec.document_id:
        issues.append("document_id missing")
    if not spec.project:
        issues.append("project name missing")
    if not spec.customer:
        issues.append("customer missing")
    if spec.batch_size <= 0:
        issues.append("batch_size must be > 0")
    if not spec.chip.get("vendor") or not spec.chip.get("os"):
        issues.append("chip vendor/OS must be selected")
    if not spec.applets:
        issues.append("at least one applet is required")
    plan = aid_plan(spec.applets)
    issues.extend(plan["errors"])
    total_kb = sum(a.size_kb for a in spec.applets)
    mem = str(spec.chip.get("memory", "")).upper()
    m = re.search(r"(\d+)\s*K", mem)
    if m and total_kb:
        capacity = int(m.group(1))
        if total_kb > capacity:
            issues.append("applets need %d KB but chip capacity is %d KB"
                          % (total_kb, capacity))
    if not spec.certifications:
        issues.append("no certification scope selected (quote may be limited)")
    return issues


# ---------------------------------------------------------------------------
# renderers
# ---------------------------------------------------------------------------

def _kv_table(pairs):
    out = ["| Field | Value |", "|---|---|"]
    for k, v in pairs:
        out.append("| %s | %s |" % (k, str(v).replace("|", "/") or "-"))
    return "\n".join(out)


def to_markdown(spec) -> str:
    """Render a print-ready production spec sheet as Markdown."""
    chip = spec.chip or {}
    plan = aid_plan(spec.applets)
    issues = validate(spec)
    lines = []
    p = lines.append

    p("# Smart Card Production Specification")
    p("")
    p(_kv_table([
        ("Document ID", spec.document_id),
        ("Project", spec.project),
        ("Customer", spec.customer),
        ("Contact", spec.contact),
        ("Revision", spec.revision),
        ("Date", spec.date),
    ]))
    p("")
    p("## 1. Overview")
    p("")
    p("**%s** for **%s**: %s pcs batch of %s with the following applications: %s."
      % (spec.project, spec.customer, format(spec.batch_size, ","),
         spec.form_factor, ", ".join(a.name for a in spec.applets) or "-"))
    if spec.notes:
        p("")
        p(spec.notes)
    p("")
    p("## 2. Physical")
    p("")
    p("- Form factor: %s" % spec.form_factor)
    p("- Batch size: %s" % format(spec.batch_size, ","))
    if spec.packaging:
        p("- Packaging: %s" % spec.packaging)
    for k, v in (spec.delivery or {}).items():
        p("- Delivery %s: %s" % (k, v))
    p("")
    p("## 3. Chip & Secure Element")
    p("")
    p(_kv_table([
        ("Vendor", chip.get("vendor", "")),
        ("Family / model", chip.get("family", "")),
        ("Operating system", chip.get("os", "")),
        ("Memory", chip.get("memory", "")),
        ("Security evaluation", chip.get("security", "")),
        ("Interface", chip.get("interface", spec.form_factor)),
    ]))
    p("")
    p("## 4. Application set & AID plan")
    p("")
    if plan["entries"]:
        p("| Applet | AID | AID (hex) | Bytes | Standard | Version | Footprint |")
        p("|---|---|---|---|---|---|---|")
        for r, a in zip(plan["entries"], [x for x in spec.applets if aid_valid(x.aid)]):
            p("| %s | %s | %s | %d | %s | %s | %s KB |"
              % (r["name"], r["aid"], r["aid_formatted"], r["bytes"],
                 r["standard"] or "-", r["version"] or "-", a.size_kb or "-"))
    else:
        p("_No applets defined._")
    if plan["errors"]:
        p("")
        p("**AID plan conflicts:**")
        for e in plan["errors"]:
            p("- %s" % e)
    p("")
    sec = spec.security or {}
    p("## 5. Security & key management")
    p("")
    if sec:
        for k, v in sec.items():
            p("- **%s**: %s" % (k, v))
    else:
        p("- Key injection: secure factory line, HSM-protected, key schedule per batch.")
        p("- Card master keys generated per batch; public/issuing keys distributed "
          "to the host at delivery.")
    p("")
    p("## 6. Personalization")
    p("")
    if spec.personalization:
        p("| Field | Source | Location |")
        p("|---|---|---|")
        for f_ in spec.personalization:
            p("| %s | %s | %s |" % (f_.name, f_.source, f_.location or "-"))
    else:
        p("_No personalization fields defined._")
    p("")
    p("## 7. Certification scope")
    p("")
    if spec.certifications:
        for c in spec.certifications:
            p("- %s" % c)
    else:
        p("_None selected._")
    p("")
    p("## 8. Test plan")
    p("")
    for i, c in enumerate(generate_test_plan(spec), 1):
        p("%d. %s" % (i, c))
    p("")
    p("## 9. Review & approval")
    p("")
    p("| Role | Name | Sign-off | Date |")
    p("|---|---|---|---|")
    p("| Engineering |  |  |  |")
    p("| Quality |  |  |  |")
    p("| Customer |  |  |  |")
    p("")
    if issues:
        p("## 10. Open issues")
        p("")
        for i in issues:
            p("- %s" % i)
    p("")
    p("---")
    p("*Generated by SmartCart production tooling - %s*" % datetime.now().strftime("%Y-%m-%d %H:%M"))
    return "\n".join(lines)


def to_html(spec) -> str:
    """Minimal, print-friendly HTML version of the same spec sheet."""
    md = to_markdown(spec).replace("\r\n", "\n")
    body_lines = []
    for ln in md.split("\n"):
        ln_esc = ln.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if ln.startswith("# "):
            body_lines.append("<h1>%s</h1>" % ln[2:])
        elif ln.startswith("## "):
            body_lines.append("<h2>%s</h2>" % ln[3:])
        elif ln.startswith("- "):
            body_lines.append("<p class='item'>&#8226; %s</p>" % ln[2:])
        elif re.match(r"^\d+\. ", ln):
            body_lines.append("<p class='item'>%s</p>" % ln)
        elif ln.startswith("|") and "---" not in ln:
            cells = [c for c in ln.strip("|").split("|")]
            tag = "th" if body_lines and body_lines[-1].startswith("<tr><th") else "td"
            body_lines.append("<tr>" + "".join("<%s>%s</%s>" % (tag, c, tag)
                                               for c in cells) + "</tr>")
        elif ln.startswith("_") and ln.endswith("_") and len(ln) > 2:
            body_lines.append("<p><i>%s</i></p>" % ln.strip("_"))
        elif ln.startswith("---"):
            body_lines.append("<hr/>")
        elif ln:
            body_lines.append("<p>%s</p>" % ln_esc)
    # join table rows into <table> blocks
    html_rows = []
    in_table = False
    body = []
    for x in body_lines:
        if x.startswith("<tr>"):
            if not in_table:
                body.append("<table>")
                in_table = True
            body.append(x)
        else:
            if in_table:
                body.append("</table>")
                in_table = False
            body.append(x)
    if in_table:
        body.append("</table>")
    css = ("body{font-family:Segoe UI,Arial,sans-serif;max-width:900px;margin:24px auto;"
           "color:#111}h1{border-bottom:3px solid #0b5394;padding-bottom:6px;color:#0b5394}"
           "h2{color:#0b5394;margin-top:22px}table{border-collapse:collapse;width:100%;margin:10px 0}"
           "td,th{border:1px solid #999;padding:6px 8px;font-size:14px}th{background:#0b5394;color:#fff}"
           "p.item{margin:2px 0 2px 16px}hr{border:none;border-top:1px solid #ccc}"
           "@media print{body{margin:0;max-width:none}}")
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'>"
            "<title>Production Spec %s</title><style>%s</style></head>"
            "<body>%s</body></html>"
            % (spec.document_id, css, "\n".join(body)))
