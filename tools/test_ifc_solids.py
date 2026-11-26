"""Check IFC solids and their Revit metadata, then probe the installed DGN writer."""

import argparse
import json
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pyrevit" / "DgnBridge.extension" / "lib"))
from dgnbridge.ifc_test import run_ifc_test


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True)
    parser.add_argument("--ifc", required=True)
    parser.add_argument("--mapping", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--result")
    args = parser.parse_args()
    try:
        report = run_ifc_test(args.package, args.ifc, args.mapping, args.output, ROOT / "assets" / "seed3d.dgn")
    except Exception as exc:
        if args.result:
            Path(args.result).write_text(json.dumps(dict(success=False, message=str(exc), traceback=traceback.format_exc())), encoding="utf-8")
        raise
    if args.result:
        Path(args.result).write_text(json.dumps(dict(success=True)), encoding="utf-8")
    print(json.dumps(dict(geometry_passed=report["geometry_passed"], metadata=report["metadata"], dgn=report["dgn"]), ensure_ascii=True))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
