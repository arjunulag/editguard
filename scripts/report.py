"""Build site/index.html from results/. Every number on the page comes from
results/summary.json, results/examples.json and results/pages.json."""
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
SITE = ROOT / "site"

FAULT_LABELS = {
    "drop_alt": "Image alt text removed",
    "vague_link_text": "Link text changed to \"click here\"",
    "demote_heading": "Heading moved down a level",
    "break_link": "Link target changed",
    "unwrap_link": "Link removed (text kept)",
    "drop_negation": "The word \"not\" deleted",
    "change_number": "A digit changed",
    "drop_paragraph": "Paragraph deleted",
    "drop_list_item": "List item deleted",
    "duplicate_paragraph": "Paragraph duplicated",
    "miss_edit": "One occurrence left unedited",
}
SERIES = [  # (key, label, css var)
    ("new_issues", "Page-only QA", "--series-1"),
    ("editguard", "editguard, exact", "--series-2"),
    ("editguard_scope", "editguard, scope", "--series-3"),
]
CHECKER_LABELS = {"output_only": "Page-only QA (any issue)", "new_issues": "Page-only QA (new issues)",
                  "editguard": "editguard, exact", "editguard_scope": "editguard, scope"}


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


def esc(s):
    return html.escape(str(s))


def main():
    s = json.loads((RES / "summary.json").read_text())
    ex = json.loads((RES / "examples.json").read_text())
    pages = json.loads((RES / "pages.json").read_text())
    sa = json.loads((RES / "scope_analysis.json").read_text())
    para = sa["paragraphs"]
    neg = sa["scope_missed"]["drop_negation"]
    fetched = sorted({p["fetched"] for p in pages})
    exact = s["conditions"]["exact"]
    rer = s["conditions"]["rerendered"]
    allf, clean = exact["all_faults"], exact["clean_edits"]
    rall, rclean = rer["all_faults"], rer["clean_edits"]
    faults = exact["faults"]
    order = sorted(faults, key=lambda f: (-faults[f]["new_issues"] / faults[f]["trials"],
                                          -faults[f]["editguard_scope"] / faults[f]["trials"]))

    # dot plot rows
    rows_svg = []
    row_h, left, width = 34, 250, 420
    for i, f in enumerate(order):
        v = faults[f]
        y = 20 + i * row_h
        rows_svg.append(f'<text x="{left - 12}" y="{y + 5}" text-anchor="end" class="lbl">{esc(FAULT_LABELS[f])}</text>')
        rows_svg.append(f'<line x1="{left}" x2="{left + width}" y1="{y}" y2="{y}" class="track"/>')
        offsets = {"new_issues": -6, "editguard": 0, "editguard_scope": 6}
        for key, label, var in SERIES:
            r = v[key] / v["trials"]
            cx = left + r * width
            tip = f"{FAULT_LABELS[f]}: {label} caught {v[key]} of {v['trials']} ({pct(v[key], v['trials'])})"
            rows_svg.append(
                f'<g class="pt" tabindex="0" aria-label="{esc(tip)}"><title>{esc(tip)}</title>'
                f'<circle cx="{cx:.1f}" cy="{y + offsets[key]}" r="12" fill="transparent"/>'
                f'<circle cx="{cx:.1f}" cy="{y + offsets[key]}" r="5" style="fill:var({var})" class="dot"/></g>')
    h = 20 + len(order) * row_h + 24
    axis = "".join(f'<line x1="{left + t * width}" x2="{left + t * width}" y1="6" y2="{h - 26}" class="grid"/>'
                   f'<text x="{left + t * width}" y="{h - 8}" text-anchor="middle" class="tick">{int(t * 100)}%</text>'
                   for t in (0, 0.25, 0.5, 0.75, 1))
    svg = (f'<svg viewBox="0 0 {left + width + 30} {h}" role="img" '
           f'aria-label="Share of planted faults caught, by fault type and checker">{axis}{"".join(rows_svg)}</svg>')
    legend = "".join(f'<span class="key"><i style="background:var({var})"></i>{esc(label)}</span>'
                     for _, label, var in SERIES)

    # table
    def table(cond_name, cond):
        head = "".join(f"<th>{esc(CHECKER_LABELS[c])}</th>" for c in CHECKER_LABELS)
        body = []
        for f in order:
            v = cond["faults"][f]
            cells = "".join(f"<td>{v[c]}/{v['trials']} ({pct(v[c], v['trials'])})</td>" for c in CHECKER_LABELS)
            body.append(f"<tr><th scope=row>{esc(FAULT_LABELS[f])}</th>{cells}</tr>")
        a = cond["all_faults"]
        cells = "".join(f"<td><b>{a[c]}/{a['trials']} ({pct(a[c], a['trials'])})</b></td>" for c in CHECKER_LABELS)
        body.append(f"<tr class=tot><th scope=row>All faults</th>{cells}</tr>")
        c = cond["clean_edits"]
        cells = "".join(f"<td>{c[k]}/{c['trials']}</td>" for k in CHECKER_LABELS)
        body.append(f"<tr class=clean><th scope=row>False alarms on clean edits</th>{cells}</tr>")
        return (f"<h3>{cond_name}</h3><div class=tw><table><thead><tr><th>Planted fault</th>{head}</tr></thead>"
                f"<tbody>{''.join(body)}</tbody></table></div>")

    caught = [e for e in ex if e.get("editguard_said")and e["fault"] != "none"]
    caught.sort(key=lambda e: order.index(e["fault"]))
    pick = [e for e in caught if e["fault"] in ("drop_negation", "unwrap_link", "miss_edit", "change_number")]
    ex_html = "".join(
        f'<div class=ex><div class=exh>{esc(FAULT_LABELS[e["fault"]])} '
        f'<a href="{esc(e["url"])}">{esc(e["url"].split("cancer.gov")[1])}</a></div>'
        f'<div><b>Planted:</b> {esc(e["injected"])}</div>'
        f'<div><b>Page-only QA:</b> {"flagged" if e["output_only_flagged"] else "passed it"}</div>'
        f'<div><b>editguard:</b><pre>{esc(chr(10).join(e["editguard_said"]))}</pre></div></div>'
        for e in pick)

    text_faults = ["drop_negation", "change_number", "duplicate_paragraph", "drop_paragraph", "drop_list_item"]
    tf_trials = sum(faults[f]["trials"] for f in text_faults)
    tf_scope = sum(faults[f]["editguard_scope"] for f in text_faults)
    tf_page = sum(faults[f]["new_issues"] for f in text_faults)

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>editguard: did the edit change only what it was meant to?</title>
<style>
.viz-root{{color-scheme:light;--surface-1:#fff;--surface-2:#f6f6f4;--text-primary:#191919;--text-secondary:#666;--rule:#e2e2de;
--series-1:#257de0;--series-2:#f47230;--series-3:#00b894}}
@media (prefers-color-scheme:dark){{:root:where(:not([data-theme="light"])) .viz-root{{color-scheme:dark;--surface-1:#191919;--surface-2:#222;--text-primary:#efefef;--text-secondary:#9c9c9c;--rule:#333;
--series-1:#338ced;--series-2:#e76624;--series-3:#00a888}}}}
body{{margin:0}} .viz-root{{background:var(--surface-1);color:var(--text-primary);font:16px/1.55 system-ui,-apple-system,Segoe UI,sans-serif;min-height:100vh}}
main{{max-width:860px;margin:0 auto;padding:40px 20px 80px}} h1{{font-size:28px;line-height:1.2;margin:0 0 8px}}
h2{{font-size:20px;margin:40px 0 8px}} h3{{font-size:16px;margin:24px 0 6px}} p,li{{color:var(--text-primary)}} .sub{{color:var(--text-secondary)}}
a{{color:inherit}} .tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:24px 0}}
.tile{{background:var(--surface-2);border-radius:10px;padding:16px}} .tile .n{{font-size:34px;font-weight:650;line-height:1.1}}
.tile .d{{color:var(--text-secondary);font-size:14px;margin-top:4px}}
svg{{width:100%;height:auto;overflow:visible}} .lbl,.tick{{fill:var(--text-secondary);font-size:13px}} .track{{stroke:var(--rule);stroke-width:1}}
.grid{{stroke:var(--rule);stroke-width:1;stroke-dasharray:2 3}} .dot{{stroke:var(--surface-1);stroke-width:2}}
.pt:hover .dot,.pt:focus .dot{{stroke:var(--text-primary)}} .pt{{outline:none}}
.legend{{display:flex;gap:18px;flex-wrap:wrap;font-size:14px;color:var(--text-secondary);margin:8px 0}}
.key i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;vertical-align:middle}}
.tw{{overflow-x:auto}} table{{border-collapse:collapse;font-size:13.5px;width:100%;font-variant-numeric:tabular-nums}}
th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid var(--rule);white-space:nowrap}} thead th{{color:var(--text-secondary);font-weight:600}}
tbody th{{font-weight:500}} tr.tot td,tr.tot th{{border-top:2px solid var(--rule)}}
.ex{{background:var(--surface-2);border-radius:10px;padding:12px 16px;margin:10px 0;font-size:14.5px}} .exh{{font-weight:600;margin-bottom:4px}}
.exh a{{font-weight:400;color:var(--text-secondary);margin-left:6px;font-size:13px}}
pre{{white-space:pre-wrap;font-size:12.5px;margin:4px 0 0;color:var(--text-secondary)}} details{{margin:12px 0}} summary{{cursor:pointer}}
code{{font-size:14px}}
</style></head>
<body><div class="viz-root"><main>
<h1>editguard: did the edit change only what it was meant to?</h1>
<p class=sub>A before/after check for bulk edits to web pages, tested by planting known mistakes into {s['pages_with_edit']} real cancer patient-education pages.</p>

