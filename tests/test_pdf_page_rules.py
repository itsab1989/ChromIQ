"""Knut's ground rules for every PDF ChromIQ writes (#164, 2026-08-23).

    *"All headers must have one free line above itself. No heading shall exist
    on one page while belonging section text is moved to next page. Headers
    should be on same page as its belonging text. Page numbers should be centred
    on page width, not right aligned. … A single row in a table of many rows of
    text must not be allowed to be split across two pages. … If a table of many
    rows is split across pages, then the first row belonging to the same table,
    on any page it is split, should have the header row repeated."*

The rules live in ``ui/pdf_layout.py`` so the Measurement Report and the printed
Help cards obey the same ones. Two traps are worth knowing before changing any
of this, and each has a test here:

* Qt parses a margin in ``px`` and ignores one in ``pt`` — a style sheet written
  in points has no spacing at all, which is what made bullets and dictionary
  entries print as one block.
* A page-break pushed onto EVERY cell of a table row skips a whole page and
  leaves a blank one; it belongs on the first cell alone.
"""
from __future__ import annotations

import os
import re

import pytest
from tests.helpers.text_layout import MEASURED_WITH_CORETEXT  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")

BODY_H = 700.0


@pytest.fixture(scope="module")
def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _default_settings(tmp_path, monkeypatch):
    """The sheets are pinned for the DEFAULT settings. The guide lists rows by
    Preferences switches, and a switch another test of this worker left on
    changed the count (16 or 18 instead of 17, 2027-01-01)."""
    from PyQt6.QtCore import QSettings
    import core.settings as cs
    ini = str(tmp_path / "default-settings.ini")
    monkeypatch.setattr(cs, "QSettings",
                        lambda *_a, **_k: QSettings(ini, QSettings.Format.IniFormat))


def _doc(html: str, css: str = "", body_h: float = BODY_H):
    from PyQt6.QtCore import QSizeF
    from PyQt6.QtGui import QTextDocument
    d = QTextDocument()
    if css:
        d.setDefaultStyleSheet(css)
    d.setHtml(html)
    d.setPageSize(QSizeF(520.0, body_h))
    return d


def _rows_html(n: int, words: int = 40) -> str:
    filler = " ".join(["lorem"] * words)
    body = "".join(f"<tr><td>row {i}</td><td>{filler}</td></tr>" for i in range(n))
    return ("<body><table cellpadding='4'><tr><th>Key</th><th>What</th></tr>"
            + body + "</table></body>")


# --- the units trap ---------------------------------------------------------

def test_a_margin_in_points_is_silently_ignored(qapp):
    """The measurement behind the rewrite of the print style sheet. If this ever
    starts passing in points, the sheet can be simplified — until then, spacing
    written in pt is spacing that does not exist."""
    doc = _doc("<body><p>one</p><p class='b'>two</p></body>",
               "p.b { margin-top: 40pt; }")
    assert doc.begin().next().blockFormat().topMargin() == 0.0

    doc = _doc("<body><p>one</p><p class='b'>two</p></body>",
               "p.b { margin-top: 40px; }")
    assert doc.begin().next().blockFormat().topMargin() == 40.0


def test_the_print_sheet_spaces_things_in_pixels(qapp):
    """…so the sheet the help cards print with must not use pt for spacing."""
    import re

    from ui.help_card_print import _PRINT_CSS

    # Comments first: the sheet EXPLAINS the trap in prose, and the explanation
    # naturally contains the very thing being warned about.
    css = re.sub(r"/\*.*?\*/", "", _PRINT_CSS, flags=re.S)
    for prop, value, unit in re.findall(
            r"(margin[a-z-]*|padding[a-z-]*)\s*:\s*([^;}]+?)(pt|cm|mm)\b", css):
        raise AssertionError(
            f"{prop} is written in {unit} ({value}{unit}) — Qt ignores it")


# --- repeated header rows ---------------------------------------------------

def test_a_split_table_repeats_its_header_row(qapp):
    from ui.pdf_layout import repeat_table_headers

    doc = _doc(_rows_html(30))
    assert repeat_table_headers(doc) == 1
    table = doc.rootFrame().childFrames()[0]
    assert table.format().headerRowCount() == 1


def test_every_card_table_gets_one(qapp):
    """The cards' HTML uses <th> without <thead>, so every table arrived with a
    header-row count of zero — Qt's repeat-on-each-page needs the count."""
    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.help_card_print import build_document
    from ui.pdf_layout import repeat_table_headers

    total = 0
    for wf in WORKFLOWS:
        total += repeat_table_headers(build_document(wf))
    assert total >= 10, f"only {total} tables were given a header row"


# --- whole rows -------------------------------------------------------------

def _split_rows(doc, body_h=BODY_H) -> int:
    from ui.pdf_layout import _first_split_row
    n = 0
    seen = set()
    while True:
        row = _first_split_row(doc, body_h)
        if row is None or (id(row[0]), row[1]) in seen:
            return n
        seen.add((id(row[0]), row[1]))
        n += 1
        break                      # one is enough to fail the assertion
    return n


