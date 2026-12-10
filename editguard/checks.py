"""Page-only checks: what a QA step sees if it only looks at the finished page."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .page import Page

VAGUE_LINK_TEXT = {"click here", "here", "read more", "more", "learn more",
                   "link", "this link", "click"}


@dataclass(frozen=True)
class Issue:
    code: str
    detail: str

    def __str__(self) -> str:
        return f"{self.code}: {self.detail}"


def page_issues(page: Page) -> list[Issue]:
    issues: list[Issue] = []

    for img in page.images:
        if img.alt is None:
            issues.append(Issue("img-missing-alt", img.src_path or "(no src)"))

    for link in page.links:
        href = (link.href or "").strip()
        if not href or href == "#" or href.lower().startswith("javascript:"):
            issues.append(Issue("link-bad-href", link.text or "(no text)"))
        if not link.text:
            issues.append(Issue("link-empty-text", href or "(no href)"))
        elif link.text.lower().strip(" .!") in VAGUE_LINK_TEXT:
            issues.append(Issue("link-vague-text", f"'{link.text}' -> {href}"))

    h1s = [h for h in page.headings if h[0] == 1]
    if len(h1s) > 1:
        issues.append(Issue("multiple-h1", f"{len(h1s)} h1 elements"))
    prev = 0
    for level, text in page.headings:
        if not text:
            issues.append(Issue("heading-empty", f"h{level}"))
        if prev and level > prev + 1:
            issues.append(Issue("heading-skip", f"h{prev} -> h{level} at '{text[:60]}'"))
        prev = level

    for id_, n in Counter(page.ids).items():
        if n > 1:
            issues.append(Issue("duplicate-id", f"{id_} x{n}"))

    return issues
