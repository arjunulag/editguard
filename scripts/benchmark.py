"""Fault-injection benchmark.

For every page: apply a correct whole-word edit, then plant one known side
effect at a time. Each version goes to three checkers:

  output_only   page-level accessibility checks on the edited page alone
                (flags if the finished page has any issue)
  new_issues    the same checks, but only issues the page didn't already have
  editguard     the full before/after gate (text, links, images, headings,
                plus new issues), knowing the exact find/replace
  editguard_scope  the same gate, knowing only which blocks the edit was
                allowed to touch (the realistic case for an agent that
                rewrites sentences)

Each trial runs twice: on the exact HTML, and after a harmless "re-render"
(re-indented markup, new image cache tokens, an extra wrapper div), which is
what a real CMS does on save.
"""
import csv
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from editguard import Edit, apply_to_html, check_edit, page_issues, parse  # noqa: E402
from editguard.inject import FAULTS, inject, rerender  # noqa: E402

RAW = ROOT / "data" / "raw"
RES = ROOT / "results"
SEEDS = [0, 1, 2]
EDIT_CANDIDATES = [Edit("doctor", "health care provider"),
                   Edit("chemotherapy", "chemo"),
                   Edit("treatment", "therapy")]
CHECKERS = ["output_only", "new_issues", "editguard", "editguard_scope"]


def choose_edit(html: str):
    for e in EDIT_CANDIDATES:
        _, n = apply_to_html(html, e)
        if n:
            return e, n
    return None, 0


def run_checkers(before_html, before_codes, after_html, edit):
    after_issues = page_issues(parse(after_html))
    after_codes = Counter(i.code for i in after_issues)
    findings = check_edit(before_html, after_html, edit)
    scope_findings = check_edit(before_html, after_html, edit, mode="scope")
    return {
        "output_only": bool(after_issues),
        "new_issues": bool(after_codes - before_codes),
        "editguard": bool(findings),
        "editguard_scope": bool(scope_findings),
    }, findings


def main() -> int:
    pages = json.loads((RES / "pages.json").read_text())
    rows, examples = [], {}
    page_rows = []
    t0 = time.time()
    for m in pages:
        before = (RAW / m["file"]).read_text(encoding="utf-8")
        edit, n_repl = choose_edit(before)
        before_issues = page_issues(parse(before))
        before_codes = Counter(i.code for i in before_issues)
        page_rows.append({"url": m["url"], "edit": f"{edit.find} -> {edit.replace}" if edit else None,
                          "replacements": n_repl, "existing_issues": len(before_issues),
                          "existing_issue_types": dict(before_codes)})
        if edit is None:
            print(f"no edit applies: {m['url']}")
            continue
        clean, _ = apply_to_html(before, edit)
        for seed in SEEDS:
            variants = [("none", clean, "")]
            for fault in FAULTS:
                res = inject(clean, fault, edit, seed)
                if res is None:
                    rows.append({"url": m["url"], "seed": seed, "fault": fault,
                                 "condition": "exact", "applicable": False})
                    rows.append({"url": m["url"], "seed": seed, "fault": fault,
                                 "condition": "rerendered", "applicable": False})
                    continue
                variants.append((fault, res[0], res[1]))
            for fault, html, desc in variants:
                for cond in ("exact", "rerendered"):
                    after = html if cond == "exact" else rerender(html, seed)
                    flags, findings = run_checkers(before, before_codes, after, edit)
                    rows.append({"url": m["url"], "seed": seed, "fault": fault, "condition": cond,
                                 "applicable": True, **flags, "n_findings": len(findings)})
                    key = (fault, cond)
                    if fault != "none" and cond == "exact" and key not in examples and findings:
                        examples[key] = {"fault": fault, "url": m["url"], "injected": desc,
                                         "editguard_said": [str(f) for f in findings[:4]],
                                         "output_only_flagged": flags["output_only"]}
                    if (fault != "none" and cond == "exact" and not flags["editguard_scope"]
                            and ("scope_miss", fault) not in examples):
                        examples[("scope_miss", fault)] = {
                            "fault": fault, "kind": "scope_miss", "url": m["url"], "injected": desc}
                    if fault == "none" and findings:
                        examples.setdefault(("false_alarm", cond, m["url"]), {
                            "fault": "none", "condition": cond, "url": m["url"],
                            "editguard_said": [str(f) for f in findings[:4]]})
        print(f"{len(page_rows):>3}/{len(pages)} {m['url'].split('cancer.gov')[1]}  ({time.time()-t0:.0f}s)")

    RES.mkdir(exist_ok=True)
    with open(RES / "trials.csv", "w", newline="") as f:
        cols = ["url", "seed", "fault", "condition", "applicable", *CHECKERS, "n_findings"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    # Summaries
    summary = {"pages": len(page_rows),
               "pages_with_edit": sum(1 for p in page_rows if p["edit"]),
               "pages_with_existing_issues": sum(1 for p in page_rows if p["existing_issues"]),
               "existing_issue_types": dict(sum((Counter(p["existing_issue_types"]) for p in page_rows), Counter())),
               "edits_used": dict(Counter(p["edit"] for p in page_rows)),
               "seeds": SEEDS, "conditions": {}}
    for cond in ("exact", "rerendered"):
        by_fault = defaultdict(lambda: {"trials": 0, "not_applicable": 0, **{c: 0 for c in CHECKERS}})
        for r in rows:
            if r["condition"] != cond:
                continue
            b = by_fault[r["fault"]]
            if not r["applicable"]:
                b["not_applicable"] += 1
                continue
            b["trials"] += 1
            for c in CHECKERS:
                b[c] += int(r[c])
        faults = {k: v for k, v in by_fault.items() if k != "none"}
        total = sum(v["trials"] for v in faults.values())
        summary["conditions"][cond] = {
            "clean_edits": by_fault["none"],
            "faults": dict(sorted(faults.items())),
            "all_faults": {"trials": total,
                           **{c: sum(v[c] for v in faults.values()) for c in CHECKERS}},
        }
    (RES / "summary.json").write_text(json.dumps(summary, indent=1))
    (RES / "pages_detail.json").write_text(json.dumps(page_rows, indent=1))
    (RES / "examples.json").write_text(json.dumps(list(examples.values()), indent=1))
    print(json.dumps(summary["conditions"]["exact"]["all_faults"]),
          json.dumps(summary["conditions"]["exact"]["clean_edits"]))
    print(json.dumps(summary["conditions"]["rerendered"]["all_faults"]),
          json.dumps(summary["conditions"]["rerendered"]["clean_edits"]))
    print(f"done in {time.time()-t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
