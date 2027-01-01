"""Three help cards printed a sheet with nothing on it — on US Letter only.

    `first_profile` 2 pages where A4 takes 1, `cmyk_n` 2 where A4 takes 1,
    `file_guide` 10 where A4 takes 9. Each extra sheet carried the running
    header, the centred page number, and the card's colophon — the
    `<p class="foot">` line "ChromIQ <version> — <title>" — and nothing else.

US Letter's body is **66.5 px shorter than A4's** (886.614 vs 953.134, at the
96 dpi the card is laid out in), so a card that just fits on A4 pushes its last
line over. The colophon needs 34 px — a 14 px line box under a 20 px top margin
— and **shrinking that margin does not help**: at 20, 12, 6 and 0 px the three
cards still print 2, 2 and 10 sheets, because the line box alone overflows by
1.4, 8.4 and 1.7 px.

Two of the three assertions below fail on 4.1.3-beta.15.
"""
from __future__ import annotations

import os

import pytest
from tests.helpers.text_layout import MEASURED_WITH_CORETEXT  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")

_SIZES = ("A4", "Letter")

#: RETIRED AS A GATE (2026-08-26). An ink threshold cannot survive a change of
#: script. Measured over all 13 languages x 21 cards x {A4, Letter} = 1350
#: sheets, rendered through the real `render_card`:
#:
#:   zh_CN/cmyk_n/Letter p2   43 characters of content   0.599 %  — would PASS
#:   nl/cmyk_n/A4        p2   50 characters, same text   0.316 %  — would FAIL
#:
#: The two sheets are visually identical — one line of type plus the colophon.
#: Han glyphs simply carry about twice the ink of Latin ones. The 1350 sheets
#: run 0.18 %…1.1 % with no gap for a threshold to sit in, and the English
#: figure this was calibrated on — `file_guide` A4 p6, called "the sparsest
#: legitimate sheet" — is itself a sheet carrying ONE TABLE ROW.
#:
#: The gate is now structural (below): does a sheet carry the colophon and
#: nothing else? That is the question `drop_orphan_tail` actually answers.
_MIN_BODY_INK = 0.5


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


def _print_card(key: str, size: str, tmp_path):
    from PyQt6.QtCore import QMarginsF
    from PyQt6.QtGui import QPageLayout, QPageSize
    from PyQt6.QtPrintSupport import QPrinter

    from ui.dialogs.welcome_dialog import WORKFLOWS
    from ui.help_card_print import render_card

    wf = next(w for w in WORKFLOWS if w["key"] == key)
    out = tmp_path / f"{key}_{size}.pdf"
    pr = QPrinter(QPrinter.PrinterMode.HighResolution)
    pr.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    pr.setOutputFileName(str(out))
    pr.setPageSize(QPageSize(getattr(QPageSize.PageSizeId, size)))
    pr.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    pages = render_card(wf, pr)
    return out, pages, pr


def _body_band_ink(pdf, printer, tmp_path):
    """Ink %, per page, of the BAND BETWEEN OUR OWN HEADER AND FOOTER.

    Whole-page ink cannot see this fault: the wordmark, the spectrum bar and
    the page number are drawn on every sheet, wasted or not. Only the body band
    says whether anything was printed.

    THE PAGE MUST BE COMPOSITED ONTO WHITE FIRST. `QPdfDocument.render` returns
    a transparent background, and a straight conversion to greyscale makes
    every un-inked pixel BLACK — which reports a wasted sheet as 100 % ink.
    """
    import numpy as np
    from PIL import Image
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QPageLayout
    from PyQt6.QtPdf import QPdfDocument

    from ui.help_card_print import _FOOTER_H, _HEADER_H

    mm = QPageLayout.Unit.Millimeter
    paint = printer.pageLayout().paintRect(mm)
    full_h = printer.pageLayout().fullRect(mm).height()
    top_mm = paint.y() + _HEADER_H * 25.4 / 96.0
    bot_mm = paint.y() + paint.height() - _FOOTER_H * 25.4 / 96.0

    doc = QPdfDocument(None)
    doc.load(str(pdf))
    out = []
    for i in range(doc.pageCount()):
        f = tmp_path / f"{pdf.stem}_{i}.png"
        doc.render(i, QSize(600, 850)).save(str(f))
        flat = Image.alpha_composite(
            Image.new("RGBA", (600, 850), (255, 255, 255, 255)),
            Image.open(f).convert("RGBA"))
        arr = np.asarray(flat.convert("L")) < 200
        y0, y1 = int(850 * top_mm / full_h), int(850 * bot_mm / full_h)
        out.append(float(arr[y0:y1].mean()) * 100.0)
    doc.close()
    return out