def _card_doc(key: str):
    """A real help card, laid out on a real A4 body — the geometry these rules
    were written for. Synthetic fixtures kept failing to reproduce a split row
    at all, which is its own lesson: the faults live in the real content."""
    from PyQt6.QtCore import QSizeF

    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.help_card_print import build_document, _FOOTER_H, _HEADER_H

    body_h = 267 * 96 / 25.4 - _HEADER_H - _FOOTER_H
    wf = next(w for w in WORKFLOWS if w["key"] == key)
    doc = build_document(wf, width_mm=180.0, height_mm=body_h * 25.4 / 96)
    doc.setPageSize(QSizeF(180 * 96 / 25.4, body_h))
    return doc, body_h


def test_a_table_row_is_never_cut_in_half(qapp):
    """Measured on the real cards: the folder guide and the Main Actions card
    each cut a row in half before this rule was added."""
    from ui.pdf_layout import (_first_split_row, avoid_split_rows,
                               paginate_tables, repeat_table_headers)

    fixed_any = False
    for key in ("file_guide", "main_actions"):
        doc, body_h = _card_doc(key)
        repeat_table_headers(doc)
        paginate_tables(doc, body_h)
        if _first_split_row(doc, body_h) is None:
            continue
        fixed_any = True
        assert avoid_split_rows(doc, body_h) > 0
        assert _first_split_row(doc, body_h) is None, (
            f"{key}: a table row is still split across two pages")
    assert fixed_any, "no card splits a row any more — is the fixture still real?"


def test_pushing_a_row_does_not_leave_a_blank_page(qapp):
    """The break goes on the row's FIRST cell only. On every cell, Qt skips a
    whole page and leaves it empty — measured, and the reason this is a rule
    rather than a loop over cells."""
    from ui.pdf_layout import avoid_split_rows

    doc = _doc(_rows_html(40, words=45), body_h=430.0)
    before = doc.pageCount()
    avoid_split_rows(doc, 430.0)
    after = doc.pageCount()
    assert after <= before + 2, (
        f"pushing rows added {after - before} pages — cells are being broken "
        f"individually")


def test_it_gives_up_on_a_row_taller_than_a_page(qapp):
    """…rather than looping for ever trying to fit it."""
    from ui.pdf_layout import avoid_split_rows

    doc = _doc(_rows_html(3, words=900))
    avoid_split_rows(doc, 200.0)         # must return


# --- headings stay with their text -----------------------------------------

def test_a_heading_is_never_left_alone_at_the_foot_of_a_page(qapp):
    """Also measured on the real cards — the folder guide orphaned two headings
    and the keyboard card one."""
    from ui.pdf_layout import (_first_orphan_heading, avoid_orphan_headings,
                               paginate_tables, repeat_table_headers)

    fixed_any = False
    for key in ("file_guide", "keyboard_shortcuts", "glossary"):
        doc, body_h = _card_doc(key)
        repeat_table_headers(doc)
        paginate_tables(doc, body_h)
        if _first_orphan_heading(doc, body_h) is None:
            continue
        fixed_any = True
        assert avoid_orphan_headings(doc, body_h) > 0
        assert _first_orphan_heading(doc, body_h) is None, (
            f"{key}: a heading is still stranded at the foot of a page")
    assert fixed_any, "no card orphans a heading any more — fixture still real?"


def test_the_dictionary_entries_stay_with_their_definitions(qapp):
    """Knut named this card: *"The header and the description of these terms and
    words should not be separated between two pages."*"""
    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.help_card_print import build_document, _FOOTER_H, _HEADER_H
    from ui.pdf_layout import _first_orphan_heading, avoid_orphan_headings

    body_h = 267 * 96 / 25.4 - _HEADER_H - _FOOTER_H
    wf = next(w for w in WORKFLOWS if w.get("kind") == "glossary")
    doc = build_document(wf, width_mm=180.0, height_mm=body_h * 25.4 / 96)
    from PyQt6.QtCore import QSizeF
    doc.setPageSize(QSizeF(180 * 96 / 25.4, body_h))
    avoid_orphan_headings(doc, body_h)
    assert _first_orphan_heading(doc, body_h) is None


# --- the page number --------------------------------------------------------