<p>When one edit is rolled out across hundreds of pages ("say <i>health care provider</i> instead of <i>doctor</i>"), the usual QA step looks at each finished page: is the alt text there, are the links descriptive, are the headings in order? That can't see a sentence that lost the word <i>not</i>, a deleted paragraph, or a link that quietly disappeared. The finished page is still valid. It just says something different.</p>
<p>editguard compares the page before and after the edit with what the edit <i>should</i> have produced, and flags everything else.</p>

<div class=tiles>
<div class=tile><div class=n>{pct(allf['new_issues'], allf['trials'])}</div><div class=d>of {allf['trials']:,} planted faults caught by page-only QA (new issues only)</div></div>
<div class=tile><div class=n>{pct(allf['editguard'], allf['trials'])}</div><div class=d>caught by editguard when it knows the exact edit, with {clean['editguard']} false alarms on {clean['trials']} clean edits</div></div>
<div class=tile><div class=n>{pct(allf['editguard_scope'], allf['trials'])}</div><div class=d>caught when it only knows <i>which blocks</i> the edit may touch</div></div>
</div>

<h2>Which mistakes each check catches</h2>
<p class=sub>Share of planted faults flagged, exact HTML. Hover a dot for counts. Full numbers, including the re-rendered runs, are in the table below.</p>
<div class=legend>{legend}</div>
{svg}

