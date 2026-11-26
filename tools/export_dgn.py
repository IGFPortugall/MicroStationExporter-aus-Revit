"""Standalone, licensed-SDK-free DGN export from a validated preparation package."""

import argparse
import json
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pyrevit" / "DgnBridge.extension" / "lib"))

from dgnbridge.cadkit_export import export_dgn


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--seed", default=str(ROOT / "assets" / "seed3d.dgn"))
    parser.add_argument("--result")
    args = parser.parse_args()
    try:
        report = export_dgn(args.package, args.output, args.seed)
    except Exception as exc:
        if args.result:
            Path(args.result).write_text(json.dumps(dict(success=False, message=str(exc), traceback=traceback.format_exc()), ensure_ascii=True), encoding="utf-8")
        raise
    if args.result:
        Path(args.result).write_text(json.dumps(dict(success=True), ensure_ascii=True), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "bytes", "counts", "elapsed_seconds")}, ensure_ascii=True))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
