"""4.3.135: the smallest main window (900 x 672), all five tabs, every module,
all languages: nothing reaches over the divider, nothing leaves the window, and
no control is smaller than it needs to be."""
from __future__ import annotations

import html
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PyQt6.QtGui import QFontMetrics  # noqa: E402
from PyQt6.QtWidgets import (QAbstractButton, QAbstractScrollArea,  # noqa: E402
                             QAbstractSpinBox, QApplication, QComboBox,
                             QDialog, QGroupBox, QLabel, QLineEdit,
                             QPushButton, QScrollArea, QSplitter, QStyle,
                             QStyleOptionComboBox, QWidget)

from core.i18n import set_language, tr  # noqa: E402
from ui.light_styles import LIGHT_STYLESHEET  # noqa: E402
from ui.widgets import ButtonFontFilter  # noqa: E402

LANGS = ["en", "de", "fr", "es", "it", "nl", "pt", "sv", "no", "pl", "ru",
         "uk", "ja", "zh_CN"]
# the two that were cut worst, every day; all of them in the gate
EVERY = [x if x in ("ru", "uk") else pytest.param(x, marks=pytest.mark.slow)
         for x in LANGS]
LEAF = (QLabel, QAbstractButton, QComboBox, QAbstractSpinBox, QLineEdit)


@pytest.fixture
def language():
    yield set_language
    set_language("en")


@pytest.fixture
def buttons_as_in_the_app(qapp):
    """The app's own button font, which makes the buttons as wide as they are."""
    f = ButtonFontFilter(qapp)
    qapp.installEventFilter(f)
    yield
    qapp.removeEventFilter(f)


def _settle(rounds=4):
    app = QApplication.instance()
    # (no refit_log_panes here: the app does not call it either when only the
    # module changes, and it hid that the log had not given way)
    for _ in range(rounds * 10):    # (a column is shared out in a few steps)
        app.processEvents()


def _pages(folder, n=12, name="chart"):
    from PIL import Image
    out = []
    for i in range(1, n + 1):
        p = folder / f"{name}_{i:02d}.tif"
        Image.new("RGB", (60, 85), "white").save(p, dpi=(72, 72))
        out.append(p)
    return out


def _box(x, w):
    return QRect(x.mapTo(w, QPoint(0, 0)), x.size())


def _leaves(p):
    return [x for x in p.findChildren(QWidget)
            if isinstance(x, LEAF) and x.isVisible() and x.width() > 1
            and not isinstance(x.parent(), (QComboBox, QAbstractSpinBox))]


def _name(x):
    text = x.currentText() if isinstance(x, QComboBox) else getattr(
        x, "text", lambda: "")()
    return f"{type(x).__name__} {str(text)[:40]!r}"


def _scrolls_away(x, root):
    """Inside a scroll area, whose view decides what is seen of it."""
    p = x.parentWidget()
    while p is not None and p is not root:
        if isinstance(p, QAbstractScrollArea):
            return True
        p = p.parentWidget()
    return False


def _cut_by_its_holder(x, root):
    """The pixels of *x*'s height that a lower holder cuts away."""
    p, box = x.parentWidget(), None
    while p is not None and p is not root:
        if p.height() == 0 or isinstance(p.parentWidget(), QAbstractScrollArea):
            return 0                # put away, or it scrolls
        box = _box(x, p)
        if box.bottom() >= p.height():
            return box.bottom() + 1 - p.height()
        p = p.parentWidget()
    return 0


