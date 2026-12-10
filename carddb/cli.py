# -*- coding: utf-8 -*-
"""carddb CLI: query the 1000+ card model catalog.

Usage:
    python -m carddb identify "3B9F960080C7C0000001013146500000" [--aids A000000333010101]
    python -m carddb search "DESFire" [--limit 10]
    python -m carddb stats
    python -m carddb families
"""
import argparse
import sys


def main(argv=None):
    import carddb
    ap = argparse.ArgumentParser(prog="carddb",
                                 description="Smart-card catalog CLI")
    sub = ap.add_subparsers(dest="cmd")

    p_id = sub.add_parser("identify", help="best catalog matches for an ATR (+AIDs)")
    p_id.add_argument("atr", help="ATR hex, spaces optional")
    p_id.add_argument("--aids", default="", help="comma-separated discovered AIDs")
    p_id.add_argument("--top", type=int, default=5)

    p_search = sub.add_parser("search", help="search catalog text")
    p_search.add_argument("text")
    p_search.add_argument("--limit", type=int, default=10)

    sub.add_parser("stats", help="catalog statistics")
    sub.add_parser("families", help="list all families")
    sub.add_parser("collections", help="list curated international collections")

    a = ap.parse_args(argv)
    if a.cmd == "identify":
        aids = [s for s in (a.aids or "").split(",") if s.strip()]
        matches = carddb.identify(a.atr, aids=aids)[:a.top]
        if not matches:
            print("no catalog match found")
            return 1
        for m in matches:
            e = m.entry
            print("%3d%%  %-24s %s" % (m.score, e.get("family", "?"), e.get("model", "?")))
            print("       evidence: %s" % m.evidence)
        return 0
    if a.cmd == "search":
        hits = carddb.search(a.text, limit=a.limit)
        for h in hits:
            print("%-24s %s" % (h.family, h.model))
        print("(%d results)" % len(hits))
        return 0
    if a.cmd == "stats":
        s = carddb.stats()
        print("total models: %d" % s["total"])
        print("families:     %d" % len(s["families"]))
        print("confidence:   %s" % s["confidence"])
        return 0
    if a.cmd == "families":
        for f in carddb.families():
            print(f)
        return 0
    if a.cmd == "collections":
        for c in carddb.load_collections():
            n = len(carddb.collection_entries(c["id"]))
            print("%-20s %5d  %s" % (c["id"], n, c.get("name", "")))
            if c.get("description"):
                print("                 %s" % c["description"])
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