def test_the_page_number_is_centred(qapp, tmp_path):
    """Qt's own page number is right-aligned and cannot be moved, which is why
    the pages are painted by hand."""
    import numpy as np
    from PyQt6.QtGui import QPdfWriter
    from PyQt6.QtPdf import QPdfDocument
    from PyQt6.QtCore import QMarginsF, QSize
    from PyQt6.QtGui import QPageLayout, QPageSize
    from PIL import Image

    from ui.pdf_layout import render_paged

    out = tmp_path / "numbered.pdf"
    writer = QPdfWriter(str(out))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    writer.setResolution(96)
    doc = _doc("<body>" + "<p>" + " ".join(["lorem"] * 2000) + "</p></body>")
    pages = render_paged(doc, writer, page_w=float(writer.width()),
                         page_h=float(writer.height()),
                         draw_header=lambda *a: None)
    assert pages >= 2

    pdf = QPdfDocument(None)
    pdf.load(str(out))
    img = pdf.render(0, QSize(600, 850))
    img.save(str(tmp_path / "p1.png"))
    # COMPOSITE ONTO WHITE FIRST. A rendered page is RGBA with a transparent
    # background, and `.convert("L")` turns every transparent pixel BLACK — so
    # the whole footer band counted as ink, the "centre" of it was the centre of
    # the page whatever the text did, and this test passed for any alignment at
    # all (mutating AlignHCenter → AlignRight passed all 6851 tests).
    page = Image.open(tmp_path / "p1.png").convert("RGBA")
    flat = Image.alpha_composite(Image.new("RGBA", page.size, (255, 255, 255, 255)),
                                 page)
    arr = np.asarray(flat.convert("L"))
    foot = arr[-60:]                       # the footer band
    cols = np.where((foot < 200).any(axis=0))[0]
    assert len(cols), "no page number was drawn"
    middle = (cols.min() + cols.max()) / 2
    assert abs(middle - arr.shape[1] / 2) < arr.shape[1] * 0.08, (
        f"the page number is centred on {middle:.0f} of {arr.shape[1]} — "
        f"it is not on the page's centre line")

# --- the two faults the beta.2 review found ---------------------------------

def _card_pages_ink(qapp, key: str, tmp_path):
    """Ink coverage of every printed page of a card, as a percentage."""
    import numpy as np
    from PIL import Image
    from PyQt6.QtCore import QMarginsF, QSize
    from PyQt6.QtGui import QPageLayout, QPageSize
    from PyQt6.QtPdf import QPdfDocument
    from PyQt6.QtPrintSupport import QPrinter

    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.help_card_print import render_card

    wf = next(w for w in WORKFLOWS if w["key"] == key)
    out = tmp_path / f"{key}.pdf"
    pr = QPrinter(QPrinter.PrinterMode.HighResolution)
    pr.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    pr.setOutputFileName(str(out))
    pr.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    pr.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    render_card(wf, pr)

    doc = QPdfDocument(None)
    doc.load(str(out))
    inks = []
    for i in range(doc.pageCount()):
        f = tmp_path / f"{key}_{i}.png"
        doc.render(i, QSize(600, 850)).save(str(f))
        page = Image.open(f).convert("RGBA")
        flat = Image.alpha_composite(
            Image.new("RGBA", page.size, (255, 255, 255, 255)), page)
        inks.append(float((np.asarray(flat.convert("L")) < 200).mean()) * 100.0)
    return inks


def test_a_heading_is_moved_not_given_a_page_of_its_own(qapp, tmp_path):
    """The orphan rule must not CREATE the fault it exists to prevent.

    `paginate_tables` pushes a table by breaking at the block above it, and
    walks up only one non-empty block to find it — on the keyboard card that was
    the section's intro paragraph, which left the heading behind. Adding a
    second break, on the heading, then gave the heading a page to itself: the
    card went from 2 pages to 3, the new one carrying 0.12 % ink. Worse than
    before the rule existed, and the rule's own test reported success because it
    skips any block that already carries a break.
    """
    inks = _card_pages_ink(qapp, "keyboard_shortcuts", tmp_path)
    assert len(inks) == 2, f"the card should print on 2 pages, got {len(inks)}"
    assert min(inks) > 2.0, (
        f"a page is all but empty — ink per page: "
        f"{[round(v, 2) for v in inks]}")


def test_no_card_prints_an_almost_empty_page(qapp, tmp_path):
    """…and the same for the cards that exercise the rules hardest.

    THIS TEST USED TO EXCUSE THE BUG. It exempted Main Actions from the 2 %
    bar down to 0.5 %, on the reasoning that "never cut a table row" and "never
    print a nearly empty page" cannot both hold, and that Knut had chosen whole
    rows — so Main Actions "pays for it with two sparse sheets". He chose no
    such thing. Those two sheets were blank (1.24-1.41 % ink), and they were a
    Qt defect: `PageBreak_AlwaysBefore` on a cell block is honoured twice, so
    the row skipped a page. With the break taken after the row above instead,
    Main Actions prints 8.4 / 9.4 / 8.6 % on three pages and needs no exemption
    at all.

    ONE genuinely sparse sheet remains, and it IS the real price of the
    guarantee: the folder guide's page 6 (1.3 %), where a row taller than the
    space left moves whole and leaves the foot of the sheet behind. One sparse
    page across 18 cards, not eight blank ones.
    """
    for key in ("glossary", "main_actions"):
        inks = _card_pages_ink(qapp, key, tmp_path)
        assert min(inks) > 2.0, (
            f"{key} prints an almost empty page: "
            f"{[round(v, 2) for v in inks]}")
    # The folder guide's one sparse sheet — sparse, never blank.
    inks = _card_pages_ink(qapp, "file_guide", tmp_path)
    assert min(inks) > 1.0, (
        f"file_guide prints a blank page: {[round(v, 2) for v in inks]}")
    assert sum(1 for v in inks if v < 2.0) <= 1, (
        f"more than one sparse sheet in the folder guide: "
        f"{[round(v, 2) for v in inks]}")


