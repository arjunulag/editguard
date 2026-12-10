"""Command line: python -m editguard BEFORE.html AFTER.html --find X --replace Y"""
import argparse
import sys
from pathlib import Path

from .edit import Edit
from .gate import check_edit


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="editguard", description=__doc__)
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("--find", required=True, help="word or phrase the edit replaced")
    ap.add_argument("--replace", required=True, help="what it was replaced with")
    args = ap.parse_args(argv)

    before = Path(args.before).read_text(encoding="utf-8")
    after = Path(args.after).read_text(encoding="utf-8")
    findings = check_edit(before, after, Edit(args.find, args.replace))
    if not findings:
        print("OK: only the intended edit changed.")
        return 0
    print(f"{len(findings)} unexpected change(s):")
    for f in findings:
        print("  " + str(f))
    return 1


if __name__ == "__main__":
    sys.exit(main())
