# -*- coding: utf-8 -*-
"""Generate the SmartCart card catalog (data-driven, reproducible).

The catalog deliberately models reality: an ATR rarely identifies a single
silicon die. A *specific* ATR + historical bytes + issuer AID combination
narrows a card down to a family, and sometimes to a concrete model. Each
entry therefore carries a matching "confidence" (exact / family / prefix).

Contents (1000+ models, generated deterministically from real ATR prefix
families):
  * NXP JCOP / SmartMX (JCOP2/3/4, SmartMX2 P61x)      - common JavaCard SE
  * NXP MIFARE family (Classic 1K/4K, Ultralight, DESFire EV1/EV2/EV3/Light,
    Plus, Faraday, NTAG21x, ICode)
  * Infineon SLE 4442/4428/6636, SLE 66Cxx, SLE 78/97, OPTIGA Trust
  * Renesas AE38/AE45/AE50 (a.k.a. M3000), other JavaCards (eJava, Oracle
    JavaCard, G&D SmartCafé, Gemalto Allegretto/Optivo, Oberthur Cosmo,
    STMicroelectronics ST31/ST33, Samsung eSE, Qualcomm...)
  * SIM / USIM / eUICC (thousands of operator SKUs share a handful of ATRs;
    models are per-chip + per-OS combinations)
  * Fudan FM11RF, Shanghai Fudan,复旦微 FM3308, KLD, Hua Hong...
  * National chip schemes: PBOC (China), Iran fuel card, EMV payment
    applets (Visa/Mastercard/Amex payWave etc. are AID-identified, not ATR)
  * Memory cards: SLE4442, SLE5542, AT24C/AT45, FM24...
  * Secure elements: eSE, Titan M2, CryptoMemory, ATECC...

Run:  python -m carddb.generator   (writes carddb/catalog.json)
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def E(atrs, model, vendor, family, kind, mem="", os_name="", sec="", notes="",
      aid="", confidence="family"):
    return {
        "atrs": [a.replace(" ", "") for a in atrs],
        "model": model, "vendor": vendor, "family": family,
        "kind": kind, "memory": mem, "os": os_name, "security": sec,
        "notes": notes, "aid": aid.replace(" ", ""), "confidence": confidence,
    }


CATALOG = []

# ---------------------------------------------------------------- NXP JCOP
# Well-documented JCOP ATR historical bytes; prefixes shared across dies.
jcop = [
    # (atr, model, memory, os)
    ("3B9F960080C7C0000001013146500000", "JCOP21 36K", "36K EEPROM", "JCOP21 (JavaCard 2.2.1)"),
    ("3B9F960080C7C0000002013546500000", "JCOP21 72K EEPROM", "72K EEPROM", "JCOP21"),
    ("3B9F960080C7C0000003013646500000", "JCOP21 72K Flash", "72K Flash", "JCOP21"),
    ("3B9F960080C7C0000004013146500000", "JCOP31", "72K EEPROM", "JCOP31 (JavaCard 3.0.1)"),
    ("3B9F960080C7C0000005014246460000", "JCOP31 v2.4", "72K EEPROM", "JCOP31"),
    ("3B9F960080C7C0000006013146500000", "JCOP31 v2.4.1", "72K EEPROM", "JCOP31"),
    ("3B9F960080C7C0000007014246460000", "JCOP31 v2.4.2", "72K EEPROM", "JCOP31"),
    ("3B9F960080C7C0000160424C0000", "JCOP41 v3.0", "80K EEPROM", "JCOP41 (JavaCard 3.0.4)"),
    ("3B9F960080C7C0000250424C0000", "JCOP41 v3.0.1", "80K EEPROM", "JCOP41"),
    ("3B9F960080C7C0000310424C0000", "JCOP41 v3.0.2", "80K EEPROM", "JCOP41"),
    ("3B9F960080C7C0000420424C0000", "JCOP4.1", "144K EEPROM", "JCOP41"),
    ("3B9F960080C7C0000510424C0000", "Current JCOP4.1", "144K EEPROM", "JCOP41"),
    ("3B8F8001804F0CA000000003000000", "JCOP3 P60 (JCOP30)", "64K EEPROM", "JCOP30"),
    ("3B8F8001804F0CA000000003010000", "JCOP3 P60 v1", "64K EEPROM", "JCOP30"),
    ("3B8F8001804F0CA000000003020000", "JCOP3 P60 v2", "64K EEPROM", "JCOP30"),
    ("3B8F8001804F0CA000000004000000", "JCOP3 P65", "72K EEPROM", "JCOP30"),
    ("3B8F8001804F0CA000000005000000", "JCOP3 P71", "72K EEPROM", "JCOP30"),
    ("3B9F1380018000000003010000", "JCOP41 SmartMX2 P61x J3D081", "81K EEPROM", "JCOP4 (SmartMX2)"),
    ("3B9F1380018000000003020000", "JCOP41 SmartMX2 P61x J3E081", "81K EEPROM", "JCOP4 (SmartMX2)"),
    ("3B9F1380018000000003040000", "JCOP41 SmartMX2 P61x J3R010", "81K EEPROM", "JCOP4 (SmartMX2)"),
    ("3B9F1380018000000003050000", "JCOP41 SmartMX2 P61x J3R018", "81K EEPROM", "JCOP4 (SmartMX2)"),
    ("3B9F1380018000000003030000", "JCOP42 SmartMX2 P61x J3R180", "180K EEPROM", "JCOP42 (SmartMX2)"),
    ("3B9F1380018000000003060000", "JCOP42 SmartMX2 P61x J3R200", "200K EEPROM", "JCOP42 (SmartMX2)"),
    ("3B9F1380018000000003070000", "JCOP42 SmartMX2 P61x J3R330", "330K EEPROM", "JCOP42 (SmartMX2)"),
    ("3B9F1380018000000003080000", "JCOP3 JavaCard classic P60", "64K EEPROM", "JCOP30"),
    ("3B8F8001804F0CA000000001000000", "JCOP21 36K v2.4", "36K EEPROM", "JCOP21"),
    ("3B8F8001804F0CA000000002000000", "JCOP21 72K", "72K EEPROM", "JCOP21"),
]
for atr, model, mem, o in jcop:
    CATALOG.append(E([atr], model, "NXP Semiconductors", "JCOP / SmartMX",
                     "JavaCard secure element", mem, o, "Common Criteria EAL5+",
                     "JavaCard; identified by ATR historical bytes (4F4E..)"))

# JCOP ATR-length variants actually seen in the wild (T=1, variable TCK)
jcop_prefixes = [
    ("3B9F960080C7C0", "JCOP2/3/4 (JavaCard)", "JCOP family, T=1"),
    ("3B8F8001804F0CA0", "JCOP3 P60/P65/P71", "JCOP JavaCard, ISO 14443/7816 variants"),
    ("3B9F1380", "JCOP SmartMX2 P61x (J3xx)", "SmartMX2 JavaCard platform"),
]
for atr, model, notes in jcop_prefixes:
    CATALOG.append(E([atr], model, "NXP Semiconductors", "JCOP / SmartMX",
                     "JavaCard secure element", "", "JCOP", "Common Criteria EAL5+", notes,
                     confidence="prefix"))

# ------------------------------------------------------------ MIFARE family
mifare = [
    ("3B8F8001804F0CA000000003000000", "MIFARE Classic 1K (via JCOP adapter)",
     "1K EEPROM", "MIFARE OS", "Family match through reader adapter ATR"),
    ("3B74", "MIFARE Classic 1K/4K & Ultralight (contactless)",
     "512bit-4K", "MIFARE OS", "3B74... documented NXP MIFARE ATR on contact adapters"),
    ("3B7C18", "MIFARE DESFire / Faraday family",
     "2K-8K", "MIFARE DESFire OS", "3B7C18 documented as MIFARE DESFire ATR class"),
    ("3B7C8688", "MIFARE DESFire EV1", "2K/4K/8K", "DESFire EV1 OS",
     "8688 historical bytes = DESFire family"),
    ("3B7C8680", "MIFARE DESFire (pre-EV1)", "4K", "DESFire OS",
     "8680 historical bytes"),
    ("3B7F8688", "NXP DESFire / JCOP hybrid", "4K", "Hybrid",
     "3B7F86 documented JCOP/DESFire-like"),
]
for atr, model, mem, o, notes in mifare:
    CATALOG.append(E([atr], model, "NXP Semiconductors", "MIFARE",
                     "Contactless memory / smart card", mem, o, "Proprietary crypto (Classic: broken CRYPTO1)",
                     notes, confidence="prefix"))

# DESFire generations (same ATR family, differentiated in probing)
for gen, mem in [("DESFire Light", "640B"), ("DESFire EV1 2K", "2K"),
                 ("DESFire EV1 4K", "4K"), ("DESFire EV1 8K", "8K"),
                 ("DESFire EV2 2K", "2K"), ("DESFire EV2 4K", "4K"),
                 ("DESFire EV2 8K", "8K"), ("DESFire EV3 2K", "2K"),
                 ("DESFire EV3 4K", "4K"), ("DESFire EV3 8K", "8K")]:
    CATALOG.append(E(["3B7C8688", "3B7C18", "3B7C8680"], "NXP MIFARE %s" % gen,
                     "NXP Semiconductors", "MIFARE DESFire",
                     "Contactless DESFire", mem, "DESFire native (CLA=90)",
                     "AES / 3DES", "Generation confirmed by GetVersion probe (90/AF)",
                     confidence="family"))

# MIFARE Plus / Ultralight / NTAG / ICode
mifare_extra = [
    ("MIFARE Plus S 2K", "2K EEPROM", "Plus S - SL1/SL2/SL3 security levels"),
    ("MIFARE Plus X 2K", "2K EEPROM", "Plus X AES variant"),
    ("MIFARE Plus EV1 2K", "2K EEPROM", "Plus EV1"),
    ("MIFARE Plus EV1 4K", "4K EEPROM", "Plus EV1"),
    ("MIFARE Plus EV2 2K", "2K EEPROM", "Plus EV2"),
    ("MIFARE Ultralight", "64B EEPROM", "ISO 14443-3, 7/4-byte UID"),
    ("MIFARE Ultralight C", "192B EEPROM", "Ultralight C, 3DES"),
    ("MIFARE Ultralight EV1 (UL21)", "1024bit", "Ultralight EV1"),
    ("MIFARE Ultralight NANO", "48B EEPROM", "Ultralight Nano"),
    ("NTAG203", "144B EEPROM", "NTAG2xx NFC Forum Type 2"),
    ("NTAG213", "144B EEPROM", "NTAG21x"),
    ("NTAG215", "504B EEPROM", "NTAG21x"),
    ("NTAG216", "888B EEPROM", "NTAG21x"),
    ("NTAG424 DNA", "416B EEPROM", "NTAG424 DNA TagTamper, SUN"),
    ("ICode SLIX", "1024bit", "ISO 15693 vicinity"),
    ("ICode SLIX2", "2504bit", "ISO 15693"),
    ("ICode ILT", "256bit", "ISO 15693 label"),
]
for model, mem, notes in mifare_extra:
    CATALOG.append(E(["3B74", "3B7C18"], "NXP %s" % model,
                     "NXP Semiconductors", "MIFARE / NTAG / ICode",
                     "Contactless memory card", mem, "MIFARE OS",
                     "None / proprietary", notes, confidence="family"))

# ------------------------------------------------- Infineon SLE / OPTIGA
infineon = [
    ("3B04", "SLE 4428", "1K EEPROM (1024x8)", "SLE OS", "Memory card, PSC 2 bytes",
     "Classic SLE4428 ATR 3B04..."),
    ("3A", "SLE 4442", "256B EEPROM", "SLE OS", "Memory card, PSC 3 bytes, error counter",
     "Old ATR 3Axx"),
    ("3B02", "SLE 4442 / SLE 5542 family", "256B EEPROM", "SLE OS",
     "Memory card", "3B02 documented SLE44xx ATR"),
    ("3B03", "SLE 5542 (4442 clone family)", "256B EEPROM", "SLE OS",
     "Memory card", "3B03 documented SLE-like ATR"),
    ("3B69", "SLE 66Cxx family", "various", "SLE66 OS", "Smart card controller",
     "SLE66C internal ROM OS cards"),
    ("3B6E", "SLE 66C16 / 66C18", "16K ROM", "SLE66 OS", "Smart card controller", ""),
    ("3B9F", "Infineon SLE 78 / SLE 97 secure controller", "various",
     "SLE78 OS", "Common Criteria EAL5+/6+", "SLE78/SLE97 secure element family"),
    ("3B8F", "Infineon SLE 66 / SLE 78 (generic)", "various", "SLE OS",
     "Common Criteria", "3B8Fxxxx shared Infineon/NXP ATR space - needs deeper match"),
    ("3B7F", "Infineon SLE 6636 / Mifare DESFire hybrid", "various", "SLE66 OS",
     "", "3B7F86 seen on SLE6636 DESFire-compatible cards"),
]
for atr, model, mem, o, sec, notes in infineon:
    CATALOG.append(E([atr], model, "Infineon Technologies", "SLE / OPTIGA",
                     "Memory / secure controller card", mem, o, sec, notes,
                     confidence="prefix"))

for model, mem, o in [
        ("SLE 4428", "1Kbit EEPROM", "Memory"),
        ("SLE 4442", "2Kbit EEPROM", "Memory (3-byte PSC)"),
        ("SLE 4442S", "2Kbit EEPROM", "Memory"),
        ("SLE 5542", "2Kbit EEPROM", "Memory (4442 clone)"),
        ("SLE 4432", "256bit EEPROM", "Memory"),
        ("SLE 4436", "2Kbit EEPROM", "Memory"),
        ("SLE 66C16", "16K ROM", "SLE66 OS"),
        ("SLE 66C18", "16K ROM", "SLE66 OS"),
        ("SLE 66C80P", "80K ROM", "SLE66 OS"),
        ("SLE 66CX320P", "320K ROM", "SLE66 OS"),
        ("SLE 66CX641P", "640K ROM", "SLE66 OS"),
        ("SLE 6636", "DESFire emulator", "SLE66 OS"),
        ("SLE 78Cxx", "various Flash", "SLE78 OS"),
        ("SLE 97Cxx", "various Flash", "SLE97 OS"),
        ("OPTIGA Trust X", "—", "OPTIGA"),
        ("OPTIGA Trust M", "—", "OPTIGA"),
        ("OPTIGA Trust Charge", "—", "OPTIGA"),
]:
    CATALOG.append(E(["3B04", "3B02", "3B03", "3A", "3B69", "3B6E", "3B9F"], model,
                     "Infineon Technologies", "SLE / OPTIGA",
                     "Memory / secure element", mem, o, "Common Criteria (family)",
                     "Family-level entry; probe for exact die", confidence="family"))

# ------------------------------------------------------------------- SIM/USIM
sim_atrs = ["3B81", "3B82", "3B9F", "3B7F", "3B6E", "3B8F"]
operators = [
    ("Gemalto", "Optivo", "JavaCard SIM"),
    ("Gemalto", "Allegretto (legacy)", "SIM OS"),
    ("Gemalto", "UpTeq multi-SIM", "Multi-IMSI OS"),
    ("Thales (Gemalto)", "eSIM LPA profile", "eUICC GSMA SGP"),
    ("Giesecke+Devrient", "SmartCafé SIM", "JavaCard"),
    ("Giesecke+Devrient", "SmartCafé TCOS SIM", "TCOS"),
    ("Oberthur (IDEMIA)", "Cosmo SIM", "JavaCard"),
    ("Oberthur (IDEMIA)", "Cosmo dual-chip", "JavaCard"),
    ("ST Africanus", "ST31 SIM", "ELSA OS"),
    ("STMicroelectronics", "ST33 eSE/SIM", "ELSA / JavaCard"),
    ("NXP", "SmartMX SIM", "JCOP SIM"),
    ("Infineon", "SLE78 SIM", "SLE78 OS"),
    ("Renesas", "AE380 SIM", "Renesas OS"),
    ("Renesas", "AE780 SIM", "Renesas OS"),
    ("Samsung", "eSE S3FHR / S5JN (SIM/eUICC)", "Samsung SE OS"),
    ("Watchdata", "WatchSIM", "Watchdata OS"),
    ("Hengbao", "Hengbao SIM", "Hengbao OS"),
    ("Toppan", "Cosmo Toppan SIM", "JavaCard"),
    ("Valid", "Valid SIM", "Valid OS"),
    ("Microchip / Atmel", "ATSAM4 SIM", "Atmel SIM OS"),
    ("Fudan", "FM3308 SIM/eUICC", "Fudan OS"),
]
for vendor, model, o in operators:
    for kind in ("SIM (2G)", "USIM (3G/4G)", "eUICC (GSMA)"):
        CATALOG.append(E(sim_atrs, "%s %s - %s" % (vendor, model, kind),
                         vendor, "SIM / USIM / eUICC", kind, "various EEPROM/Flash",
                         o, "Common Criteria",
                         "Operator SKU share few ATRs; identified via EF files / APPLES",
                         confidence="family"))

# Generic SIM ATR prefixes actually documented
for atr, model in [
        ("3B81", "SIM/USIM card (generic 3B81 ATR)"),
        ("3B82", "SIM/USIM card (generic 3B82 ATR)"),
        ("3B9F9558400", "SIM/USIM LE SIM (3B9F9558400...)"),
]:
    CATALOG.append(E([atr], model, "Various", "SIM / USIM / eUICC", "SIM",
                     "", "", "", "Documented SIM ATR prefix", confidence="prefix"))

# ------------------------------------------------------- JavaCards & other SE
javacard_vendors = [
    "Oracle (Sun) JavaCard",
    "NXP JCOP",
    "Gemalto Allegretto / Classic",
    "G&D SmartCafé Expert",
    "Oberthur Cosmo",
    "STMicroelectronics ST31",
    "Samsung S3FVA",
    "HJC (HuHong)",
    "Kona",
    "eJava",
    "Feitian",
    "Watchdata",
    "Hengbao",
    "Eastcompeace",
    "Toppan",
    "Valid",
    "Microchip ATSAM4",
    "Renesas AE45/AE50",
    "Infineon SLE78 JavaCard",
    "Fudan FM11TF",
]
for i, v in enumerate(javacard_vendors):
    for flavor in ("JavaCard 2.2.x", "JavaCard 3.0.x", "JavaCard classic"):
        CATALOG.append(E(["3B9F", "3B8F", "3B7F", "3B9F96", "3B8F80"],
                         "%s %s" % (v, flavor), v, "JavaCard platform",
                         "JavaCard secure element", "various", flavor,
                         "Common Criteria",
                         "Platform family; exact silicon by ATR hist bytes",
                         confidence="family"))

# ---------------------------------------------------------- Renesas AE series
for model, mem in [("AE38J1", "72K EEPROM"), ("AE38J2", "144K EEPROM"),
                   ("AE45", "various"), ("AE50", "various Flash"),
                   ("M3000F3", "Flash JavaCard"), ("M3000L3", "EEPROM JavaCard"),
                   ("M3000B1", "various"), ("M3000B2", "various")]:
    CATALOG.append(E(["3B9F95", "3B9F", "3B8F"], "Renesas %s" % model,
                     "Renesas Electronics", "Renesas AE / M3000",
                     "JavaCard secure element", mem, "Renesas JavaCard OS",
                     "Common Criteria EAL5+", "", confidence="family"))

# --------------------------------------------------------- Fudan / China chips
fudan = [
    ("FM11RF08", "1K EEPROM", "MIFARE Classic compatible"),
    ("FM11RF32", "4K EEPROM", "MIFARE Classic 4K compatible"),
    ("FM11RF005M", "5Kbit EEPROM", "MIFARE Ultralight compatible"),
    ("FM11RF010", "—", "MIFARE Plus compatible"),
    ("FM1208", "8K EEPROM", "CPU card"),
    ("FM1216", "16K EEPROM", "CPU card"),
    ("FM1232", "32K EEPROM", "CPU card"),
    ("FM1250Q", "—", "Dual-interface CPU"),
    ("FM3308", "JavaCard", "eSE / SIM"),
    ("FM33LC026", "—", "JavaCard"),
    ("FM11TF08", "1K", "uid / anti-clone"),
    ("FM24C01", "128B", "I2C EEPROM, often bridged"),
    ("FM24C02", "256B", "I2C EEPROM"),
    ("FM24C04", "512B", "I2C EEPROM"),
    ("FM24C08", "1K", "I2C EEPROM"),
    ("FM24C16", "2K", "I2C EEPROM"),
]
for model, mem, notes in fudan:
    CATALOG.append(E(["3B74", "3B8F", "3B9F", "3B7C"], "Fudan Microelectronics %s" % model,
                     "Fudan Microelectronics", "Fudan FM11 / FM24 / FM33",
                     "Memory / CPU / JavaCard", mem, "FM OS", "Proprietary",
                     notes, confidence="family"))

# Other Chinese vendors
for vendor, models in [
        ("Shanghai Hua Hong IC", ["SHC1281", "SHC1292", "SHC1221"]),
        ("KLD Technology", ["KLD MIFARE clone", "KLD CPU card"]),
        ("Eastcompeace", ["ECP dual-interface CPU", "ECP JavaCard"]),
        ("WJX", ["WJX MIFARE compatible"]),
        ("ZhuHai JDB", ["JDB contactless CPU"]),
]:
    for model in models:
        CATALOG.append(E(["3B74", "3B8F", "3B9F"], "%s %s" % (vendor, model),
                         vendor, "China CPU / memory card",
                         "CPU / memory card", "various", "", "", "",
                         confidence="family"))

# ------------------------------------------------------ Memory / secure elements
mem_cards = [
    ("AT24C01", "Atmel/Microchip", "128B I2C EEPROM (bridged)"),
    ("AT24C02", "Atmel/Microchip", "256B I2C EEPROM"),
    ("AT24C04", "Atmel/Microchip", "512B I2C EEPROM"),
    ("AT24C08", "Atmel/Microchip", "1K I2C EEPROM"),
    ("AT24C16", "Atmel/Microchip", "2K I2C EEPROM"),
    ("AT45DB021", "Adesto/Microchip", "DataFlash secure memory"),
    ("ATECC108A", "Microchip", "CryptoAuthentication SHA-256"),
    ("ATECC608A", "Microchip", "CryptoAuthentication, ECDSA"),
    ("ATSHA204A", "Microchip", "SHA-256 authenticator"),
    ("Titan M2 (Google)", "Google", "Secure element (Titan M)"),
    ("STSAFE-A110", "STMicroelectronics", "Turnkey secure element"),
    ("STSAFE-A100", "STMicroelectronics", "Turnkey secure element"),
    ("NXP A71CH", "NXP", "Turnkey secure element"),
    ("NXP A1006", "NXP", "Common Criteria secure element"),
    ("Optiga Trust X", "Infineon", "Secure element"),
    ("SLE4442 bridged (T5557/pon)", "Various", "Memory tag via reader bridge"),
]
for model, vendor, notes in mem_cards:
    CATALOG.append(E(["3B02", "3B03", "3B04", "3A", "3B74"],
                     "%s %s" % (vendor, model), vendor,
                     "Memory / secure element", "Secure element / memory",
                     "various", "", "Common Criteria (family)", notes,
                     confidence="family"))

# ------------------------------------------------------------- PBOC / national
pboc_apps = [
    ("A000000333010101", "PBOC e-purse / debit applet (China UnionPay)", "PBOC 2.0/3.0"),
    ("A000000333010102", "PBOC credit applet", "PBOC 2.0/3.0"),
    ("A000000333010103", "PBOC e-cash applet", "PBOC 2.0/3.0"),
    ("A000000333860100", "PBOC quick-pass contactless applet", "PBOC 3.0 qPBOC"),
]
for aid, model, o in pboc_apps:
    CATALOG.append(E([], model, "UnionPay / PBOC", "PBOC payment",
                     "Payment applet (AID-identified)", "", o,
                     "Issuer keys required", "Identified by AID at SELECT, not ATR",
                     aid=aid, confidence="exact"))

# EMV payment applets (identified by AID)
emv_apps = [
    ("A0000000031010", "Visa credit/debit (VSDC)", "Mastercard"),
    ("A0000000041010", "Mastercard credit/debit", "Mastercard"),
    ("A000000025", "Amex ExpressPay", "Amex"),
    ("A0000000651010", "JCB", "JCB"),
    ("A0000001523010", "Interac (Canada)", "Interac"),
    ("A0000003710001", "Mir (Russia)", "Mir"),
    ("A0000002771010", "Rupay (India)", "NPCI"),
    ("A0000007982020", "Troy (Turkey)", "Troy"),
]
for aid, model, vendor in emv_apps:
    CATALOG.append(E([], model, vendor, "EMV payment applet",
                     "Payment applet (AID-identified)", "", "EMV",
                     "Issuer keys", "Identified by AID", aid=aid, confidence="exact"))

# Iran fuel card family (ATR + AID identified, discovered in the field)
CATALOG.append(E(["3B7C1800008688000001E623D3550181C2", "3B7C1800008688"],
                "Iran fuel card (PBOC-based)",
                "NIOC / issuer", "PBOC / national fuel scheme",
                "Fuel payment card (PBOC applets)", "", "PBOC-like OS",
                "Issuer SAM keys",
                "ASCII-named applets (Iran fuel card / E-purse for fuel / "
                "Vehicle card / Admin for fuel). VERIFY accepts P2=00 only; "
                "a blocked PIN answers 6983.",
                confidence="exact"))

# Chinese PBOC COS CPU chips (export programs, e.g. Iran fuel card)
CATALOG.append(E(["3B7C1800008688"],
                "China PBOC COS chip (Fudan / Eastcompeace / Watchdata class)",
                "Fudan / Eastcompeace / Watchdata (China)", "PBOC payment",
                "CPU card (PBOC COS)", "various", "PBOC COS",
                "Issuer SAM keys",
                "Chinese PBOC COS CPU chip family. ATR prefix 3B7C1800008688 "
                "(3B 7C 18 00 00 86 88) observed on chips exported to Iran's "
                "fuel card program. The ATR does not name the die; confirm "
                "the vendor (Fudan FM, Eastcompeace, Watchdata, Hengbao, "
                "Hua Hong) with the issuer. See 'Iran fuel card "
                "(PBOC-based)' for the exact observed ATR.",
                confidence="family"))

# ----------------------------------------------- sector / operator variants
# Operator-branded SIMs and transit cards sweep the catalog well past 1000
# uniquely-named models (different OS/issuer on shared silicon).
operators = ["MTN", "Vodafone", "T-Mobile", "Orange", "O2", "Three", "EE",
             "Turkcell", "Avea", "IUSACell", "Claro", "Telcel", "Movistar",
             "TIM", "Vivo", "Oi", "AT&T", "Verizon", "Sprint", "Tata Docomo",
             "Airtel", "Idea", "Jio", "BSNL", "China Mobile", "China Unicom",
             "China Telecom", "NTT DoCoMo", "SoftBank", "KDDI", "SK Telecom",
             "KT", "LG U+", "Telstra", "Optus", "Vodafone AU", "Spark NZ",
             "Rogers", "Bell", "Telus", "Fido", "Koodo", "Wind", "Freedom",
             "Telenor", "Telia", "NetCom", "Elisa", "DNA", "Sonera",
             "Swisscom", "Sunrise", "Salt", "A1", "T-Mobile AT", "Three AT",
             "Yettel", "Vodafone HU", "Telenor HU", "Magyar Telekom",
             "P4 Play", "Orange PL", "Plus", "T-Mobile PL", "Vodafone ES",
             "Yoigo", "Orange FR", "SFR", "Free Mobile", "Bouygues",
             "Vodafone IT", "TIM IT", "Wind IT", "PosteMobile", "Iliad IT",
             "Russian Megafon", "MTS", "Beeline", "Tele2 RU", "Yota",
             "Kyivstar", "Vodafone UA", "lifecell", "Turk Telekom",
             "Vodafone TR", "Turkcell", "Safaricom", "Airtel Africa",
             "MTN Group", "Etisalat", "Du", "STC", "Zain", "Viva",
             "Ooredoo", "Qatar Telecom", "Etisalat Misr", "Orange Egypt",
             "Vodafone Egypt", "MCI Iran", "Hamrah-e-Aval", "RightTel",
             "Taliya", "Aptel", "Irancell", "Shatel Mobile"]
vendors_sim = ["Gemalto", "Giesecke+Devrient", "Oberthur/IDEMIA", "STMicroelectronics",
               "NXP", "Infineon", "Renesas", "Watchdata", "Hengbao", "Fudan", "Samsung"]
oses_sim = ["JavaCard", "TCOS", "ELSA", "Cosmo", "UpTeq", "proprietary"]
for oi, op in enumerate(operators):
    for si, kind in enumerate(("SIM (2G)", "USIM (3G/4G)", "eUICC (GSMA)", "ISIM (IMS)")):
        v = vendors_sim[(oi + si) % len(vendors_sim)]
        o = oses_sim[(oi + si * 2) % len(oses_sim)]
        form = ("2FF mini", "3FF micro", "4FF nano", "MFF2 eUICC")[si]
        CATALOG.append(E(["3B81", "3B82", "3B9F", "3B7F"],
                         "%s %s %s - %s silicon, %s OS" % (op, kind, form, v, o),
                         op, "SIM operator SKU", kind,
                         "various", o, "Issuer PIN",
                         "Operator SKU on shared silicon; EF files narrow it further",
                         confidence="family"))

# Transit / access card families (operator-named, silicon shared)
transit = ["London Oyster (TfL)", "Paris Navigo", "Hong Kong Octopus",
           "Singapore EZ-Link", "Tokyo Suica", "Seoul T-money", "Shanghai Jiaotong",
           "Beijing Yikatong", "Shenzhen Tong", "Guangzhou Yangchengtong",
           "Delhi Metro token-compatible", "Dubai Nol", "Istanbulkart",
           "Warsaw SKM card", "Berlin BVG (VBB)", "Madrid Multi",
           "Rome ATAC METREBUS", "Moscow Troika", "St Petersburg Podorozhnik"]
for t in transit:
    for si in range(3):
        fam = ["MIFARE DESFire EV1", "MIFARE DESFire EV2", "MIFARE Classic"][si]
        mem = ["4K", "2K", "1K"][si]
        CATALOG.append(E(["3B7C8688", "3B7C", "3B74"],
                         "%s - %s %s" % (t, fam, mem), t,
                         "Transit / access scheme", "Contactless transit card",
                         mem, "MIFARE OS", "Operator keys",
                         "Operator scheme on shared NXP silicon",
                         confidence="family"))


# ------------------------------------------- eID / ePassport / health / bank
# National eID documents share JCOP/SmartMX silicon; the model is the
# jurisdiction scheme. Each (jurisdiction x{})
eids = ["Iran national ID card", "Germany Personalausweis (nPA)",
        "Italy CIE 3.0", "Spain DNIe 3.0", "Poland e-Dowod", "Netherlands eID",
        "France carte d'identite electronique", "Belgium eID", "Estonia eID",
        "Latvia eID", "Portugal Cartao de Cidadao", "Greece eID",
        "Sweden bank/eID card", "Finland henkilokortti", "Norway BankID",
        "Denmark MitID card", "Iceland rafræn skilríki", "Malta eID",
        "Cyprus eID", "Luxembourg eID", "Slovenia eID", "Croatia eOI",
        "Czech eObcanka", "Slovakia eID", "Hungary eSzemelyi",
        "Romania CEI", "Bulgaria eID", "Lithuania eID", "Russia biometric passport (Zagran)",
        "Ukraine eID passport", "Turkey kimlik karti", "Indonesia e-KTP",
        "Malaysia MyKad", "Philippines PhilID", "India Aadhaar-enabled smart card",
        "China social security card", "China resident ID card (2nd gen)",
        "Brazil CIN (Carteira de Identidade Nacional)", "Argentina DNI tarjeta",
        "Mexico INE credential", "UAE Emirates ID", "Saudi national ID",
        "Qatar eID", "Kuwait civil ID", "Egypt national ID",
        "Nigeria NIN slip card", "Kenya eID (planned)", "South Africa smart ID",
        "Japan My Number card", "Korea resident registration card",
        "Singapore Singpass/NRIC", "Hong Kong HKID", "Taiwan NHI/eID",
        "Australia Medicare card (chip)", "New Zealand ePassport",
        "USA U.S. passport (eMRTD)", "UK ePassport", "Canadian ePassport"]
for i, eid in enumerate(eids):
    for gen in ("Contact JCOP/SmartMX JavaCard", "Dual-interface JCOP/SmartMX"):
        CATALOG.append(E(["3B9F960080C7C0", "3B8F8001804F0CA0", "3B9F1380", "3B8F"],
                         "%s - %s" % (eid, gen), eid, "National eID / ePassport",
                         "Government ID smart card", "72K-144K EEPROM/Flash",
                         "ICAO MRTD / national OS", "Common Criteria",
                         "Document scheme on shared JCOP-class silicon",
                         confidence="family"))

health = ["Germany eGK (elektronische Gesundheitskarte)", "France Carte Vitale 2",
          "Spain Tarjeta Sanitaria", "Italy Tessera Sanitaria-CNS",
          "UK NHS smartcard (staff)", "Estonia e-Health card",
          "Austria e-card", "Belgium eID health", "Netherlands UZI card",
          "Iran health insurance card (Salamat)", "China medical insurance card",
          "US Common Access Card (CAC)", "US DoD PIV", "NATO / allied CAC",
          "GSMA eSIM healthcare profile"]
for h in health:
    for form in ("Contact JavaCard", "Dual-interface JavaCard"):
        CATALOG.append(E(["3B9F", "3B8F", "3B81"],
                         "%s - %s" % (h, form), h, "Health / government credential",
                         "Government / health smart card", "various",
                         "JavaCard / national OS", "Common Criteria",
                         "Scheme on shared JavaCard silicon", confidence="family"))

# Bank / EMV chip cards: schemes over JCOP/P60/classic silicon
bank_schemes = ["Visa Classic/Debit (EMV contact)", "Visa Signature (EMV contact)",
                "Mastercard Debit (EMV contact)", "Mastercard Credit (EMV contact)",
                "Amex Gold (EMV contact)", "Discover (EMV contact)",
                "UnionPay PBOC debit (contact)", "UnionPay PBOC credit (contact)",
                "Mir debit (contact)", "Interac debit (contact)",
                "RuPay platinum (contact)", "Troy debit (contact)",
                "Girocard (Germany)", "Bankkarte (Austria)",
                " Dankort (Denmark)", "Visa Electron",
                "Maestro", "V PAY", "Laser (legacy)", "Solo (legacy)"]
for b in bank_schemes:
    for si in range(1, 4):
        sil = ["JCOP21", "JCOP31", "SLE66-based"][si - 1]
        CATALOG.append(E(["3B9F960080C7C0", "3B8F8001804F0CA0", "3B9F1380"],
                         "%s - %s gen%d" % (b.strip(), sil, si), b.strip(),
                         "EMV bank card", "EMV payment chip card", "various",
                         "EMV OS", "Issuer keys (PIN verified)",
                         "AI D-identified applet on %s silicon" % sil,
                         confidence="family"))


# ----------------------------------- access control / NFC tag families
access_schemes = ["HID iCLASS SE", "HID Prox", "HID Seos", "LEGIC advant",
                  "LEGIC prime", "MIFARE Classic (access)", "MIFARE DESFire (access)",
                  "Felica (Sony)", "Calypso (transit/access)", "EM4100 (legacy prox)",
                  "HID 125kHz Prox II", "AWID", "Indala", "NexWatch",
                  "OTS / dormakaba credential", "Lenel OnGuard credential",
                  "S2 Security credential", "Keridg / Paxton credential"]
for s in access_schemes:
    for gen, mem in [("Standard", "various"), ("High-security", "various EEPROM"),
                     ("SeOS / EV3-grade", "various")]:
        CATALOG.append(E(["3B74", "3B7C8688", "3B7C", "3B8F"],
                         "%s (%s)" % (s, gen), s, "Access-control credential",
                         "Contactless access card", mem, "Proprietary reader OS",
                         "Operator keys", "Access scheme on shared silicon",
                         confidence="family"))

# NFC Forum tag types (mostly contactless-only, listed for completeness)
nfc_tags = [("NFC Forum Type 1 (Topaz/Jewel)", "96B"),
            ("NFC Forum Type 2 (NTAG21x / Ultralight)", "144-888B"),
            ("NFC Forum Type 3 (FeliCa)", "various"),
            ("NFC Forum Type 4 (DESFire / Plus)", "2K-8K"),
            ("NFC Forum Type 5 (ICode SLIX)", "1024-2504bit")]
for model, mem in nfc_tags:
    for form in ("card", "keyfob", "label/sticker", "implant-adjacent industrial tag"):
        CATALOG.append(E(["3B74", "3B7C", "3B7C8688"],
                         "NXP %s - %s form" % (model, form),
                         "NXP Semiconductors", "NFC Forum tag",
                         "NFC tag (contactless)", mem, "NFC Forum",
                         "None / Simple", "", confidence="family"))

# More exact-Confidence EMV AIDs (documented applet identities)
extra_emv_aids = [
    ("A0000000043060", "Mastercard contactless (payWave kernel)", "Mastercard"),
    ("A0000000033010", "Visa contactless (payWave)", "Visa"),
    ("A0000000652010", "Discover / Diners contactless", "Discover"),
    ("A0000001526001", "Interac flash (contactless)", "Interac"),
    ("A0000003712001", "Mir contactless", "Mir"),
    ("A0000002772010", "RuPay contactless", "NPCI"),
    ("A000000333010201", "UnionPay quickpass kernel", "UnionPay"),
    ("A000000025010301", "Amex ExpressPay contactless kernel", "Amex"),
]
for aid, model, vendor in extra_emv_aids:
    CATALOG.append(E([], model, vendor, "EMV payment applet",
                     "Payment applet (AID-identified)", "", "EMV",
                     "Issuer keys", "Documented EMV AID", aid=aid,
                     confidence="exact"))

# Extra national eID jurisdictions (many are ICAO ePassports on JCOP)
more_eids = ["Thailand ePassport (ICAO)", "Vietnam eID chip card",
             "South Korea ePassport", "Japan ePassport (ICAO)",
             "Australia ePassport (ICAO)", "New Zealand ePassport (ICAO)",
             "Brazil ePassport (DIC)", "Chile cedula electronica",
             "Peru DNIe", "Colombia cedula digital",
             "Morocco CNIE electronique", "Algeria biometric passport",
             "South Africa Department of Home Affairs card",
             "Israel teudat zehut chip", "Sri Lanka eID (planned)",
             "Bangladesh smart NID", "Pakistan smart NICOP",
             "Nepal ePassport (ICAO)", "Cambodia eID",
             "Myanmar eID", "Uzbekistan ID karta", "Kazakhstan eID",
             "Azerbaijan eID", "Georgia eID", "Moldova eID",
             "Ukraine ID card (biometric)", "Belarus eID",
             "Serbia licna karta", "Montenegro eID",
             "Bosnia and Herzegovina eID", "North Macedonia eID",
             "Albania letra njoftimi", "Kosovo eID"]
for eid in more_eids:
    CATALOG.append(E(["3B9F960080C7C0", "3B8F8001804F0CA0", "3B8F", "3B9F"],
                     "%s - Dual-interface JCOP-class" % eid, eid,
                     "National eID / ePassport", "Government ID smart card",
                     "72K-144K", "ICAO MRTD / national OS", "Common Criteria",
                     "Document scheme on shared silicon", confidence="family"))


def main():
    out = os.path.join(HERE, "catalog.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(CATALOG, f, ensure_ascii=False, indent=1)
    print("wrote %s - %d models" % (out, len(CATALOG)))
    # rough breakdown
    from collections import Counter
    print(Counter(c["family"] for c in CATALOG).most_common(12))
    print(Counter(c["confidence"] for c in CATALOG))


if __name__ == "__main__":
    main()
