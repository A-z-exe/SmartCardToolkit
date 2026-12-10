# -*- coding: utf-8 -*-
"""carddb - SmartCart card identification library.

Public API:
    load()                       -> Catalog (built-in JSON)
    identify(atr_hex, aids=[])   -> list[Match] best-first
    search(text)                 -> list[CardEntry]
    families()                   -> list[str]
    stats()                      -> dict(counts)
    load_collections()           -> list[dict] curated international sets
    collection_entries(key)      -> list[CardEntry] by collection id/name

A ``Match`` is a catalog entry plus 'score' (0-100) and 'confidence'
(exact / family / prefix / none). Password/PIN is never required to *list*
a card; reading protected data is a separate, card-owner operation.
"""
import json
import os
import re

_HERE = os.path.dirname(os.path.abspath(__file__))
_CATALOG_PATH = os.path.join(_HERE, "catalog.json")


def _norm(s):
    return re.sub(r"[^0-9A-F]", "", (s or "").upper())


class CardEntry(dict):
    """catalog.json row."""
    @property
    def model(self):
        return self.get("model", "")

    @property
    def vendor(self):
        return self.get("vendor", "")

    @property
    def family(self):
        return self.get("family", "")


class Match:
    def __init__(self, entry, score, evidence):
        self.entry = entry
        self.score = score
        self.evidence = evidence

    @property
    def model(self):
        return self.entry.model

    @property
    def vendor(self):
        return self.entry.vendor

    @property
    def family(self):
        return self.entry.family

    def __repr__(self):
        return "<Match %d%% %s (%s) %r>" % (
            self.score, self.family, self.entry.get("confidence", ""),
            self.model)


class Catalog:
    def __init__(self, entries):
        self.entries = [CardEntry(e) for e in entries]
        # pre-index normalized ATRs/AIDs
        for e in self.entries:
            e["_atrs"] = [_norm(a) for a in e.get("atrs", [])]
            e["_aid"] = _norm(e.get("aid", ""))

    def __len__(self):
        return len(self.entries)

    def stats(self):
        from collections import Counter
        fam = Counter(e.family for e in self.entries)
        conf = Counter(e.get("confidence", "") for e in self.entries)
        return {"total": len(self.entries), "families": dict(fam),
                "confidence": dict(conf)}

    def families(self):
        return sorted({e.family for e in self.entries})

    def identify(self, atr_hex, aids=(), uids=()):
        """score catalog entries against ATR + discovered AIDs (+UIDs).

        Scoring:
          * AID exact match  -> high score (AID is the applet identity)
          * full ATR exact   -> high score
          * ATR prefix (longer = better) -> scaled
          * historical bytes present in ATR -> bonus
        """
        atr = _norm(atr_hex)
        aid_set = {_norm(a) for a in aids if a}
        out = []
        for e in self.entries:
            score, ev = 0, []
            aid = e["_aid"]
            if aid and aid in aid_set:
                score += 70
                ev.append("AID %s exact match" % aid)
            best_pref = 0
            for pat in e["_atrs"]:
                if not pat:
                    continue
                if atr and pat and atr == pat:
                    best_pref = max(best_pref, len(pat) * 4)
                    ev.append("ATR exact match (%d bytes)" % (len(pat) // 2))
                elif atr and pat and atr.startswith(pat):
                    best_pref = max(best_pref, len(pat) * 3)
                    ev.append("ATR prefix match %s... (%d hex)" % (pat[:8], len(pat)))
                elif atr and pat and pat in atr:
                    best_pref = max(best_pref, 20)
                    ev.append("ATR contains %s" % pat[:8])
            score += best_pref
            if not ev:
                continue
            score = min(score, 100)
            out.append(Match(e, score, "; ".join(sorted(set(ev)))))
        out.sort(key=lambda m: -m.score)
        return out[:10]

    def search(self, text, limit=50):
        """free-text search over model/vendor/family/notes/os."""
        if not text:
            return []
        t = text.lower()
        hits = []
        for e in self.entries:
            blob = " ".join([e.model, e.vendor, e.family, e.get("os", ""),
                             e.get("notes", ""), e.get("kind", "")]).lower()
            if t in blob:
                hits.append(e)
        return hits[:limit]


_CATALOG = None


def load(path=None):
    global _CATALOG
    if _CATALOG is not None and path is None:
        return _CATALOG
    p = path or _CATALOG_PATH
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    _CATALOG = Catalog(data)
    return _CATALOG


def identify(atr_hex, aids=(), uids=()):
    return load().identify(atr_hex, aids=aids, uids=uids)


def search(text, limit=50):
    return load().search(text, limit=limit)


def families():
    return load().families()


def stats():
    return load().stats()


_COLLECTIONS_PATH = os.path.join(_HERE, "collections.json")
_COLLECTIONS = None


def load_collections():
    """Curated international collections (collections.json), cached."""
    global _COLLECTIONS
    if _COLLECTIONS is None:
        try:
            with open(_COLLECTIONS_PATH, encoding="utf-8") as f:
                _COLLECTIONS = json.load(f)
        except Exception:
            _COLLECTIONS = []
    return _COLLECTIONS


def collection_names():
    """['(all catalog)', <collection name>, ...] for UI dropdowns."""
    return ["(all catalog)"] + [c.get("name", c.get("id", "?"))
                                for c in load_collections()]


def collection_entries(key):
    """Entries of a curated collection, looked up by id or name.

    An entry belongs to a collection when its family or kind is listed in
    the collection's 'match' rules (case-insensitive). Raises KeyError for
    an unknown collection key."""
    k = str(key).strip().lower()
    cat = load()
    for c in load_collections():
        if k in (c.get("id", "").lower(), c.get("name", "").lower()):
            m = c.get("match", {})
            fams = {f.lower() for f in m.get("families", [])}
            kinds = {x.lower() for x in m.get("kinds", [])}
            out = [e for e in cat.entries
                   if (fams and e.family.lower() in fams)
                   or (kinds and e.get("kind", "").lower() in kinds)]
            return out
    raise KeyError(key)
