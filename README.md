# SmartCart v3

Smart-card security testing simulator for the **ACR38** (USB smart-card reader)
over PC/SC — GUI in Tkinter/ttk, talks to real cards via `pyscard`.

> ⚖️ **Authorized use only.** Use this tool only on cards/readers you own or
> have written permission to test. It performs **read-only** inspection by
> default; the Write tab is intended for your own blank/programmable cards.
> Protected issuer data (fuel balances, bank keys) is **not** bypassed —
> decryption needs the issuer's SAM/keys, which this tool does not have.

## Features

- **Reader detection** with live card insert/remove events.
- **Chip analysis**: ATR decoding, PBOC/PSE application discovery (SELECT +
  READ RECORD, FCI/TLV parsing), blocked-card detection (`93xx`).
- **Card library — 1000+ models** (`carddb/`): JCOP/SmartMX, MIFARE
  Classic/DESFire/Plus/Ultralight, NTAG/ICode, Infineon SLE/OPTIGA, SIM/USIM/
  eUICC operator SKUs, Fudan, Renesas AE/M3000, JavaCard platforms, PBOC/EMV
  applets (AID-identified), national eID/passports, health credentials,
  transit/access schemes. The engine scores ATR prefixes + discovered AIDs
  and reports a **confidence** (exact / family / prefix) — an ATR alone rarely
  names a single silicon die, so matches come with evidence.
- **Chip contact map (C1–C8)**: clickable pads with role / PIN-requirement info.
- **Terminal simulators** (Phone / SIM / Fuel / NFC / Auto) visualised on a
  canvas, PIN-gated flows.
- **Write/format tools** for blank cards you own: ISO 7816 writes, MIFARE
  LoadKey/Auth/Write, format (zero-fill / SLE reset / PBOC e-purse init) —
  double-confirmed, and issued cards reject it by design.
- **Windows ACR38 workaround**: APDUs are sent as case-3 (no trailing *Le*)
  with `61xx` GET RESPONSE chasing, because some Windows builds reject
  case-4 APDUs (`ERROR_INVALID_PARAMETER`).

## Quick start

```powershell
pip install pyscard
python smartcart1.py
```

Requires: Windows 10/11, ACR38 (or any PC/SC) reader, Python 3.12+.

## Build a single-file exe

```powershell
pip install pyinstaller
pyinstaller SmartCart1_v2.spec   # -> dist\SmartCart1_v2.exe
```

`carddb/catalog.json` is bundled into the exe via the spec `datas` entry.

## The card library (`carddb`)

The catalog is **data-driven** — no code changes needed to extend it:

```python
import carddb
carddb.stats()                       # {'total': 1079, 'families': {...}, ...}
carddb.identify("3B9F960080C7C0000001013146500000")   # JCOP21 36K @ 100%
carddb.identify("", aids=["A000000333010101"])         # PBOC e-purse applet
carddb.search("desfire")             # free-text
```

Regenerate the catalog (deterministic):

```powershell
python -m carddb.generator           # rewrites carddb/catalog.json
```

Each entry: `model, vendor, family, kind, memory, os, security, notes,
aid, confidence` + ATR patterns. **Confidence honesty:** only 20 entries are
`exact` (AID-identified applets and byte-exact documented ATRs); the rest
are family/prefix-level, which is the most ATR-only identification can
legitimately claim.

## Responsible disclosure / ethics

This project is a **defensive, educational** tool for testing your own
hardware. If you find vulnerabilities in cards you don't own, disclose them
to the issuer/manufacturer privately first.

## License

MIT — see `LICENSE`.