def _faults(tab):
    split = next((s for s in tab.findChildren(QSplitter) if s.isVisible()), None)
    left = split.widget(0) if split is not None else tab
    found = []
    if split is not None:
        right = split.widget(1)
        divider = right.geometry().left() - split.handleWidth()
        if left.geometry().right() >= divider:
            found.append(f"the left panel ends at {left.geometry().right()}, "
                         f"the divider stands at {divider}")
        for x in _leaves(left):
            seen = x.visibleRegion().boundingRect()
            if seen.width() and _box(x, split).left() + seen.right() >= divider:
                found.append(f"over the divider: {_name(x)}")
        for x in _leaves(right):
            r = _box(x, right)
            if (r.left() < 0 or r.right() >= right.width()) \
                    and not _scrolls_away(x, right):
                found.append(f"leaves the right side: {_name(x)} "
                             f"{r.left()}..{r.right()} of {right.width()}")
    for x in _leaves(left) + [g for g in left.findChildren(QGroupBox)
                              if g.isVisible() and g.height() > 0]:
        # (a number field's own sheet makes it 28 px everywhere, in any window)
        slack = 5 if isinstance(x, QAbstractSpinBox) else 1
        need = x.minimumSizeHint().height()
        if (x.height() + slack < need and x.maximumHeight() >= need
                and x.visibleRegion().boundingRect().height()):
            found.append(f"{_name(x)}: {x.height()} high, needs {need}")
    for x in _leaves(left):
        cut = _cut_by_its_holder(x, left)
        if cut > 3 and x.height() > 1:     # (3: the margin of an icon button)
            found.append(f"{_name(x)}: {cut} px cut at the bottom")
    for area in tab.findChildren(QScrollArea):
        # nothing brings back what such an area cuts at its right edge
        if (area.isVisible() and area.widget() is not None
                and area.horizontalScrollBarPolicy()
                == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
                and area.widget().width() > area.viewport().width()):
            found.append(f"{type(area).__name__}: {area.widget().width()} px "
                         f"in a view of {area.viewport().width()}")
    for area in left.findChildren(QScrollArea):
        if area.isVisible() and area.widget() is not None:
            high = min(area.widget().height(), 64)      # two rows
            if area.viewport().height() < high:
                found.append(f"{type(area).__name__}: a view of "
                             f"{area.viewport().height()} px on "
                             f"{area.widget().height()}")
    return found


@pytest.fixture
def window(qtbot, language, buttons_as_in_the_app, tmp_path):
    from core.settings import AppSettings
    from ui.main_window import MainWindow

    made = []

    def make(lang, size=(400, 300)):
        language(lang)
        s = AppSettings()
        s.set("custom_output_path", str(tmp_path / "out"))
        s.set("session_project", "")
        s.set("chartread_engine", "chromiq")
        s.set("calibration_mode", False)
        made.append(s)
        win = MainWindow(s)
        qtbot.addWidget(win)
        win.setStyleSheet(LIGHT_STYLESHEET)
        win.show()
        win.resize(*size)
        _settle()
        return win
    yield make
    for s in made:
        s.set("calibration_mode", False)


def _every_module(win):
    for i in range(win._tabs.count()):
        win._tabs.setCurrentIndex(i)
        tab = win._tabs.widget(i)
        _settle(2)
        for mode in ("guided", "manual", "import"):
            b = getattr(tab, f"_{mode}_btn", None)
            if b is None:
                if mode == "guided":
                    yield f"tab {i + 1}", tab
                continue
            if not (b.isVisible() and b.isEnabled()):
                continue
            b.click()
            _settle()
            yield f"tab {i + 1} {mode}", tab


@pytest.mark.parametrize("lang", EVERY)
def test_everything_is_whole_in_the_smallest_window(window, tmp_path, lang):
    win = window(lang)
    assert (win.width(), win.height()) == (900, 672)
    pages = _pages(tmp_path)
    for i in range(3):
        win._tabs.widget(i)._preview.load_tiff(pages)
    win._tabs.widget(2)._preview.set_measurement_progress(100.0)
    found, modules = [], 0
    for tag, tab in _every_module(win):
        modules += 1
        found += [f"{tag}: {f}" for f in _faults(tab)]
        view = getattr(tab, "_preview", None)
        if view is not None and view.isVisible():
            text = view._page_label
            prev, nxt = view._prev_btn, view._next_btn
            assert prev.isVisible() and nxt.isVisible(), tag
            assert (prev.geometry().right() < text.geometry().left()
                    and text.geometry().right() < nxt.geometry().left()), tag
            assert text.width() >= text.fontMetrics().horizontalAdvance(
                text.text()), tag
            for b, word in ((prev, tr("‹ Prev")), (nxt, tr("Next ›"))):
                if b.text() in "‹›":
                    word = word.strip("‹› ")
                    assert b.toolTip() == b.accessibleName() == word
    assert modules >= 9, modules
    assert not found, "\n".join(found)


