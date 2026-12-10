# SmartCart Toolkit

Professional smart-card PC/SC toolkit: a Tkinter **simulator/inspector** for USB
readers (e.g. the ACS **ACR38**), a **data-driven card-identification library of
1000+ models**, and a **production spec-sheet generator** for ordering a card
batch from a cardhouse or integrator.

Pure-Python core modules are dependency-free (standard library only) and fully
unit-tested, so the toolkit degrades gracefully when `pyscard` / a reader are
unavailable.

> ⚖️ **Authorized use only.** Use this tool only on cards and readers you own or
> have written permission to test. Inspection is **read-only** by default; the
> Write tab is for your own blank / programmable cards. Issuer-protected data
> (fuel balances, bank keys, PINs) is **not** bypassed — decrypting it requires
> the issuer's SAM / keys, which this tool does not have.

---

## Capabilities

| Area | What it does |
|---|---|
| **Reader / card events** | Live PC/SC detection of readers and card insert/remove (pyscard `CardMonitor`). |
| **Chip analysis** | ATR decoding, PBOC/PSE application discovery (SELECT + READ RECORD, FCI/TLV parse), blocked-card detection via proprietary `93xx` / `94xx` status words. |
| **Card library (1000+)** | JCOP/SmartMX, MIFARE Classic/DESFire/Plus/Ultralight, NTAG/ICode, Infineon SLE/OPTIGA, SIM/USIM/eUICC operator SKUs, Fudan, Renesas AE/M3000, JavaCard, PBOC/EMV applets, national eID/passport, health & transit/access credentials. Scored by ATR prefix + discovered AIDs with an honest **confidence** label (`exact` / `family` / `prefix`) and per-match evidence. |
| **Chip contact map (C1–C8)** | Clickable pads, each annotated with electrical role and PIN-requirement. |
| **Terminal simulators** | Phone / SIM / Fuel / NFC / Auto, drawn on a canvas with PIN-gated flows. |
| **Write / format** | ISO 7816 writes, MIFARE LoadKey/Auth/Write, and format (zero-fill / SLE reset / PBOC e-purse init) — double-confirmed; issued cards reject it by design. |
| **Production order** | Describe a batch and export a professional **specification sheet** (Markdown + print-friendly HTML): chip/OS, applet set with an AID plan, personalization, key management, certification scope, and a generated test plan. |
| **Windows ACR38 workaround** | APDUs sent as case-3 (no trailing *Le*) with `61xx` GET RESPONSE chasing, because some Windows builds reject case-4 APDUs (`ERROR_INVALID_PARAMETER`). |

---

## Quick start

```powershell
pip install pyscard
python smartcart1.py
```

Requires Windows 10/11 (or any OS with PC/SC), an ACR38 / PC/SC reader, and
Python 3.9+. The GUI launches even without `pyscard` — it reports the missing
dependency and still exposes the card library and production tabs.

### Single-file exe

```powershell
pip install pyinstaller
pyinstaller SmartCart1_v2.spec    # -> dist\SmartCart1_v2.exe
```

`carddb/catalog.json` is bundled via the spec `datas` entry; `cardproduction`
is pure Python and is traced automatically.

---

## Module map

```
smartcart1.py          Tkinter GUI (SmartCardApp). The only module that needs a reader.
cardlib.py             Pure PC/SC + ISO 7816 helpers: ATR/TLV parse, status words, hex utils.
carddb/                Data-driven identification library.
  catalog.json           1079 model entries (21 families), ATR + AID patterns.
  generator.py           Deterministic regenerator for the catalog.
  cli.py                 `smartcard-db` console entry (identify/search/stats/families).
cardproduction/        Production spec-sheet model + renderers (pure).
  spec.py                ProductionSpec, AID plan, validation, generated test plan, md/html.
  cli.py                 `smartcard-spec` console entry (new/validate/generate).
tests/                 Unit tests (pytest). No reader or GUI required.
```

The GUI imports `cardlib`, `carddb` and `cardproduction`; none of them import
the GUI. That separation is what makes the core testable in CI and reusable.

---

## CLI

Installed as console entry points (`pip install .`), or run as modules:

```powershell
# identify a card from its ATR (and discovered AIDs)
python -m carddb identify "3B9F960080C7C0000001013146500000"
python -m carddb identify "3B7C1800..." --aids A000000333010101

# free-text catalog search
python -m carddb search DESFire --limit 10

# catalog statistics / families
python -m carddb stats
python -m carddb families

# production spec sheet
python -m cardproduction new --template emv_bank_card --out spec.json
python -m cardproduction validate --in spec.json
python -m cardproduction generate --in spec.json --out spec.html
```

### Python API

```python
import carddb, cardproduction

carddb.stats()                      # {'total': 1079, ...}
carddb.identify("3B9F...3146500000")  # JCOP21 36K @ 100%

spec = cardproduction.new_spec("Fuel card", customer="FuelCo", batch_size=500000)
spec.applets.append(cardproduction.Applet("Fuel e-purse", "A000000333010101",
                                          standard="PBOC MR / CN 3.0", size_kb=32))
print(cardproduction.validate(spec))          # blocking issues (empty == clean)
open("spec.md", "w", encoding="utf-8").write(cardproduction.to_markdown(spec))
```

Three pre-rendered, quote-ready spec sheets ship in [`samples/specs/`](samples/specs):
`pocbc_fuel_card`, `emv_bank_card` and `usim_operator_sku` — each in Markdown and
print-friendly HTML. They double as runnable examples of the API.

Regenerate the catalog deterministically:

```powershell
python -m carddb.generator    # rewrites carddb/catalog.json
```

**Confidence honesty:** only ~20 entries are `exact` (AID-identified applets and
byte-exact documented ATRs); the rest are family/prefix-level — which is the
most that ATR-only identification can legitimately claim.

---

## Tests & CI

```powershell
python -m pytest -v
```

`tests/` covers the pure core: `cardlib` (ATR/TLV/status-word parsing), `carddb`
(catalog load/identify/search/confidence), and `cardproduction` (AID rules,
validation, test-plan generation, md/html rendering, sample round-trips). No
reader or display is required.

GitHub Actions (`.github/workflows/ci.yml`):

- **test** — `pytest` on Python 3.9–3.12 plus a CLI smoke pass.
- **build-exe** — on `main`/tags: builds `dist\SmartCart1_v2.exe` and uploads it
  as an artifact.
- **release** — on `v*` tags: creates a GitHub Release with the exe.

---

## Responsible use / ethics

This is a **defensive, educational** tool for your own hardware. If you find a
vulnerability in a card you do not own, disclose it to the issuer /
manufacturer privately first. The production-spec generator is a planning
document, not a keying tool: it does not create, distribute, or bypass issuer
keys.

## License

MIT — see [`LICENSE`](LICENSE).
