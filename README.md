# editguard

A before/after check that tells you whether an edit to a web page changed only what it was supposed to change.

## Why I built this

I've done research on how cancer patients with limited English get worse care, and a lot of that comes down to whether the information in front of them is clear and correct. Patient-education pages get edited in bulk all the time, like a wording update rolled out across a whole site. I wondered how you'd know an automated edit didn't quietly break something. A deleted "not" in "Tell your doctor if the medicine is not working" still leaves a perfectly valid page. It just says the opposite.

The usual QA step checks each finished page for things like missing alt text or "click here" links. I wanted to measure how much that misses, and whether comparing the page before and after the edit does better.

## What it does

Give it the page before an edit, the page after, and the edit that was meant to happen (for example, `doctor` → `health care provider`). It reports every other change:

- text that changed outside the edit, with the exact words added or removed
- paragraphs or list items that were deleted, added or duplicated
- places the edit should have happened but didn't
- links whose targets changed or that disappeared
- images whose alt text changed or went missing
- changes to the heading outline
- new accessibility issues the page didn't have before

There are two modes:

- **exact:** it knows the exact find/replace, so anything else is unexpected.
- **scope:** it only knows *which paragraphs* the edit was allowed to touch. Those can change freely, and everything else must stay the same. This fits an editor (or an AI agent) that rewrites sentences instead of swapping words.

Example, using the cancer.gov pain page in `examples/`. The "after" file has the edit applied 17 times, plus one deleted "not":

```
$ python -m editguard examples/pain_before.html examples/pain_after.html --find doctor --replace "health care provider"
1 unexpected change(s):
  [text-changed] <li> -'not' in: Tell your health care provider if the medicine is working. The type...
```

Scope mode passes this same pair, because that sentence was allowed to change. More on that below.

## How it works

1. Parse both pages and keep only the main `<article>` content. Split it into text blocks (paragraphs, list items, headings), links, images and headings.
2. Apply the intended edit to the "before" blocks to get what the "after" page *should* say.
3. Line up expected and actual blocks with a sequence diff, and report each mismatch by type.
4. Do the same for links, images and the heading outline.
5. Run simple page-level checks (alt text, link text, link targets, heading order, duplicate ids) on both pages, and report only the issues that are new.

Formatting is ignored on purpose: whitespace, `&nbsp;`, image cache tokens in `src`, and wrapper `<div>`s. A CMS changes those on every save.

## Results

I tested it on 50 public patient pages from cancer.gov (treatment, side effects, coping), fetched 2026-12-09. 49 of them contained one of the edit words. On each page I applied a correct whole-word edit, then planted one of 11 known mistakes on top of it, with 3 random seeds each. That gave 1,599 faulty edits and 147 clean ones. I ran every version through each check twice: once as-is, and once after a harmless "re-render" (re-indented HTML, new image cache tokens, an extra wrapper div).

| Check | Planted faults caught | False alarms on clean edits |
|---|---|---|
| Page-only QA, any issue on the finished page | 345 / 1,599 (22%) | 3 / 147 |
| Page-only QA, only issues that are new | 318 / 1,599 (20%) | 0 / 147 |
| editguard, exact mode | 1,599 / 1,599 (100%) | 0 / 147 |
| editguard, scope mode | 1,565 / 1,599 (98%) | 0 / 147 |

The re-rendered runs gave the same numbers in every row.

What I took from it:

- **Page-only QA misses content damage.** On the five text faults (deleted "not", changed digit, deleted paragraph, deleted list item, duplicated paragraph), it flagged 0 of 729. It only catches faults that also create an accessibility problem, like missing alt text (100%) or "click here" links (100%).
- **Exact mode at 100% is by design.** If you know the exact edit, any other change is unexpected. The more useful part is that it raised no false alarms after the re-render.
- **Scope mode's misses land on safety warnings.** It caught 695 of 729 text faults but missed 21 of 141 deleted "not"s (15%) and 13 of 147 changed digits (9%). In these pages, 19% of paragraphs containing "not" also mention the edited word, compared with 10% of all paragraphs and 7% of paragraphs with a number. Sentences like "Tell your doctor if…" carry both, so a bad change there looks like part of the allowed rewrite.

Full tables, with every fault type: `results/summary.json`, `results/trials.csv`, `results/scope_analysis.json`, and the report in `site/index.html`.

## Limitations

- The mistakes are planted by a script. This measures what each check *can* see, not how often real edits go wrong.
- One site, and simple find/replace edits. Other CMS templates will have other harmless differences that could cause false alarms.
- My page-level checks are a small rule set, not a full WCAG audit.
- Scope mode treats a whole paragraph as "allowed to change". A finer version could check sentence by sentence, or check that numbers and negations survive a rewrite.
- Everything ran on my laptop. The whole benchmark (3,492 before/after trials, each run through all four checks) took about 7 minutes. I haven't tried it on a real CMS.

## How to run it

```
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # or .venv/bin/pip on Mac/Linux
python -m pytest                                # 25 tests
python scripts/fetch_pages.py                   # downloads 50 pages into data/raw/
python scripts/benchmark.py                     # about 7 minutes
python scripts/scope_analysis.py
python scripts/report.py                        # writes site/index.html
```

## Data and privacy

- The pages come from cancer.gov, run by the US National Cancer Institute. Its text is in the public domain. Raw pages aren't committed; `scripts/urls.txt` lists them, and `results/pages.json` records the fetch dates and hashes. `examples/` holds one excerpt for the demo above.
- No personal or patient data is used anywhere.
- The fetch script sends at most one request per second.
