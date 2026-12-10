"""Why does scope mode miss deleted negations more than changed numbers?
Count how often paragraphs with "not" (or a digit) also contain the edited
word, compared with all paragraphs. Writes results/scope_analysis.json."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bs4 import BeautifulSoup  # noqa: E402

from editguard.inject import DIGIT_RE, NOT_RE, _content  # noqa: E402
from scripts.benchmark import choose_edit  # noqa: E402

RES = ROOT / "results"


def main():
    pages = json.loads((RES / "pages.json").read_text())
    faults = json.loads((RES / "summary.json").read_text())["conditions"]["exact"]["faults"]
    groups = {"all": [0, 0], "with_not": [0, 0], "with_digit": [0, 0]}
    for m in pages:
        html = (ROOT / "data" / "raw" / m["file"]).read_text(encoding="utf-8")
        edit, _ = choose_edit(html)
        if edit is None:
            continue
        root = BeautifulSoup(html, "html.parser").find("article")
        for el in _content(root, "p") + _content(root, "li"):
            if el.find(["p", "li"]):
                continue
            text = el.get_text(" ")
            in_scope = int(bool(edit.count(text)))
            for key, hit in (("all", True), ("with_not", NOT_RE.search(text)),
                             ("with_digit", DIGIT_RE.search(text))):
                if hit:
                    groups[key][0] += 1
                    groups[key][1] += in_scope
    out = {
        "paragraphs": {k: {"total": n, "mention_edited_word": i, "share": round(i / n, 3)}
                       for k, (n, i) in groups.items()},
        "scope_missed": {f: {"missed": faults[f]["trials"] - faults[f]["editguard_scope"],
                             "trials": faults[f]["trials"]}
                         for f in ("drop_negation", "change_number")},
    }
    (RES / "scope_analysis.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