def _body_band_text(pdf, printer):
    """The same band as :func:`_body_band_ink`, read as TEXT instead of as ink.

    `y` comes from the FULL matrix. `tm[5]` on its own is meaningless in a
    Qt-written PDF — it runs 0…932 on a 792 pt page, because the CTM carries the
    flip — and reading it raw puts the page number up in the header.
    """
    from pypdf import PdfReader
    from PyQt6.QtGui import QPageLayout

    from ui.help_card_print import _FOOTER_H, _HEADER_H

    mm = QPageLayout.Unit.Millimeter
    paint = printer.pageLayout().paintRect(mm)
    top = paint.y() + _HEADER_H * 25.4 / 96.0
    bot = paint.y() + paint.height() - _FOOTER_H * 25.4 / 96.0
    out = []
    for page in PdfReader(str(pdf)).pages:
        h = float(page.mediabox.height)
        got: list[str] = []

        def visit(t, cm, tm, _fd, _fs, _got=got, _h=h):
            if t and t.strip():
                y = (_h - (cm[1] * tm[4] + cm[3] * tm[5] + cm[5])) * 25.4 / 72.0
                if top - 0.5 <= y <= bot + 0.5:
                    _got.append(t.strip())

        page.extract_text(visitor_text=visit)
        out.append(" ".join(got))
    return out

def test_no_help_card_prints_a_sheet_that_carries_only_the_colophon(qapp, tmp_path):
    """Every card, both papers — the contract `drop_orphan_tail` really holds.

    This is the structural form of the beta.15 defect: a sheet whose body band
    carries the card's colophon and NOTHING else. It replaces an ink threshold
    that flagged a Dutch sheet and passed a visually identical Chinese one (see
    `_MIN_BODY_INK` above).
    """
    from core.version import APP_VERSION
    from ui.dialogs.welcome_dialog import WORKFLOWS

    faults = []
    for wf in WORKFLOWS:
        for size in _SIZES:
            pdf, pages, pr = _print_card(wf["key"], size, tmp_path)
            for i, body in enumerate(_body_band_text(pdf, pr)):
                flat = " ".join(body.split())
                if flat and flat.startswith(f"ChromIQ {APP_VERSION}"):
                    faults.append(
                        f"{wf['key']}/{size} sheet {i + 1} of {pages} carries "
                        f"only the colophon: {flat!r}")
    assert not faults, "\n".join(faults)


@MEASURED_WITH_CORETEXT
def test_the_orphan_rule_is_what_is_saving_those_sheets(qapp, tmp_path,
                                                        monkeypatch):
    """THE CONTROL, and the reason the test above is worth having.

    Without it that assertion holds whether `drop_orphan_tail` works or not —
    which is exactly how a sibling test in this project stayed green for weeks
    while the behaviour it named was broken. Switch the rule off and the wasted
    sheets must come back.
    """
    import ui.pdf_layout as pdf_layout

    from core.version import APP_VERSION
    from ui.dialogs.welcome_dialog import WORKFLOWS

    monkeypatch.setattr(pdf_layout, "drop_orphan_tail", lambda *a, **k: None)
    # B8-1657 steps the CMYK+N card's text down until it fits its page, which
    # on US Letter also removes the one line the orphan rule used to save. The
    # control measures the rule on the card's natural 14 px layout, so the
    # step-down is switched off with it.
    import ui.help_card_print as help_card_print
    monkeypatch.setattr(help_card_print, "PROSE_CARD_FIT_STEPS_PX", ())
    found = []
    for wf in WORKFLOWS:
        for size in _SIZES:
            pdf, _pages, pr = _print_card(wf["key"], size, tmp_path)
            for body in _body_band_text(pdf, pr):
                if " ".join(body.split()).startswith(f"ChromIQ {APP_VERSION}"):
                    found.append(f"{wf['key']}/{size}")
    # SWEEP EVERY CARD, NOT THREE NAMED ONES. The original list was
    # first_profile, cmyk_n and file_guide, the three sheets beta.15 wasted.
    # Two of them stopped exercising the rule on 2026-09-21, when Knut's
    # to-do-steps-first rewrite and the Measurement Report's new folders and
    # files changed where those two cards break — measured, with the rule off:
    # only cmyk_n/Letter is left. A list of names would have gone quietly
    # vacuous; a sweep cannot, because it fails the moment NOTHING needs the
    # rule, whatever the content is.
    assert found, (
        "disabling drop_orphan_tail wasted no sheet on any card at either "
        "page size, so the test above is measuring nothing and would pass "
        "with the rule deleted")
    # Re-measured 2026-12-24 (4.3.126): the CMYK+N card now names the engine's
    # switch in Preferences, two lines more. With the rule off it wastes a
    # sheet on A4 instead of US Letter, and so does main_actions/Letter.
    # Re-measured 2026-12-27 (4.3.132): the card lost the line about a setting
    # that does not exist, and the case is US Letter again.
    assert "cmyk_n/Letter" in found, (
        "cmyk_n on US Letter is the case measured on 2026-12-27 and it no "
        f"longer needs the rule; re-measure before editing this: {found}")


