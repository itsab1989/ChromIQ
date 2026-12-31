"""Put freshly captured screenshots into the landing page (docs/index.html).

The page inlines every image as base64 webp, so there are no image files to
replace -- this rewrites the `src` of the ones we own and leaves the rest
alone. Run it after capture_readme_shots.py (parts "site", "charts" and "table", which
write ``<folder>/landing`` and ``pictures/8-i1io-table-light.png``; copy the
latter into the landing folder) or after capture_screens.py:

    source .venv/bin/activate
    # 1. shoot the landing set (its own framing, its own output folder)
    CHROMIQ_SHOTS_OUT=/tmp/landing CHROMIQ_SHOTS_CLEAN_PREVIEW=1 \
        python scripts/capture_screens.py
    # 2. splice it in (--only 1,2,5 renews just those places; the others stay)
    python scripts/splice_landing_shots.py /tmp/landing
    # 3. check, then commit docs/index.html

It refuses to write unless it finds exactly the 15 inline images it expects and
every one it is about to replace still carries the alt text written down here,
so a page that has been restructured fails loudly instead of being mangled.

Sebastian's brief:
  * the big hero shot: Create Chart **Guided**, as a dark/light pair the page
    swaps by the visitor's own theme (light mode gets the light one);
  * every other shot dark, and the Create Chart one among them **Manual**;
  * the Print Chart shot showing ChromIQ's own printing pipeline with the
    Canon PRO-300 selected and the print options visible — not the native
    macOS dialog;
  * the Measure shot showing the expected-vs-measured overlay;
  * Create Chart shots taken with the three Preferences ▸ Instrument Limits
    checkboxes off, so nothing is drawn over the sheet.

The scanner-profiling shot and the ChromIQ Patches shot are left exactly as
they are, and so are the two icon chips.
"""
import base64
import io
import pathlib
import re
import sys

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
LAND = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("/tmp/landing")
DOCS = ROOT / "docs"
PAGE = DOCS / "index.html"

# Document-order image index → (source, width, quality, how its alt text starts).
# The hero spans the 1140 px content column, so 2400 px covers a 2x screen; the
# step shots are declared width="760" and get 2000 px, comfortably over 2x.
EXPECTED = 15
PLAN = {
    1: ("01-create-chart-guided-dark.png",    2400, 92, "ChromIQ Create Chart tab"),
    2: ("01-create-chart-guided-light.png",   2400, 92, "ChromIQ Create Chart tab"),
    3: ("02-create-chart-manual-dark.png",    2000, 92, "The Manual create panel"),
    4: ("6-patch-set-editor-dark.png",        1400, 92, "The chart patch-set editor"),
    5: ("04-print-chart-postscript-dark.png", 2000, 92, "ChromIQ printing the chart"),
    6: ("06b-measure-overlay-dark.png",       2000, 92, "Measuring a chart"),
    7: ("07-build-profile-guided-dark.png",   2000, 92, "Building"),
    8: ("13-gamut-compare-dark.png",          2000, 92, "3D gamut volume"),
    9: ("8-i1io-table-light.png",             1600, 92, "ChromIQ driving an i1iO 2 table"),
}
KEEP = {0: "icon chip", 10: "verification report",
        11: "scanner profiling", 12: "ChromIQ Patches", 13: "Gamut Viewer",
        14: "icon chip"}

def encode(png: pathlib.Path, width: int, quality: int) -> tuple[str, int]:
    im = Image.open(png).convert("RGB")
    if im.width != width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=quality, method=6)
    raw = buf.getvalue()
    return base64.b64encode(raw).decode("ascii"), len(raw)


def main() -> int:
    plan = PLAN
    if "--only" in sys.argv:
        wanted = [int(v) for v in sys.argv[sys.argv.index("--only") + 1].split(",")]
        unknown = [v for v in wanted if v not in PLAN]
        if unknown:
            print(f"--only names places this script does not own: {unknown}")
            return 1
        plan = {i: PLAN[i] for i in wanted}
    if not LAND.is_dir():
        print(f"no landing set at {LAND} -- run capture_screens.py with "
              f"CHROMIQ_SHOTS_OUT={LAND} CHROMIQ_SHOTS_CLEAN_PREVIEW=1 first")
        return 1
    html = PAGE.read_text(encoding="utf-8")
    before = len(html)

    # Swap in the fresh screenshots.
    tags = list(re.finditer(r'<img[^>]*src="data:image/(?:png|webp);base64,([^"]+)"[^>]*>',
                            html))
    if len(tags) != EXPECTED:
        print(f"expected {EXPECTED} inline images, found {len(tags)}")
        return 1
    for i, (name, _w, _q, alt) in plan.items():
        if f'alt="{alt}' not in tags[i].group(0):
            print(f"image {i} is not the one expected (its alt should start {alt!r})")
            return 1
        src = LAND / name
        if not src.is_file():
            print(f"missing source for image {i}: {src}")
            return 1

    out, cursor, total = [], 0, 0
    for i, m in enumerate(tags):
        out.append(html[cursor:m.start()])
        tag = m.group(0)
        if i in plan:
            name, w, q, _alt = plan[i]
            src = LAND / name
            b64, nbytes = encode(src, w, q)
            tag = re.sub(r'src="data:image/(?:png|webp);base64,[^"]+"',
                         f'src="data:image/webp;base64,{b64}"', tag, count=1)
            total += nbytes
            print(f"  [{i}] {src.name:<38} -> {w}px q{q}  {nbytes/1024:6.0f} KB")
        else:
            print(f"  [{i}] kept: {KEEP.get(i, 'not asked for')}")
        out.append(tag)
        cursor = m.end()
    out.append(html[cursor:])
    new = "".join(out)

    PAGE.write_text(new, encoding="utf-8")
    print(f"\n  replaced {len(plan)} images, {total/1024:.0f} KB of webp")
    print(f"  page is now {len(new)/1024:.0f} KB (was {before/1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