# --- the whole card has to reach the paper ---------------------------------

#: Every page size a printed card is expected to survive.
_PAGE_SIZES = ("A4", "Letter")


def _render_to_pdf(wf, path, size: str):
    """Print one card exactly as the app does, and return its page count."""
    from PyQt6.QtCore import QMarginsF
    from PyQt6.QtGui import QPageLayout, QPageSize
    from PyQt6.QtPrintSupport import QPrinter

    from ui.help_card_print import render_card

    pr = QPrinter(QPrinter.PrinterMode.HighResolution)
    pr.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    pr.setOutputFileName(str(path))
    pr.setPageSize(QPageSize(getattr(QPageSize.PageSizeId, size)))
    pr.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    return render_card(wf, pr), pr


def _flatten(text: str) -> str:
    """Letters and digits only — so a line break, a hyphen, or the space a PDF
    text layer puts between two runs cannot make the same words look
    different."""
    return re.sub(r"[^0-9a-z]+", "", text.lower())


def test_every_word_of_a_card_reaches_the_paper(qapp, tmp_path):
    """THE ONE THAT MATTERS: nothing the card says may be missing from the PDF.

    A QTextDocument lays itself out lazily, and a document that is only half
    laid out when a page break is set on it does not get a bad break — the
    geometry of everything below the break is destroyed, every <dd> collapses to
    zero height, and `pageCount()` agrees with the wreck. `render_paged` then
    paints the handful of pages it is told to and writes a PDF that simply stops
    early, with no error anywhere. Measured on the dictionary card, A4:
    4 pages instead of 7, and **50 of its 79 entries were not on the paper at
    all**. The same card on US Letter lost its last three entries even before
    this week's work, which is how long the fault had been shipping
    (2026-08-24).

    Checked through the REAL paint path and read back out of the finished PDF,
    on every card and both page sizes: running the rules by hand does not
    reproduce it — the fault needs a document that was measured before it was
    changed — and it surfaced on one card at one page size at a time.

    WORD BY WORD, NOT PHRASE BY PHRASE. Qt paints each page as a clipped slice,
    and a line that lands on the boundary is painted on both pages: invisible on
    paper, but its glyphs are in both pages' text layers, so the text of one
    paragraph is not contiguous. Duplication is harmless to a word list;
    deletion is not.
    """
    from PyQt6.QtPdf import QPdfDocument

    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.help_card_print import (_FOOTER_H, _HEADER_H, build_document,
                                    printable_size_mm)

    missing = []
    for size in _PAGE_SIZES:
        for wf in WORKFLOWS:
            out = tmp_path / f"{wf['key']}-{size}.pdf"
            _, printer = _render_to_pdf(wf, out, size)
            pdf = QPdfDocument(None)
            pdf.load(str(out))
            printed = _flatten(" ".join(pdf.getAllText(i).text()
                                        for i in range(pdf.pageCount())))
            w_mm, h_mm = printable_size_mm(printer)
            body_mm = (h_mm * 96.0 / 25.4 - _HEADER_H - _FOOTER_H) * 25.4 / 96.0
            doc = build_document(wf, width_mm=w_mm, height_mm=body_mm)
            for word in re.findall(r"[0-9A-Za-z]{6,}", doc.toPlainText()):
                if word.lower() not in printed:
                    missing.append(f"{size}/{wf['key']}: {word}")
    assert not missing, (
        f"{len(missing)} word(s) of the cards never reached the printed page, "
        f"e.g. {missing[:8]}")