@pytest.mark.parametrize("lang", EVERY)
def test_the_progress_keeps_clear_of_the_caption(qtbot, language, tmp_path, lang):
    """"Progress: 100.0%" ended 2 px before "CHART PREVIEW"."""
    from ui.tiff_preview import TiffPreview
    language(lang)
    v = TiffPreview()
    qtbot.addWidget(v)
    v.set_caption(tr("CHART PREVIEW"))
    v.load_tiff(_pages(tmp_path, 2, "A-project-with-quite-a-long-name-of-its-own"))
    v.show()
    head, forms = v._header, set()
    for pct in (0.0, 9.9, 100.0):
        v.set_measurement_progress(pct)
        for w in (316, 420, 700, 1100, 316):
            v.resize(w, 500)
            _settle(1)
            high = head.height()
            end = 8 + QFontMetrics(head._label_font()).horizontalAdvance(
                head.label_text())
            for lbl in (v._caption_lbl, v._filename_lbl):
                text = lbl.fontMetrics().horizontalAdvance(lbl.text())
                assert (w - text) / 2 - end >= 10, (pct, w, lbl.text())
            forms.add((w, not head.label_text()[0].isdigit()))
    # one form for each width, whatever the number is, and the words with room
    assert len(forms) == 4 and (1100, True) in forms and (316, False) in forms
    # the bar is as high as it is without the progress
    v.set_measurement_progress(None, tracking=False)
    _settle(1)
    assert head.height() == high
    assert v._filename_lbl.text() != ""


def test_the_words_come_back_on_the_page_buttons(window, tmp_path):
    """One change on the way out and one on the way back, never to and fro."""
    win = window("ru")
    win._tabs.setCurrentIndex(2)
    v = win._tabs.widget(2)._preview
    v.load_tiff(_pages(tmp_path))
    seen = []
    for w in (*range(900, 1100, 5), *range(1100, 895, -5)):
        win.resize(w, 700)
        _settle(1)
        seen.append(v._prev_btn.text() == "‹")
    changes = sum(a != b for a, b in zip(seen, seen[1:]))
    assert seen[0] and seen[-1] and not seen[40] and changes == 2, seen


@pytest.mark.parametrize("lang", EVERY)
@pytest.mark.parametrize("calibration", [False, True])
def test_the_names_of_the_tabs_are_whole(window, lang, calibration):
    win = window(lang)
    win._settings.set("calibration_mode", calibration)
    win._apply_calibration_mode()
    bar = win._tabs.tabBar()

    def widths():
        return [bar.tabRect(i).width() for i in range(bar.count())]
    for w in (900, 1000, 1440, 900):
        win.resize(w, 700)
        _settle(1)
        fm = QFontMetrics(bar._label_font())
        for i, wide in enumerate(widths()):
            assert fm.horizontalAdvance(bar.tabText(i)) <= wide - 16, (
                w, bar.tabText(i))
        assert sum(widths()) <= w
        if w == 1440:           # the usual window: five equal tabs, as ever
            assert len(set(widths())) == 1
    before = widths()
    bar.setCurrentIndex(4)
    _settle(1)
    assert widths() == before


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_live_preview_can_be_used_while_measuring_in_a_small_window(
        window, mode):
    """There it scrolls with the options, which a measurement locks."""
    win = window("en")
    win._tabs.setCurrentIndex(2)
    tab = win._tabs.widget(2)
    tab._switch_mode(mode)
    _settle()
    grp = tab._m_view_grp if mode == "manual" else tab._g_view_grp
    scroll = tab._m_scroll if mode == "manual" else tab._g_scroll
    options = tab._m_options if mode == "manual" else tab._g_options
    assert grp.isVisible() and scroll.isAncestorOf(grp)
    tab._set_settings_enabled(False)
    assert grp.isEnabled() and not options.isEnabled()
    tab._set_settings_enabled(True)
    win.resize(1440, 1000)
    _settle()
    assert grp.isVisible() and not scroll.isAncestorOf(grp)


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_live_preview_stands_at_the_same_place_from_either_side(
        window, monkeypatch, mode):
    """Its rows may wrap beside the options' scroll bar and ask for more height
    there. Its place is decided with the height it has when it stands
    (`_live_high`): the same window gives the same place, made smaller or
    larger, and the place does not change while nothing else does."""
    win = window("en")
    win._tabs.setCurrentIndex(2)
    tab = win._tabs.widget(2)
    tab._switch_mode(mode)
    view = tab._m_live_view if mode == "manual" else tab._g_view_wrap
    column = tab._m_column if mode == "manual" else tab._g_column
    real = type(view).sizeHint

    def hint(self=view):
        size = real(self)
        if column.indexOf(view) < 0:
            size.setHeight(size.height() + 40)      # wrapped
        return size
    monkeypatch.setattr(view, "sizeHint", hint)
    # as in a window that opened this low: it has never stood below them
    win.resize(1000, win.minimumHeight())
    _settle()
    tab._live_high = {}
    places = {}
    heights = list(range(win.minimumHeight(), 1000, 8))
    for high in heights + heights[::-1]:
        win.resize(1000, high)
        _settle(1)
        stands = column.indexOf(view) >= 0
        for _ in range(3):
            tab._share_the_column()
            _settle(1)
            assert (column.indexOf(view) >= 0) == stands, high
        places.setdefault(high, set()).add(stands)
    assert {len(x) for x in places.values()} == {1}, places
    assert places[heights[0]] == {False} and places[heights[-1]] == {True}


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_live_preview_is_measured_on_screen_only(window, mode):
    """Its height was taken once before the window was ever shown, much too
    large, and stayed: a window that opened low had it among the options where
    the same window, made smaller, had it below them."""
    win = window("en")
    win._tabs.setCurrentIndex(2)
    tab = win._tabs.widget(2)
    tab._switch_mode(mode)
    view = tab._m_live_view if mode == "manual" else tab._g_view_wrap
    column = tab._m_column if mode == "manual" else tab._g_column
    win.resize(1000, win.minimumHeight())
    _settle()
    assert column.indexOf(view) < 0, "the smallest window has no room for it"
    assert view.isVisible()
    assert tab._live_high[tab._stack.currentIndex()] == view.sizeHint().height()