@MEASURED_WITH_CORETEXT
@pytest.mark.parametrize("key,pages", [
    ("first_profile", 3), ("cmyk_n", 1), ("file_guide", 17),
])
def test_us_letter_costs_no_more_sheets_than_a4(qapp, tmp_path, key, pages):
    """US Letter's shorter body must not buy a sheet for one grey line.

    beta.15 prints 2, 2 and 10. A4 has always printed 1, 1 and 9.

    The numbers moved on 2026-09-21 and the GUARANTEE did not: what this test
    pins is that both page sizes cost the SAME, never the absolute count.
    "first_profile" grew a sheet because its four steps gained collapsible
    notes (Knut's to-do-steps-first shape), and "file_guide" grew four because
    the Measurement Report work's folders and files were added to it. Both
    sizes still agree. Re-measure before editing, and never edit only one
    number here to make a run green.

    Re-measured 2026-09-23 (K25): "file_guide" 13 -> 14 on A4 AND Letter, for
    the two saved-report rows Knut asked for (Q6).

    Re-measured 2026-09-23 (#182 beta 39): 14 -> 15 on A4 AND Letter, for
    `cal/reports/` (Run type Calibration makes reports, Knut 5794078008).

    Re-measured 2026-10-02 (W review of 4.3.3-beta.3): 15 -> 16 on A4 AND
    Letter, for the two Inspect tools' saved files (Knut 5950106034). Their
    first, longer wording printed 15 on A4 and 18 on Letter, red here; the
    wording was shortened until both sizes agreed again.

    Re-measured 2026-10-13 (4.3.5 beta 2, Knut 6123740349): "first_profile"
    2 -> 3 on A4 AND Letter, for the print step's six folded notes on how and
    why the chart is printed (on paper every note prints open).
    Back to 2 the same day (combined review of beta 2): those notes wait for
    Basti's approval (``welcome_dialog.PRINT_NOTES_APPROVED``) and are not on
    the card until then. Approved, they take it to 3 again.

    Re-measured 2026-10-13 (4.3.5 beta 3): 2 -> 3 on A4 AND Letter, the
    notes approved by Knut and Basti and on the card.

    Re-measured 2026-12-29: "file_guide" 16 -> 17 on A4 AND Letter. The i1Pro 2 dual scan is no
    Beta any more, so its two rows (the M1 / M2 files and the pass record) are listed by default.
    """
    for size in _SIZES:
        _pdf, got, _pr = _print_card(key, size, tmp_path)
        assert got == pages, f"{key} on {size}: {got} sheets, expected {pages}"


def test_the_colophon_is_still_printed_once(qapp, tmp_path):
    """…and is not simply thrown away to save the sheet.

    Passes before and after; it is the guard on the fix, not on the fault.
    """
    pypdf = pytest.importorskip("pypdf")
    from core.version import APP_VERSION

    for key in ("first_profile", "cmyk_n", "file_guide"):
        for size in _SIZES:
            pdf, _pages, _pr = _print_card(key, size, tmp_path)
            text = pypdf.PdfReader(str(pdf)).pages[-1].extract_text()
            flat = " ".join(text.split())
            assert f"ChromIQ {APP_VERSION}" in flat, (
                f"{key}/{size}: the colophon is missing from the last sheet")


# ---------------------------------------------------------------------------
# …AND A SHEET NO BLOCK REACHES AT ALL, which is the other half of the same
# complaint and which `drop_orphan_tail` cannot answer
# ---------------------------------------------------------------------------
def _painted_vs_reached(wf_key, size, tmp_path):
    """``(sheets painted, sheets any block reaches)`` for one real card.

    Measured by watching `render_paged` do the real print, not by rebuilding
    the document beside it: a reconstruction that laid the page out slightly
    differently would be measuring its own arithmetic.
    """
    import ui.help_card_print as hcp
    from ui.pdf_layout import pages_that_carry_something
    real = hcp.render_paged
    seen = {}

    def spy(doc, device, **kw):
        n = real(doc, device, **kw)
        body_h = kw["page_h"] - kw["header_h"] - kw["footer_h"]
        seen["painted"] = n
        seen["reached"] = pages_that_carry_something(doc, body_h)
        return n

    hcp.render_paged = spy
    try:
        _print_card(wf_key, size, tmp_path)
    finally:
        hcp.render_paged = real
    return seen["painted"], seen["reached"]


