"""The intended edit: a whole-word find/replace, like a terminology update
rolled out across many pages."""
from __future__ import annotations

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup, NavigableString, Comment

SKIP_PARENTS = {"script", "style"}


@dataclass(frozen=True)
class Edit:
    find: str
    replace: str

    @property
    def pattern(self) -> re.Pattern:
        return re.compile(r"\b" + re.escape(self.find) + r"\b")

    def apply_text(self, text: str) -> str:
        return self.pattern.sub(self.replace, text)

    def count(self, text: str) -> int:
        return len(self.pattern.findall(text))


def apply_to_html(html: str, edit: Edit, root_tag: str = "article") -> tuple[str, int]:
    """Apply the edit to visible text inside the content root. Attributes
    (href, alt, src) are left alone. Returns (new_html, replacements)."""
    soup = BeautifulSoup(html, "html.parser")
    root = soup.find(root_tag) or soup.body or soup
    n = 0
    for node in list(root.find_all(string=True)):
        if isinstance(node, Comment) or node.parent.name in SKIP_PARENTS:
            continue
        k = edit.count(str(node))
        if k:
            node.replace_with(NavigableString(edit.apply_text(str(node))))
            n += k
    return str(soup), n