@pytest.mark.parametrize("lang", EVERY)
def test_the_refinement_rows_keep_their_info_icon(window, lang):
    from ui.tooltip_button import TooltipButton
    win = window(lang)
    win._tabs.setCurrentIndex(2)
    tab = win._tabs.widget(2)
    for mode, row, box in (("guided", tab._refine_row, tab._refine_cb),
                           ("manual", tab._m_refine_row, tab._m_refine_cb)):
        tab._switch_mode(mode)
        up = row                # (its group waits for a chart)
        while not isinstance(up, QScrollArea):
            up.setVisible(True)
            up = up.parentWidget()
        box.setVisible(True)
        _settle()
        assert box.isVisible(), mode
        area = row.parentWidget()
        while not isinstance(area, QScrollArea):
            area = area.parentWidget()
        icon = row.findChild(TooltipButton)
        assert area.widget().width() <= area.viewport().width(), mode
        assert (_box(icon, area.viewport()).right()
                < area.viewport().width()), mode
        assert box.height() >= box.heightForWidth(box.width()), mode


@pytest.mark.parametrize("lang", LANGS)
def test_the_soft_proof_lists_are_whole(qtbot, language, lang):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.dialogs.softproof_dialog import SoftproofDialog
    language(lang)
    s = AppSettings()
    host = QWidget()
    qtbot.addWidget(host)
    host.setStyleSheet(LIGHT_STYLESHEET)        # the app's sizes
    d = SoftproofDialog(ArgyllRunner(s), s, host)
    d.show()
    _settle(1)
    for c in (d._source_combo, d._intent_combo, d._highlight_combo):
        opt = QStyleOptionComboBox()
        c.initStyleOption(opt)
        room = c.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, opt,
            QStyle.SubControl.SC_ComboBoxEditField, c).width()
        for i in range(c.count()):
            assert c.fontMetrics().horizontalAdvance(
                c.itemText(i)) <= room, c.itemText(i)
        column = c.parentWidget()
        assert _box(c, column).right() < column.width()
    for lbl in d._opt_labels:
        if lbl.wordWrap():
            assert lbl.height() >= lbl.heightForWidth(lbl.width()), lbl.text()
    box = d._paper_white_cb
    assert box.height() >= box.heightForWidth(box.width())


OTHERS = {"link": ("devicelink_dialog", "DeviceLinkDialog"),
          "apply link": ("devicelink_apply_dialog", "DeviceLinkApplyDialog"),
          "pictures": ("bw_pictures_dialog", "BwPicturesDialog"),
          "target": ("scanin_target_dialog", "ScaninTargetDialog"),
          "soft proof": ("softproof_dialog", "SoftproofDialog")}


@pytest.mark.parametrize("tool", ["verify", "editor", "new set", "link",
                                  "apply link", "target", "soft proof",
                                  "pictures"])