def test_no_page_is_painted_that_no_block_reaches(qapp, tmp_path):
    """**FOUND ON THE SWEDISH GLOSSARY CARD, 2026-09-21.**

    `pageCount()` is derived from the document's HEIGHT, which includes the
    trailing space under the last block, so a document whose content ends
    inside page N can still report N+1. Measured: body 886.6 px, eleven pages
    end at 9752.8, the colophon (the document's last block) runs 9738.1 to
    9752.1 and fits by 0.7 px, and the document's height is 9774.7. ChromIQ
    painted a twelfth sheet carrying the header, the centred page number and a
    0.7 px sliver of a line box. A PDF text extractor reads the colophon on
    it, because the block's BOX crosses the boundary even though its glyphs do
    not, which is how `test_helpcard_sheets_in_every_language` caught it as a
    colophon-only sheet.

    `drop_orphan_tail` is the right answer to the neighbouring fault and
    cannot reach this one: it moves a BLOCK off a sheet, and no block was on
    the sheet to move.

    **THE GEOMETRY IS BUILT HERE RATHER THAN BORROWED FROM A CARD, because no
    card expresses it in English.** A first version of this test rendered
    every card at both page sizes and asserted the same thing; removing the
    fix left it GREEN, because the card that lands on the boundary is the
    SWEDISH glossary and the suite renders in English. A clean result over a
    population that cannot show the movement is not evidence. So the document
    is made to sit in exactly that bind: blocks that end just inside a page,
    and a bottom margin that pushes the document's height past it.

    MUTATION: drop the `pages_that_carry_something` clamp from `render_paged`
    and this goes red, and so does
    `test_helpcard_sheets_in_every_language::…[sv]`.
    """
    from PyQt6.QtCore import QSizeF
    from PyQt6.QtGui import QPdfWriter, QTextDocument
    from ui.pdf_layout import (pages_that_carry_something, render_paged,
                               settled_layout)

    page_w, page_h, header_h, footer_h = 600.0, 400.0, 40.0, 22.0
    body_h = page_h - header_h - footer_h            # 338.0

    def _doc(margin: float, lines: int):
        d = QTextDocument()
        d.setDocumentMargin(margin)
        d.setPageSize(QSizeF(page_w, body_h))
        d.setDefaultStyleSheet("p{margin:0;padding:0;font-size:14px}")
        d.setHtml("".join(f"<p>line {i}</p>" for i in range(lines)))
        settled_layout(d)
        return d

    # Find the line count whose content ends INSIDE page 2 while the
    # document's own height, margin included, runs past the end of page 2.
    # Measured rather than assumed: the search reports what it found.
    found = None
    for lines in range(2, 120):
        d = _doc(30.0, lines)
        lay = settled_layout(d)
        bottom = 0.0
        b = d.begin()
        while b.isValid():
            bottom = max(bottom, lay.blockBoundingRect(b).bottom())
            b = b.next()
        height = lay.documentSize().height()
        if bottom <= 2 * body_h and height > 2 * body_h and d.pageCount() > 2:
            found = (lines, round(bottom, 1), round(height, 1))
            break
    assert found, (
        "no line count put the content inside page 2 with the document taller "
        "than page 2, so this test cannot express the fault it guards")
    lines, bottom, height = found

    doc = _doc(30.0, lines)
    assert doc.pageCount() == 3, doc.pageCount()
    assert pages_that_carry_something(doc, body_h) == 2, (
        f"content ends at {bottom} and two pages end at {2 * body_h}")

    out = tmp_path / "trailing.pdf"
    w = QPdfWriter(str(out))
    w.setResolution(96)
    painted = render_paged(doc, w, page_w=page_w, page_h=page_h,
                           header_h=header_h, footer_h=footer_h)
    del w
    assert painted == 2, (
        f"{painted} sheets painted for content that ends at {bottom}, inside "
        f"page 2 (which ends at {2 * body_h}); the document's own height is "
        f"{height}, and that is the trailing margin, not content")


def test_the_clamp_can_only_ever_remove_an_empty_sheet(qapp, tmp_path):
    """THE CONTROL, and the one that matters: this clamp lowers a page count,
    and a page count lowered too far loses content silently. A card once
    printed four sheets with three sheets' worth of it missing.

    So every real card is asked the other way round: the sheets painted must
    still cover every block the document holds. This one is meaningful in any
    language, because it fails the moment the clamp is too eager anywhere.
    """
    from ui.dialogs.welcome_dialog import WORKFLOWS
    checked = 0
    for wf in WORKFLOWS:
        for size in _SIZES:
            painted, reached = _painted_vs_reached(wf["key"], size, tmp_path)
            assert painted >= reached, (
                f"{wf['key']}/{size}: content reaches {reached} sheets and "
                f"only {painted} were painted, so part of the card is gone")
            checked += 1
    assert checked >= 20, f"only {checked} card/size pairs measured"