def test_no_dictionary_term_is_printed_without_its_definition(qapp, tmp_path):
    """Knut's own words: *"The header and the description of these terms and
    words should not be separated between two pages."*

    Read off the PRINTED PAGES, not off our own arithmetic. The orphan rule and
    the check for orphans share `_line_page`, so a check written in terms of it
    passes whenever the two are wrong together — and they were: judged by the
    top of its BOX a heading and its definition looked like they shared a page
    while the sheet showed the bold term alone at the foot with its text
    overleaf (Knut, #164 A5). Here a term is stranded when it is the last thing
    printed on a page, which no arithmetic of ours can talk its way out of.

    Three page sizes, because the fault moves with the geometry: judging by the
    box strands "Chart recipe" and "Preset" on A4, two other terms on US Letter
    and three more on A5.
    """
    from PyQt6.QtPdf import QPdfDocument

    from ui.dialogs.welcome_dialog import GLOSSARY, WORKFLOWS

    terms = {term.strip() for term, _ in GLOSSARY}
    wf = next(w for w in WORKFLOWS if w.get("kind") == "glossary")
    stranded = []
    for size in ("A4", "Letter", "A5"):
        out = tmp_path / f"dict-{size}.pdf"
        _render_to_pdf(wf, out, size)
        pdf = QPdfDocument(None)
        pdf.load(str(out))
        for page in range(pdf.pageCount()):
            lines = [ln.strip() for ln in pdf.getAllText(page).text().splitlines()
                     if ln.strip()]
            # lines[0] is our own header band, lines[-1] the centred page number
            body = lines[1:-1]
            # …UNLESS THE EXTRACTOR JOINED THE PAGE NUMBER TO THE LAST LINE OF
            # TEXT. Measured on A5 page 11 (2026-09-23, after the glossary's
            # ISO entries grew for #182 S-2): the definition's first line sits
            # on the page, 8 px above the body's foot, and the text layer hands
            # it back as "Two populations ... Surface\ufffePage 11 of 21", one
            # line with the page number. Dropping that line as "the page
            # number" made the term above it look stranded when the sheet
            # carries both. The text before the page number is body text.
            joined = re.match(r"^(.*\S)[\s\ufffe]*Page \d+ of \d+$", lines[-1])
            if joined and len(lines) > 1:
                body = lines[1:-1] + [joined.group(1)]
            if body and body[-1] in terms:
                stranded.append(f"{size} page {page + 1}: {body[-1]!r}")
    assert not stranded, (
        "a dictionary term is printed with its definition overleaf:\n  "
        + "\n  ".join(stranded))


def test_no_heading_is_stranded_on_any_printed_card(qapp, tmp_path):
    """Knut's rule, held on every card and both page sizes — and held on the
    document that was actually PAINTED, not on one the test laid out itself.

    The card is printed for real and the document `render_card` used is caught
    on its way through `render_paged`, after every rule has run. Two orphans
    were living behind the narrower check: the folder guide stranded
    "Verification runs — checking a finished profile over time" above its table
    on US Letter, because the break that moved the table sat on the empty spacer
    line between the two and nothing was looking there.
    """
    import ui.help_card_print as hc
    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.pdf_layout import _first_orphan_heading, render_paged

    caught = {}

    def spy(doc, device, **kw):
        pages = render_paged(doc, device, **kw)
        caught["doc"] = doc
        caught["body_h"] = kw["page_h"] - kw["header_h"] - kw["footer_h"]
        return pages

    stranded = []
    hc.render_paged = spy
    try:
        for size in _PAGE_SIZES:
            for wf in WORKFLOWS:
                _render_to_pdf(wf, tmp_path / f"o-{wf['key']}-{size}.pdf", size)
                orphan = _first_orphan_heading(caught["doc"], caught["body_h"])
                if orphan is not None:
                    stranded.append(f"{size}/{wf['key']}: {orphan[0].text()[:50]!r}")
    finally:
        hc.render_paged = render_paged
    assert not stranded, (
        "a heading is printed without the text it belongs to:\n  "
        + "\n  ".join(stranded))


def test_the_rules_never_measure_a_half_laid_out_document(qapp):
    """The mechanism itself, at unit size, so the cause is named when it breaks.

    Walking a fresh document with `blockBoundingRect` lays it out only as far as
    the walk goes, and changing a document in that state ruins the geometry
    below the change. `ui.pdf_layout.settled_layout` asks for the whole layout
    first; page breaks can only ever make a document TALLER, so a run of the
    rules that leaves it shorter than it started is that fault and nothing else.
    """
    from ui.pdf_layout import (avoid_orphan_headings, avoid_split_rows,
                               paginate_tables, repeat_table_headers)

    healthy, body_h = _card_doc("glossary")
    tall = healthy.documentLayout().documentSize().height()
    assert tall > 6000, f"the fixture is not the card it used to be ({tall:.0f} px)"

    doc, _ = _card_doc("glossary")           # untouched: nothing laid out yet
    repeat_table_headers(doc)
    paginate_tables(doc, body_h)
    avoid_split_rows(doc, body_h)
    avoid_orphan_headings(doc, body_h)
    after = doc.documentLayout().documentSize().height()
    assert after >= tall, (
        f"the rules left the document {tall - after:.0f} px SHORTER "
        f"({tall:.0f} -> {after:.0f}) — they measured a layout that was still "
        f"being built, and the tail of the card has collapsed")


