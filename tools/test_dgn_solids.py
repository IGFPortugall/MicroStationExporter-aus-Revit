"""Build and inspect experimental native DGN V7 solids, without Revit changes."""

import argparse
import json
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pyrevit" / "DgnBridge.extension" / "lib"))
from dgnbridge.dgn_solid_study import run_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--package")
    parser.add_argument("--ifc")
    parser.add_argument("--mapping")
    parser.add_argument("--result")
    args = parser.parse_args()
    try:
        report = run_study(args.output, ROOT/"assets"/"seed_v7_3d.dgn", args.package, args.ifc, args.mapping)
        status = dict(success=True, status=report["status"], customer_delivery_ready=False,
                      controls=report["controls"]["native_solids"],
                      source_elements=report.get("source", {}).get("exported_elements", 0))
        if args.result:
            Path(args.result).write_text(json.dumps(status), encoding="utf-8")
        print(json.dumps(status))
    except Exception as exc:
        if args.result:
            Path(args.result).write_text(json.dumps(dict(success=False,message=str(exc),traceback=traceback.format_exc())),encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