<h2>What I found</h2>
<ul>
<li><b>Page-only QA misses most content damage.</b> Across the five text faults (a deleted <i>not</i>, a changed number, deleted or duplicated paragraphs, deleted list items), page-only QA flagged {tf_page} of {tf_trials}. It does well only on faults that create an accessibility problem, like missing alt text or "click here" links.</li>
<li><b>Exact mode catches everything here, by design.</b> When the gate knows the exact find/replace, every other change is unexpected, so it flagged all {allf['editguard']:,} faults and none of the {clean['trials']} clean edits. That held after a harmless re-render too (re-indented HTML, new image cache tokens, an extra wrapper div): {rall['editguard']:,}/{rall['trials']:,} caught, {rclean['editguard']}/{rclean['trials']} false alarms.</li>
<li><b>The interesting number is scope mode.</b> An agent that rewrites sentences has no exact "expected" text. If the gate only knows which blocks were allowed to change, it caught {pct(allf['editguard_scope'], allf['trials'])} overall and {tf_scope} of {tf_trials} text faults. The misses are mistakes that land in the same paragraph as the edit, where a bad change looks like part of the rewrite.</li>
<li><b>And the misses cluster on warnings.</b> Scope mode missed {neg['missed']} of {neg['trials']} deleted <i>not</i>s ({pct(neg['missed'], neg['trials'])}). That's because {para['with_not']['share']:.0%} of paragraphs containing <i>not</i> also mention the edited word, against {para['all']['share']:.0%} of all paragraphs. Patient pages put "doctor" and "not" in the same sentence a lot: <i>"Tell your doctor if the medicine is not working."</i> Drop the <i>not</i> during a rewrite of that sentence and scope mode can't tell it apart from the rewrite. The safety warnings are exactly where the cheaper check is weakest.</li>
</ul>

<h2>Examples</h2>
{ex_html}

<h2>All numbers</h2>
{table("Exact HTML", exact)}
{table("After a harmless re-render", rer)}

<h2>How the benchmark works</h2>
<ol>
<li>Download {s['pages']} public patient pages from cancer.gov (treatment, side effects, coping). Fetched {", ".join(fetched)}. US government text, public domain.</li>
<li>Apply a whole-word edit to each page's main article. Used: {", ".join(f"{esc(k)} ({v} pages)" for k, v in s['edits_used'].items() if k and k != 'null')}. {sum(v for k, v in s['edits_used'].items() if not k or k == 'null')} page had none of the words and was skipped.</li>
<li>For each page and each of {len(s['seeds'])} random seeds, plant one of {len(faults)} fault types on top of the correct edit. "Not applicable" trials (a page with no images, say) are left out.</li>
<li>Run every version through four checks, on the exact HTML and again after a harmless re-render.</li>
</ol>
<p class=sub>{s['pages_with_existing_issues']} of {s['pages']} pages already had a page-level issue before any edit, which is why "any issue" page-only QA raises {clean['output_only']} false alarms on {clean['trials']} clean edits.</p>

<h2>Limitations</h2>
<ul>
<li>The faults are planted by a script, so this measures what each check <i>can</i> see, not how often real edits go wrong.</li>
<li>Exact mode is only as good as its knowledge of the edit. Real agent edits are rewrites, which is why scope mode matters more.</li>
<li>One site, one kind of edit. Other sites and CMS templates will produce other harmless differences, and those could cause false alarms.</li>
<li>Page-only QA here is my own small rule set (alt text, link text, link targets, heading order, duplicate ids), not a full WCAG audit.</li>
</ul>
<p class=sub>Code and raw results: <code>results/summary.json</code>, <code>results/trials.csv</code>. Rerun with <code>python scripts/fetch_pages.py && python scripts/benchmark.py && python scripts/scope_analysis.py && python scripts/report.py</code>.</p>
</main></div></body></html>"""
    SITE.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(page, encoding="utf-8")
    print("wrote", SITE / "index.html")


if __name__ == "__main__":
    main()
