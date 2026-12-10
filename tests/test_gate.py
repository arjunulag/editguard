import pytest

from editguard import Edit, apply_to_html, check_edit, page_issues, parse
from editguard.inject import FAULTS, inject, rerender

PAGE = """<html><body><header><a href="/">Home</a></header>
<article>
  <h1>Managing Nausea</h1>
  <nav><h2>On This Page</h2><ul><li><a href="#a">Causes</a></li></ul></nav>
  <figure><img src="/img/a.jpg?itok=abc" alt="A doctor talks with a patient"></figure>
  <h2 id="a">Causes</h2>
  <p>Ask your doctor before you take any new medicine. Do not skip doses.</p>
  <p>Nausea often starts 2&nbsp;to 3 days after treatment.</p>
  <ul>
    <li>Eat small meals.</li>
    <li>Tell your doctor if you can not keep liquids down.</li>
  </ul>
  <h3>When to call</h3>
  <p>See <a href="/about-cancer/side-effects">side effects</a> for more.</p>
</article></body></html>"""

EDIT = Edit("doctor", "health care team")


def edited():
    html, n = apply_to_html(PAGE, EDIT)
    assert n == 2  # alt text is an attribute and is left alone
    return html


def test_edit_replaces_whole_words_only():
    e = Edit("doc", "x")
    assert e.apply_text("doctor doc doc.") == "doctor x x."


def test_parse_finds_blocks_links_images():
    p = parse(PAGE)
    assert ("p", "Ask your doctor before you take any new medicine. Do not skip doses.") in p.blocks
    assert ("p", "Nausea often starts 2 to 3 days after treatment.") in p.blocks  # nbsp normalized
    assert [h[0] for h in p.headings] == [1, 2, 2, 3]
    assert p.images[0].src_path == "/img/a.jpg"
    assert p.links[0].href == "#a"  # header link is outside <article>


def test_clean_edit_passes():
    assert check_edit(PAGE, edited(), EDIT) == []


def test_clean_edit_passes_after_rerender():
    assert check_edit(PAGE, rerender(edited(), seed=1), EDIT) == []


def test_page_issues_clean_page_has_none():
    assert page_issues(parse(PAGE)) == []


def test_page_issues_catch_basic_problems():
    bad = PAGE.replace(' alt="A doctor talks with a patient"', "").replace(">side effects<", ">click here<")
    codes = {i.code for i in page_issues(parse(bad))}
    assert {"img-missing-alt", "link-vague-text"} <= codes


@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_every_fault_is_caught_on_fixture(fault):
    res = inject(edited(), fault, EDIT, seed=0)
    assert res is not None, f"{fault} had nothing to apply to"
    html, desc = res
    findings = check_edit(PAGE, html, EDIT)
    assert findings, f"{fault} ({desc}) slipped through"


def test_dropped_not_is_reported_as_text_change():
    html, _ = inject(edited(), "drop_negation", EDIT, seed=0)
    kinds = {f.kind for f in check_edit(PAGE, html, EDIT)}
    assert "text-changed" in kinds


def test_missed_edit_is_named():
    html, _ = inject(edited(), "miss_edit", EDIT, seed=0)
    kinds = {f.kind for f in check_edit(PAGE, html, EDIT)}
    assert kinds == {"edit-missed"}


def test_unwrapped_link_is_invisible_to_page_only_checks():
    html, _ = inject(edited(), "unwrap_link", EDIT, seed=0)
    assert page_issues(parse(html)) == []
    assert any(f.kind == "link-removed" for f in check_edit(PAGE, html, EDIT))


def test_scope_mode_allows_rewrites_inside_scope():
    html = edited().replace("Ask your health care team before you take any new medicine.",
                            "Check with your care team before starting any new medicine.")
    assert check_edit(PAGE, html, EDIT, mode="scope") == []
    assert check_edit(PAGE, html, EDIT, mode="exact") != []


def test_scope_mode_still_flags_changes_outside_scope():
    html = edited().replace("Eat small meals.", "Eat large meals.")
    kinds = {f.kind for f in check_edit(PAGE, html, EDIT, mode="scope")}
    assert kinds == {"text-changed"}


def test_scope_mode_misses_a_dropped_not_inside_scope():
    # The honest blind spot: "Do not skip doses" sits in the same paragraph as
    # the edited word, so scope mode can't tell it from a legitimate rewrite.
    html = edited().replace("Do not skip doses.", "Do skip doses.")
    assert check_edit(PAGE, html, EDIT, mode="scope") == []
    assert check_edit(PAGE, html, EDIT, mode="exact") != []


def test_scope_mode_catches_missed_edit():
    html, _ = inject(edited(), "miss_edit", EDIT, seed=0)
    assert {f.kind for f in check_edit(PAGE, html, EDIT, mode="scope")} == {"edit-missed"}


def test_cli(tmp_path, capsys):
    from editguard.__main__ import main
    b, a = tmp_path / "b.html", tmp_path / "a.html"
    b.write_text(PAGE, encoding="utf-8")
    a.write_text(inject(edited(), "drop_paragraph", EDIT, seed=0)[0], encoding="utf-8")
    assert main([str(b), str(a), "--find", "doctor", "--replace", "health care team"]) == 1
    assert "block-removed" in capsys.readouterr().out
