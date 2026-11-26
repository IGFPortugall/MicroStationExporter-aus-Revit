"""Inspect DGN types and opaque body candidates without asserting solid validity."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'pyrevit'/'DgnBridge.extension'/'lib'))
from dgnbridge.dgn_inventory import inspect_structure


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dgn')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    report = inspect_structure(args.dgn)
    with Path(args.output).open('x', encoding='utf-8') as output:
        json.dump(report, output, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps(dict(file=report['file'], models=report['models'],
                          native_brep_semantics_verified=False), indent=2))
