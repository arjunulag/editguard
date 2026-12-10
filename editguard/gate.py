"""The edit gate: compare the page after an edit with what the edit *should*
have produced from the page before it. Anything else that changed is flagged."""
from __future__ import annotations

import difflib
from collections import Counter
from dataclasses import dataclass

from .checks import page_issues
from .edit import Edit
from .page import parse


@dataclass(frozen=True)
class Finding:
    kind: str
    detail: str

    def __str__(self) -> str:
        return f"[{self.kind}] {self.detail}"


def word_diff(a: str, b: str) -> str:
    aw, bw = a.split(), b.split()
    parts = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, aw, bw, autojunk=False).get_opcodes():
        if op in ("replace", "delete"):
            parts.append("-'" + " ".join(aw[i1:i2]) + "'")
        if op in ("replace", "insert"):
            parts.append("+'" + " ".join(bw[j1:j2]) + "'")
    return " ".join(parts)


def short(text: str, n: int = 70) -> str:
    return text if len(text) <= n else text[: n - 3] + "..."


def _align(expected, actual):
    return difflib.SequenceMatcher(None, expected, actual, autojunk=False).get_opcodes()


def check_edit(before_html: str, after_html: str, edit: Edit, mode: str = "exact") -> list[Finding]:
    """mode="exact": the edit is a known find/replace, so every block must match
    the before-block with the edit applied.
    mode="scope": only *where* the edit may happen is known (blocks that mention
    `edit.find`). Those blocks may change freely, as long as the old term is gone;
    every other block must be untouched. This is the realistic setting for an
    agent that rewrites sentences instead of swapping words."""
    if mode not in ("exact", "scope"):
        raise ValueError(mode)
    before, after = parse(before_html), parse(after_html)
    out: list[Finding] = []

    # 1. Text blocks: every block should equal the before-block with the edit applied.
    expected = [(tag, edit.apply_text(t)) for tag, t in before.blocks]
    original = before.blocks
    actual = after.blocks
    for op, i1, i2, j1, j2 in _align(expected, actual):
        if op == "equal":
            continue
        exp, act = expected[i1:i2], actual[j1:j2]
        paired = list(zip(range(i1, i2), act)) if op == "replace" else []
        for i, (atag, atext) in paired:
            etag, etext = expected[i]
            otext = original[i][1]
            if mode == "scope" and edit.count(otext) and atag == etag:
                if edit.count(atext):
                    out.append(Finding("edit-missed", f"<{atag}> still says '{edit.find}': {short(atext)}"))
                continue  # in scope: allowed to change
            if atext == otext and etext != otext:
                out.append(Finding("edit-missed", f"<{atag}> still says '{edit.find}': {short(atext)}"))
            elif atext == etext and atag != etag:
                out.append(Finding("block-type-changed", f"<{etag}> became <{atag}>: {short(atext)}"))
            else:
                out.append(Finding("text-changed", f"<{atag}> {word_diff(etext, atext)} in: {short(atext)}"))
        n_pair = len(paired)
        for tag, text in exp[n_pair:]:
            out.append(Finding("block-removed", f"<{tag}> {short(text)}"))
        for tag, text in act[n_pair:]:
            out.append(Finding("block-added", f"<{tag}> {short(text)}"))

    # 2. Links: same targets, and link text changed only by the edit.
    #    In scope mode link text can be reworded, so only targets are compared.
    if mode == "exact":
        exp_links = [(l.href, edit.apply_text(l.text)) for l in before.links]
        act_links = [(l.href, l.text) for l in after.links]
    else:
        exp_links = [(l.href, "") for l in before.links]
        act_links = [(l.href, "") for l in after.links]
    for op, i1, i2, j1, j2 in _align(exp_links, act_links):
        if op == "equal":
            continue
        e, a = exp_links[i1:i2], act_links[j1:j2]
        n = min(len(e), len(a)) if op == "replace" else 0
        for (eh, et), (ah, at) in zip(e[:n], a[:n]):
            if eh != ah:
                out.append(Finding("link-href-changed", f"'{short(at, 40)}': {eh} -> {ah}"))
            if et != at:
                out.append(Finding("link-text-changed", f"'{short(et, 40)}' -> '{short(at, 40)}'"))
        for eh, et in e[n:]:
            out.append(Finding("link-removed", f"'{short(et, 40)}' -> {eh}"))
        for ah, at in a[n:]:
            out.append(Finding("link-added", f"'{short(at, 40)}' -> {ah}"))

    # 3. Images: same images, same alt text (the edit never touches attributes).
    exp_imgs = [(i.src_path, i.alt) for i in before.images]
    act_imgs = [(i.src_path, i.alt) for i in after.images]
    for op, i1, i2, j1, j2 in _align(exp_imgs, act_imgs):
        if op == "equal":
            continue
        e, a = exp_imgs[i1:i2], act_imgs[j1:j2]
        n = min(len(e), len(a)) if op == "replace" else 0
        for (es, ea), (as_, aa) in zip(e[:n], a[:n]):
            if es != as_:
                out.append(Finding("image-changed", f"{es} -> {as_}"))
            if ea != aa:
                shown = "(missing)" if aa is None else f"'{short(aa, 40)}'"
                out.append(Finding("image-alt-changed", f"{as_}: alt {shown}"))
        for es, _ in e[n:]:
            out.append(Finding("image-removed", es))
        for as_, _ in a[n:]:
            out.append(Finding("image-added", as_))

    # 4. Heading outline: same levels in the same order.
    exp_levels = [lvl for lvl, _ in before.headings]
    act_levels = [lvl for lvl, _ in after.headings]
    if exp_levels != act_levels:
        out.append(Finding("heading-outline-changed",
                           f"levels {exp_levels} -> {act_levels}" if len(exp_levels) < 15
                           else f"{len(exp_levels)} -> {len(act_levels)} headings, levels differ"))

    # 5. Page-level accessibility issues that weren't there before. Compared by
    #    issue type, because issue details quote text the edit may have changed.
    before_codes = Counter(i.code for i in page_issues(before))
    after_issues = page_issues(after)
    new_codes = Counter(i.code for i in after_issues) - before_codes
    for code, n in new_codes.items():
        examples = [i.detail for i in after_issues if i.code == code][-n:]
        for d in examples:
            out.append(Finding("new-issue", f"{code}: {short(d)}"))

    return out
