"""Offline, read-only TRIZ helper. Run python triz/lookup.py -h for commands."""
import argparse
import json
from pathlib import Path
import sys

def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    data = json.loads(Path(__file__).with_name("triz_knowledge_pack.json").read_text(encoding="utf-8-sig"))
    cli = argparse.ArgumentParser(description="Look up the supplied TRIZ knowledge pack without network access.")
    sub = cli.add_subparsers(dest="cmd", required=True)
    sub.add_parser("params")
    sub.add_parser("separations")
    sub.add_parser("sources")
    pair = sub.add_parser("matrix", help="Row = improving. Column = worsening. No silent reversal.")
    for key in ("improving", "worsening"):
        pair.add_argument(key, type=int, choices=range(1,40), metavar="1..39")
    sub.add_parser("principle").add_argument("number", type=int, choices=range(1,41), metavar="1..40")
    for kind in ("effects", "cases"):
        sub.add_parser(kind).add_argument("keyword", nargs="?", default="")
    q = cli.parse_args()
    if q.cmd == "params":
        result = list(data["parameters"].values())
    elif q.cmd == "matrix":
        a, b = str(q.improving), str(q.worsening)
        picks = data["matrix"].get(a, {}).get(b, [])
        result = {"improving":data["parameters"][a], "worsening":data["parameters"][b],
                  "cell":picks, "principles":[{k:data["principles"][str(i)][k] for k in ("id","zh","en")} for i in picks]}
    elif q.cmd == "principle":
        result = data["principles"][str(q.number)]
    elif q.cmd == "separations":
        result = data["physical_contradiction_separations"]
    elif q.cmd == "sources":
        result = data["sources"]
    else:
        result = [row for row in data[q.cmd] if q.keyword.casefold() in json.dumps(row,ensure_ascii=False).casefold()]
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
