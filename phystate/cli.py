"""Command line: phystate verify --claim claim.json --sources sources.json [--config cfg.json] [--out result.json]"""

from __future__ import annotations

import argparse
import json
import os
import sys

from .config import load_config
from .pipeline import verify_from_specs
from .schema import Claim


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="phystate", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify", help="verify one claim against the listed evidence sources")
    v.add_argument("--claim", required=True, help="claim JSON file")
    v.add_argument("--sources", required=True, help='JSON file: {"sources": [adapter specs]}')
    v.add_argument("--config", help="optional config JSON (merged over defaults)")
    v.add_argument("--out", help="write the result JSON here (default: stdout)")
    args = ap.parse_args(argv)

    try:
        with open(args.claim) as fh:
            claim = Claim.from_dict(json.load(fh))
        with open(args.sources) as fh:
            specs = json.load(fh)["sources"]
        cfg = load_config(args.config)
        result = verify_from_specs(claim, specs, cfg, base_dir=os.path.dirname(os.path.abspath(args.sources)))
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    payload = json.dumps(result.to_dict(), indent=2)
    if args.out:
        with open(args.out, "w") as fh:
            fh.write(payload)
        print(f"{result.verdict.value}: wrote {args.out}")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
