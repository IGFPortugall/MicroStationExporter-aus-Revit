"""Validate a preparation package without Revit: python tools/validate_package.py PATH."""

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pyrevit", "DgnBridge.extension", "lib"))

from dgnbridge.package import validate_package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package")
    args = parser.parse_args()
    errors = validate_package(args.package)
    print(json.dumps({"package_valid": not errors, "errors": errors, "checks_dgn_compatibility": False}, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