def test_a_split_first_row_moves_the_table_not_the_repeated_header(qapp,
                                                                   tmp_path):
    """A break placed AFTER a repeating header row is ruinously expensive.

    `repeat_table_headers` makes row 0 repeat on every page the table reaches.
    Break after it and Qt has to reprint that header on the new page too, and
    the arithmetic runs away. When the only thing above a straddling row is
    that header, the whole table moves instead.

    MEASURED THROUGH THE REAL PAINT PATH, not by running the rules by hand: the
    two do not agree (hand-running gave 9 → 10 where `render_card` gives
    14 → 11), and taking the hand-run number was how a wrong figure reached the
    release notes in the first place (#164 review).
    """
    from PyQt6.QtCore import QMarginsF
    from PyQt6.QtGui import QPageLayout, QPageSize
    from PyQt6.QtPrintSupport import QPrinter

    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.help_card_print import render_card

    wf = next(w for w in WORKFLOWS if w["key"] == "file_guide")
    pages = {}
    for name in ("A4", "Letter"):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(tmp_path / f"{name}.pdf"))
        printer.setPageSize(QPageSize(getattr(QPageSize.PageSizeId, name)))
        printer.setPageMargins(QMarginsF(15, 15, 15, 15),
                               QPageLayout.Unit.Millimeter)
        pages[name] = render_card(wf, printer)

    # US Letter is 7% SHORTER than A4, so a couple of extra pages is expected.
    # Half again as many is the fault: beta.2 printed this card on 14 sheets of
    # Letter against 9 of A4, because of breaks landing after header rows.
    assert pages["Letter"] <= pages["A4"] + 2, (
        f"the folder guide takes {pages['Letter']} pages on US Letter against "
        f"{pages['A4']} on A4 — header-row page breaks are back")


def test_no_table_row_is_ever_cut_in_half(qapp):
    """The guarantee the rule exists for, held on both page sizes. Cheap to
    lose while making the rule less eager."""
    from PyQt6.QtCore import QSizeF

    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.help_card_print import _FOOTER_H, _HEADER_H, build_document
    from ui.pdf_layout import (avoid_split_rows, paginate_tables,
                               repeat_table_headers, _first_split_row)

    split = []
    for name, w_mm, h_mm in (("A4", 180.0, 267.0), ("Letter", 185.9, 249.4)):
        body_h = h_mm * 96.0 / 25.4 - _HEADER_H - _FOOTER_H
        for wf in WORKFLOWS:
            doc = build_document(wf, width_mm=w_mm,
                                 height_mm=body_h * 25.4 / 96.0)
            doc.setPageSize(QSizeF(w_mm * 96.0 / 25.4, body_h))
            repeat_table_headers(doc)
            paginate_tables(doc, body_h)
            avoid_split_rows(doc, body_h)
            if _first_split_row(doc, body_h) is not None:
                split.append(f"{name}/{wf['key']}")
    assert not split, "a table row is cut in half on: " + ", ".join(split)


def test_the_print_sheet_sizes_every_font_in_pixels(qapp):
    """A font size in `pt` is resolved against the SCREEN's logical DPI.

    That is 72 on macOS and 96 under `QT_QPA_PLATFORM=offscreen`, so a card
    sized in points printed a quarter smaller on a Mac than in any test we ran
    — measured: 10.5 pt body text was 11 px on Knut's sheet and 14 px on ours,
    while the folder guide's absolute-12 px directory tree towered over the
    prose around it (#164, his report A2). Every size moved to `px` in
    4.1.3-beta.4, and nothing guarded it: the comment in `_PRINT_CSS` claimed
    this test existed when it did not, and the rule next door matches only
    margins and paddings — reverting every font-size to `pt` was proven to slip
    through it.

    Spacing has its own, older trap (Qt silently ignores a margin in pt/cm/mm),
    which `test_the_print_sheet_uses_units_qt_honours` covers.
    """
    import re

    from ui.help_card_print import _PRINT_CSS

    offenders = re.findall(r"font-size\s*:\s*[\d.]+\s*(pt|cm|mm|em|%)", _PRINT_CSS)
    assert not offenders, (
        "a font size in _PRINT_CSS is not in px, so the printed card changes "
        f"size with the screen's DPI: found {sorted(set(offenders))}")
    assert re.search(r"font-size\s*:\s*[\d.]+px", _PRINT_CSS), (
        "no px font size found at all — has the sheet been rewritten?")


# ---------------------------------------------------------------------------
# A ROW MOVES WHOLE, OR IT LEAVES ITS BOTTOM BORDER OVERLEAF (#164, Knut)
# ---------------------------------------------------------------------------
# *"Tables rows are still stretched from end of one page and to the beginning
# of next page, leaving an empty line below the header row, before next row
# with content starts."*
#
# The old rule ended the page at the last block INSIDE the row above. Every
# cell's TEXT then landed on the right page — so `_row_extent`, which measures
# text blocks rather than the row, was honestly satisfied — while the row's
# padding and bottom border were painted on the next page, under the repeated
# header. The audit that missed it was blind by construction; it has to be done
# in pixels.
#
# A straddling row moves whole to the TOP OF THE NEXT PAGE — one page on, not
# two. The page counts below are pinned so a future change cannot quietly cost
# more paper.
#
# BOTH TESTS HERE USED TO GUARD THE BUG THEY WERE WRITTEN TO PREVENT.
# The first asserted, on the SOURCE TEXT, that `lastCursorPosition` did not
# appear in the branch — it ran nothing, proved nothing, and its only real
# effect was to forbid the correct fix. The second pinned Main Actions at 5
# pages and the folder guide at 12 and called that "the price of whole rows".
# It was not: it was the price of triggering a Qt bug in which
# `PageBreak_AlwaysBefore` on a cell block is honoured twice, dropping the row
# two pages on and leaving a blank sheet between. Knut reported the blank
# sheets against beta.13; there were eight of them across the 18 cards at two
# page sizes. Keeping rows whole really costs 2 sheets in 36 renders.


