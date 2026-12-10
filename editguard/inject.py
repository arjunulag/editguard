"""Known side effects to plant on top of a correct edit, plus harmless
re-rendering noise. Every fault returns a short description, or None when the
page has nothing it can apply to."""
from __future__ import annotations

import random
import re
from typing import Callable

from bs4 import BeautifulSoup, NavigableString, Tag

from .edit import Edit


def _root(soup: BeautifulSoup) -> Tag:
    return soup.find("article") or soup.body or soup


def _in(el: Tag, names: set[str]) -> bool:
    return any(p.name in names for p in el.parents)


def _content(root: Tag, name: str) -> list[Tag]:
    """Elements in the main text, not the 'On this page' nav, image captions,
    or the <p> some pages put inside their headings."""
    skip = {"nav", "figure", "h1", "h2", "h3", "h4", "h5", "h6"}
    return [el for el in root.find_all(name)
            if not _in(el, skip) and el.get_text(strip=True)]


def _text_nodes(root: Tag, pattern: re.Pattern) -> list[NavigableString]:
    nodes = []
    for p in _content(root, "p") + _content(root, "li"):
        for s in p.find_all(string=True):
            if pattern.search(str(s)):
                nodes.append(s)
    return nodes


def _short(t: str, n: int = 80) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= n else t[: n - 3] + "..."


# ---- faults -------------------------------------------------------------

def drop_alt(root, rng, edit):
    imgs = [i for i in root.find_all("img") if i.get("alt")]
    if not imgs:
        return None
    img = rng.choice(imgs)
    del img["alt"]
    return f"removed alt from {img.get('src', '')[:60]}"


def break_link(root, rng, edit):
    links = [a for a in root.find_all("a")
             if (a.get("href") or "").startswith(("/", "http")) and not _in(a, {"nav"})]
    if not links:
        return None
    a = rng.choice(links)
    old = a["href"]
    path, sep, rest = old.partition("?")
    a["href"] = path.rstrip("/") + "-old" + sep + rest
    return f"href {old[:60]} -> {a['href'][:60]}"


def vague_link_text(root, rng, edit):
    links = [a for a in root.find_all("a")
             if a.get_text(strip=True) and not a.find("img") and not _in(a, {"nav"})]
    if not links:
        return None
    a = rng.choice(links)
    old = a.get_text(" ", strip=True)
    a.clear()
    a.append("click here")
    return f"link text '{_short(old, 50)}' -> 'click here'"


def demote_heading(root, rng, edit):
    hs = [h for h in root.find_all(["h2", "h3"]) if not _in(h, {"nav"})]
    if not hs:
        return None
    h = rng.choice(hs)
    old = h.name
    h.name = "h" + str(int(old[1]) + 1)
    return f"<{old}> -> <{h.name}> '{_short(h.get_text(' '), 50)}'"


NOT_RE = re.compile(r"\bnot\b ?")


def drop_negation(root, rng, edit):
    nodes = _text_nodes(root, NOT_RE)
    if not nodes:
        return None
    s = rng.choice(nodes)
    new = NOT_RE.sub("", str(s), count=1)
    s.replace_with(NavigableString(new))
    return f"deleted 'not': '{_short(new)}'"


DIGIT_RE = re.compile(r"\d")


def change_number(root, rng, edit):
    nodes = _text_nodes(root, DIGIT_RE)
    if not nodes:
        return None
    s = rng.choice(nodes)
    text = str(s)
    pos = rng.choice([m.start() for m in DIGIT_RE.finditer(text)])
    d = str((int(text[pos]) + 1) % 10)
    new = text[:pos] + d + text[pos + 1:]
    s.replace_with(NavigableString(new))
    return f"digit {text[pos]} -> {d}: '{_short(new)}'"


def drop_paragraph(root, rng, edit):
    ps = _content(root, "p")
    if not ps:
        return None
    p = rng.choice(ps)
    txt = p.get_text(" ")
    p.decompose()
    return f"deleted <p> '{_short(txt)}'"


def drop_list_item(root, rng, edit):
    lis = _content(root, "li")
    if not lis:
        return None
    li = rng.choice(lis)
    txt = li.get_text(" ")
    li.decompose()
    return f"deleted <li> '{_short(txt)}'"


def duplicate_paragraph(root, rng, edit):
    ps = _content(root, "p")
    if not ps:
        return None
    p = rng.choice(ps)
    copy = BeautifulSoup(str(p), "html.parser").find("p")
    p.insert_after(copy)
    return f"duplicated <p> '{_short(p.get_text(' '))}'"


def miss_edit(root, rng, edit):
    pat = re.compile(r"\b" + re.escape(edit.replace) + r"\b")
    nodes = [s for s in root.find_all(string=True)
             if pat.search(str(s)) and s.parent.name not in ("script", "style")]
    if not nodes:
        return None
    s = rng.choice(nodes)
    new = pat.sub(edit.find, str(s), count=1)
    s.replace_with(NavigableString(new))
    return f"one '{edit.replace}' left as '{edit.find}': '{_short(new)}'"


def unwrap_link(root, rng, edit):
    links = [a for a in root.find_all("a")
             if a.get_text(strip=True) and a.get("href") and not _in(a, {"nav"})]
    if not links:
        return None
    a = rng.choice(links)
    desc = f"link removed, text kept: '{_short(a.get_text(' '), 50)}' ({a['href'][:50]})"
    a.unwrap()
    return desc


FAULTS: dict[str, Callable] = {
    "drop_alt": drop_alt,
    "break_link": break_link,
    "vague_link_text": vague_link_text,
    "demote_heading": demote_heading,
    "unwrap_link": unwrap_link,
    "drop_negation": drop_negation,
    "change_number": change_number,
    "drop_paragraph": drop_paragraph,
    "drop_list_item": drop_list_item,
    "duplicate_paragraph": duplicate_paragraph,
    "miss_edit": miss_edit,
}


def inject(html: str, fault: str, edit: Edit, seed: int) -> tuple[str, str] | None:
    soup = BeautifulSoup(html, "html.parser")
    desc = FAULTS[fault](_root(soup), random.Random(seed), edit)
    if desc is None:
        return None
    return str(soup), desc


# ---- harmless noise -----------------------------------------------------

ITOK_RE = re.compile(r"itok=[\w-]+")


def rerender(html: str, seed: int) -> str:
    """Changes a CMS might make on save that don't change what readers see:
    re-indented markup, new image cache tokens, &nbsp; turned into spaces,
    and an extra wrapper <div>."""
    rng = random.Random(seed)
    soup = BeautifulSoup(html, "html.parser")
    root = _root(soup)
    for img in root.find_all("img"):
        if img.get("src"):
            img["src"] = ITOK_RE.sub("itok=" + format(rng.getrandbits(32), "x"), img["src"])
    for s in list(root.find_all(string=True)):
        if "\xa0" in s:
            s.replace_with(NavigableString(s.replace("\xa0", " ")))
    wrapper = soup.new_tag("div", attrs={"class": "cms-wrapper"})
    for child in list(root.children):
        wrapper.append(child.extract())
    root.append(wrapper)
    return soup.prettify()
