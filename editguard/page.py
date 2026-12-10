"""Turn an HTML page into the pieces the checks care about."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Tag

BLOCK_TAGS = ["p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "figcaption",
              "td", "th", "dt", "dd", "blockquote", "caption"]
HEADING_RE = re.compile(r"^h([1-6])$")


def norm(text: str) -> str:
    """Collapse whitespace (including non-breaking spaces) so formatting
    changes don't look like content changes."""
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


@dataclass
class Link:
    href: str | None
    text: str


@dataclass
class Image:
    src_path: str  # src without query string; CMSs change cache tokens freely
    alt: str | None  # None means the attribute is missing


@dataclass
class Page:
    blocks: list[tuple[str, str]] = field(default_factory=list)  # (tag, text)
    headings: list[tuple[int, str]] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    images: list[Image] = field(default_factory=list)
    ids: list[str] = field(default_factory=list)


def content_root(soup: BeautifulSoup) -> Tag:
    """Use the <article> if there is one (the editable content), else <body>."""
    return soup.find("article") or soup.body or soup


def link_text(a: Tag) -> str:
    text = norm(a.get_text(" "))
    if not text:
        text = norm(a.get("aria-label", ""))
    if not text:
        img = a.find("img")
        if img is not None:
            text = norm(img.get("alt") or "")
    return text


@lru_cache(maxsize=32)
def parse(html: str) -> Page:
    """Parsed pages are cached by their HTML; treat the result as read-only."""
    soup = BeautifulSoup(html, "html.parser")
    root = content_root(soup)
    page = Page()

    for el in root.find_all(BLOCK_TAGS):
        # Only keep the innermost block so an <li><p>..</p></li> counts once.
        if el.find(BLOCK_TAGS) is not None:
            continue
        text = norm(el.get_text(" "))
        if text:
            page.blocks.append((el.name, text))

    for el in root.find_all(HEADING_RE):
        page.headings.append((int(el.name[1]), norm(el.get_text(" "))))

    for a in root.find_all("a"):
        page.links.append(Link(href=a.get("href"), text=link_text(a)))

    for img in root.find_all("img"):
        src = img.get("src") or ""
        page.images.append(Image(src_path=urlsplit(src).path, alt=img.get("alt")))

    for el in root.find_all(id=True):
        page.ids.append(el["id"])

    return page