def test_a_straddling_row_is_pushed_by_breaking_after_the_row_above(qapp):
    """The rule must keep ending the page INSIDE the row above.

    Rewritten from a source-text assertion that could not fail — and which
    forbade this very fix — into one that measures the outcome: no row may skip
    a page. See `tests/test_knut_row_page_skip.py` for the full guarantee; this
    is the cheap structural half, kept because it names the reason.
    """
    import inspect

    from ui import pdf_layout

    src = inspect.getsource(pdf_layout.avoid_split_rows)
    body = src.split("headerRowCount() and index > 0:", 1)[1].split("else:", 1)[0]
    assert "setBottomPadding" in body, (
        "the row above no longer has its cell padding zeroed, so its bottom "
        "border and padding are painted overleaf — the thin empty band of #164")


# RE-MEASURED 2026-09-23, K25: "Where are my files" gained two rows (the saved
# reports in verifications/reports/ and <project>/reports/, Knut Q6), 13 -> 14
# on BOTH sizes, measured, not assumed.
# RE-MEASURED 2026-09-23, #182 beta 39: the guide gained cal/reports/ (a tree
# entry, a folder entry and a saved-report row), 14 -> 15 on BOTH sizes.
# RE-MEASURED 2026-10-02, W review of 4.3.3-beta.3: the two Inspect tools'
# saved files (Knut 5950106034), 15 -> 16 on BOTH sizes. The first wording
# printed 15 on A4 and 18 on US Letter and was shortened until they agreed.
@MEASURED_WITH_CORETEXT
@pytest.mark.parametrize("page,expect", [
    ("A4", {"main_actions": 3, "file_guide": 17}),
    ("Letter", {"main_actions": 3, "file_guide": 17}),
])
def test_the_price_of_whole_rows_is_pinned(qapp, tmp_path, page, expect):
    """Keeping a row whole costs very little once the page skip is gone.

    These numbers replace 5/12 and 4/12, which were the cost of the Qt
    double-break, not of the guarantee.

    The folder guide's tenth sheet on US Letter went with
    :func:`ui.pdf_layout.drop_orphan_tail`: it was never the price of a whole
    row either, but the card's colophon overflowing the shorter US Letter body
    by 1.7 px.

    **9 → 13, 2026-09-21, and it is CONTENT, not a rule.** Knut asked for the
    folders and files the Measurement Report work introduced
    (`compliance/`, `reference_sets/`, the control-strip declaration, the
    colorimetric reference, the print record, the reports/old archive) in both
    the structure overview and the per-tool section. That is a second tree
    root, three folder rows, five feature rows and a new four-row group. The
    number it must NEVER be adjusted to is one that differs between the two
    page sizes: A4 and US Letter agreeing is the guarantee, and they still do.
    **16 → 17, 2026-12-28, content again:** the i1Pro 2 dual scan left Beta (2026-12-28),
    so its two rows (`conditions/`, `dual_scan/`) are in the guide unless it is "Off".
    Re-measure with `scripts/proof_help_cards_through_the_real_printer.py`
    before touching it.
    """
    from PyQt6.QtCore import QMarginsF
    from PyQt6.QtGui import QPageLayout, QPageSize, QPdfWriter

    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.help_card_print import render_card

    for key, want in expect.items():
        wf = next(w for w in WORKFLOWS if w["key"] == key)
        writer = QPdfWriter(str(tmp_path / f"{key}.pdf"))
        writer.setPageSize(QPageSize(getattr(QPageSize.PageSizeId, page)))
        writer.setPageMargins(QMarginsF(15, 15, 15, 15),
                              QPageLayout.Unit.Millimeter)
        got = render_card(wf, writer)
        assert got == want, f"{page}/{key}: {got} pages, expected {want}"


# --- and the SAME rules on the Measurement Report ---------------------------
#
# Every test above prints a Help card. The report is the other document these
# rules were written for, and it printed a page 2 carrying the words "How to
# read this report" and nothing else (Basti, 2026-09-10, the beta 3 proof PDF).
# These two go through the report's own `_export_pdf`, so they judge the sheet
# the user gets rather than a document a test laid out for itself.