def test_an_open_window_takes_the_new_appearance(qapp, tmp_path, tool):
    """The same sheets as a window opened in the new appearance."""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.dialogs.ti2_relayout_dialog import (Ti2RelayoutDialog,
                                                _NewChartDialog)
    from ui.dialogs.tools_dialogs import VerifyAgainstReferenceDialog
    from ui.theme import _APPEARANCE_STYLE
    from ui.widgets import apply_themed_icons, reapply_groupbox_surface
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path / "out"))
    was = qapp.palette()

    def paint(mode):            # what `apply_appearance` does, for one window
        s.set("appearance", mode)
        qapp.setPalette(_APPEARANCE_STYLE[mode][1]())

    def build():
        if tool == "verify":
            return VerifyAgainstReferenceDialog(ArgyllRunner(s), s)
        if tool in OTHERS:
            import importlib
            module, name = OTHERS[tool]
            cls = getattr(importlib.import_module("ui.dialogs." + module), name)
            return cls(s) if tool in ("target", "pictures") else cls(ArgyllRunner(s), s)
        if tool == "editor":
            return Ti2RelayoutDialog(ArgyllRunner(s), s)
        return _NewChartDialog(tmp_path, s)

    def sheets(w):
        # (sorted: a scroll area's fades change places with what they lie on)
        return sorted((type(x).__name__, x.styleSheet(),
                       x.text() if isinstance(x, QLabel) else "")
                      for x in [w, *w.findChildren(QWidget)]
                      if not isinstance(x, (QComboBox, QAbstractSpinBox)))
    try:
        for old, new in (("light", "dark"), ("dark", "neutral"),
                         ("neutral", "light")):
            paint(old)
            w = build()
            before = sheets(w)
            paint(new)
            for x in [*w.findChildren(QWidget), w]:     # apply_theme's broadcast
                if callable(getattr(x, "set_appearance", None)):
                    x.set_appearance(new)
            apply_themed_icons(w)
            reapply_groupbox_surface(w)
            fresh = build()
            a, b = sheets(w), sheets(fresh)
            wrong = [(x, y) for x, y in zip(a, b) if x != y]
            assert len(a) == len(b) and not wrong, (old, new, wrong[:3])
            assert a != before
            w.deleteLater()
            fresh.deleteLater()
    finally:
        qapp.setPalette(was)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("calibration", [False, True])
def test_all_strips_read_names_the_button_it_has(
        tmp_path, qapp, monkeypatch, language, lang, calibration):
    """With averaging on, the text explained "Build Profile" while the button
    read "Go to Calibration & Profiling Tab"."""
    from tests.test_182_a_a_verification_writes_its_automatic_report import (
        _setup)
    s, fm, ctl, run, tab = _setup(tmp_path, qapp, tick=False)
    seen = {}

    def look(dlg):
        go = next(b for b in dlg.findChildren(QPushButton)
                  if b.objectName() == "primary")
        seen.update(text=dlg.findChildren(QLabel)[0].text(), name=go.text(),
                    tip=go.toolTip())
        return 0
    try:
        language(lang)
        s.set("calibration_mode", calibration)
        monkeypatch.setattr(tab, "_play_measurement_finished_once", lambda: None)
        monkeypatch.setattr(QDialog, "exec", look)
        tab._show_all_stripes_averaging_dialog()
        text = html.unescape(seen["text"])
        name = seen["name"].replace("&&", "&").replace("→", "").strip()
        assert f"<b>{name}</b>" in text, text
        assert tab._profile_tab_name() in seen["tip"]
        assert "{" not in text
        assert text.count("•") == 3
    finally:
        tab.deleteLater()


@pytest.mark.parametrize("lang", EVERY)
def test_a_tall_log_gives_way_before_the_controls(window, lang):
    """A window that was small from the start kept the log's usual height, and
    the two file rows of Check & Refine were cut at the bottom."""
    from ui.widgets import log_height_for_lines
    win = window(lang)
    found = []
    for tag, tab in _every_module(win):
        log = getattr(tab, "_log", None)
        if tag[:5] not in ("tab 3", "tab 4", "tab 5") or not log.isVisible():
            continue
        high = log_height_for_lines(log, 6)
        log.setMinimumHeight(high)
        log.setMaximumHeight(high)
        _settle()
        assert log.height() < high, tag
        found += [f"{tag}: {f}" for f in _faults(tab)]
    assert not found, "\n".join(found)
