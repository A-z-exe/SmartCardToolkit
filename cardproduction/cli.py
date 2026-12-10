# -*- coding: utf-8 -*-
"""CLI for cardproduction.

Usage:
    python -m cardproduction new      --out spec.json [--template emv_bank_card]
    python -m cardproduction validate --in spec.json
    python -m cardproduction generate --in spec.json --out spec.md [--format md|html|json]
"""
import argparse
import json
import sys


def _load_spec(args):
    import cardproduction
    with open(args.in_file, encoding="utf-8") as f:
        return cardproduction.ProductionSpec.from_dict(json.load(f))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cardproduction",
                                 description="Smart-card production spec sheets")
    sub = ap.add_subparsers(dest="cmd")

    p_new = sub.add_parser("new", help="create a spec skeleton or copy a template")
    p_new.add_argument("--out", required=True, help="output JSON file")
    p_new.add_argument("--template", choices=sorted(cardproduction_templates()),
                       default=None, help="start from a ready-made sample")

    p_val = sub.add_parser("validate", help="check a spec file for quoting issues")
    p_val.add_argument("--in", dest="in_file", required=True)

    p_gen = sub.add_parser("generate", help="render a spec to md/html/json")
    p_gen.add_argument("--in", dest="in_file", required=True)
    p_gen.add_argument("--out", required=True)
    p_gen.add_argument("--format", choices=["md", "html", "json"], default=None,
                       help="default: from the .out extension")

    a = ap.parse_args(argv)
    if a.cmd is None:
        ap.print_help()
        return 2

    if a.cmd == "new":
        import cardproduction
        spec = cardproduction.sample_spec(a.template) if a.template \
            else cardproduction.new_spec("Untitled project", customer="")
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(spec.to_json())
        print("wrote %s" % a.out)
        return 0

    if a.cmd == "validate":
        import cardproduction
        spec = _load_spec(a)
        issues = cardproduction.validate(spec)
        if issues:
            for i in issues:
                print("ISSUE: %s" % i)
            return 1
        print("spec is valid: %s" % a.in_file)
        return 0

    if a.cmd == "generate":
        import cardproduction
        spec = _load_spec(a)
        fmt = a.format
        if fmt is None:
            fmt = "html" if a.out.lower().endswith((".html", ".htm")) else "md"
        text = {"md": cardproduction.to_markdown,
                "html": cardproduction.to_html,
                "json": (lambda s: s.to_json())}[fmt](spec)
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
        print("wrote %s (%s)" % (a.out, fmt))
        return 0


def cardproduction_templates():
    import cardproduction
    return sorted(cardproduction.samples().keys())


if __name__ == "__main__":
    sys.exit(main())