def _report_pdf(tmp_path, monkeypatch):
    """Save a real Measurement Report to PDF, exactly as the Save button does."""
    from tests.test_import_measurement_module import _measurement

    from core.settings import AppSettings
    from ui.dialogs.measurement_report_dialog import MeasurementReportDialog
    import ui.widgets as widgets

    ti3 = _measurement(tmp_path)
    out = tmp_path / "report.pdf"
    monkeypatch.setattr(widgets, "save_file_dialog",
                        lambda *a, **kw: str(out), raising=False)
    from PyQt6.QtGui import QDesktopServices
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda *a: True)
    dlg = MeasurementReportDialog(AppSettings(), None, initial_ti3=str(ti3))
    try:
        dlg._export_pdf()
    finally:
        dlg.deleteLater()
    assert out.exists(), "the report wrote no PDF"
    return out


def _report_page_bodies(pdf):
    """Each page's text with the painted header band and footer removed.

    Those two are drawn by hand on every sheet and are not the page's content:
    the wordmark, the scope line (profile names + run count + date range) and
    the centred page number.
    """
    from PyQt6.QtPdf import QPdfDocument

    doc = QPdfDocument(None)
    doc.load(str(pdf))
    out = []
    for i in range(doc.pageCount()):
        sel = doc.getAllText(i)
        text = sel.text() if hasattr(sel, "text") else str(sel)
        lines = [x.strip() for x in text.splitlines() if x.strip()]
        out.append([l for l in lines
                    if l != "ChromIQ"
                    and not re.match(r"^Page \d+ of \d+$", l)
                    and "measurement run" not in l
                    # the running header counts measurements since beta 39
                    # (R2 #14/#15): "<profile>  3 measurements (d0 – d1)"
                    and not re.search(r"\b\d+ measurements? \(", l)])
    return out


def test_the_report_never_prints_a_page_that_is_a_heading_and_nothing_else(
        qapp, tmp_path, monkeypatch):
    """Knut's rule, on the report, read off the finished sheet.

    "How to read this report" is `_h2(page_break=True)` + `_gap()` + a one-cell
    table holding the whole section. `paginate_tables` pushed that table to the
    next page and left the heading behind: page 2 of the beta 3 proof PDF held
    121 characters, and they were the header, the heading and the footer.

    Judged by what is LEFT on a page once the hand-painted bands are taken off,
    so it does not depend on ink, on a page number, or on which page the fault
    lands on. A sparse page is not itself the fault and is not asserted against:
    the tail of a section that flows over a boundary is a normal sheet, and the
    report has one (0.7 % ink, the last lines of this same section). A heading
    with nothing under it is not.
    """
    from ui.dialogs.measurement_report_dialog import _h2

    pdf = _report_pdf(tmp_path, monkeypatch)
    bodies = _report_page_bodies(pdf)
    assert len(bodies) >= 2, f"a one-page report proves nothing here: {bodies}"
    # Every main heading the report can write, taken from the report itself.
    headings = {re.sub(r"<[^>]+>", "", _h2(t)).strip() for t in (
        "How to read this report", "Report Results",
        "Overview of Measurement Metrics", "Trend over time",
        "Detailed data per measurement")}
    stranded = [i + 1 for i, body in enumerate(bodies)
                if len(body) == 1 and body[0] in headings]
    assert not stranded, (
        f"page(s) {stranded} carry a section heading and nothing else — "
        + " | ".join(f"p{i + 1}: {b}" for i, b in enumerate(bodies)))


def test_the_report_body_never_paints_over_its_own_header_band(
        qapp, tmp_path, monkeypatch):
    """`PaintContext.clip` picks the slice to draw; it does not stop an element
    drawing outside it.

    Letting the "How to read this report" panel flow across a page boundary,
    rather than pushing it off page 2, put its grey background over the whole
    header band of the page it continued on: the wordmark, the scope line and
    four of the five colour segments were painted over, with a line of the
    panel's text on top of them. `render_paged` has carried the painter clip
    that prevents this since #164; the report's own loop never got it.

    Judged on the colour line, because it is the one thing in the band whose
    absence cannot be argued about: five saturated segments across the sheet.
    """
    import numpy as np
    from PIL import Image
    from PyQt6.QtCore import QSize
    from PyQt6.QtPdf import QPdfDocument

    pdf = _report_pdf(tmp_path, monkeypatch)
    doc = QPdfDocument(None)
    doc.load(str(pdf))
    assert doc.pageCount() >= 2

    missing = []
    for i in range(1, doc.pageCount()):        # page 1 carries no colour line
        f = tmp_path / f"band_{i}.png"
        doc.render(i, QSize(600, 850)).save(str(f))
        page = Image.open(f).convert("RGBA")
        flat = Image.alpha_composite(
            Image.new("RGBA", page.size, (255, 255, 255, 255)), page)
        arr = np.asarray(flat.convert("RGB")).astype(int)
        top = arr[:int(arr.shape[0] * 0.12)]   # the header band and its margin
        # A colour-line row is saturated across most of the sheet's width.
        sat = top.max(axis=2) - top.min(axis=2)
        wide = (sat > 40).mean(axis=1)
        if not (wide > 0.8).any():
            missing.append(i + 1)
    assert not missing, (
        "the five-segment colour line is painted over on page(s) "
        f"{missing} — the body is drawing into the header band")
