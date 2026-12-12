#!/bin/zsh
# Build the HEADLESS ArgyllCMS that ChromIQ's TEST SUITE uses on macOS (never shipped).
#
#   scripts/build_headless_argyll.sh <Argyll_VX.Y.Z_src.zip | extracted Argyll_VX.Y.Z dir>
#       [--official DIR]   the installed Argyll bin to check against (default /Applications/Argyll/bin)
#       [--prefix DIR]     install root (default ~/Library/Application Support/ChromIQ-dev/argyll-headless)
#       [--ports N]        launches for the WindowServer port check (default 200, 0 = skip)
#       [--allow-unknown-source]  build a zip whose sha256 is not in KNOWN below
#
# Why: every launch of a stock macOS Argyll tool that includes ui.h creates an NSApplication,
# and WindowServer keeps one Mach port per launch for ever; a gate launches Argyll tens of
# thousands of times and the GUI session dies near ~306k ports. native/argyll_headless/
# ui_headless.patch builds the tools without the NSApplication (provenance and AGPLv3 notes
# in that file). The app itself always uses the user's installed Argyll.
#
# Steps: verify the source, extract into a temp folder, apply Homebrew's Jamtop adjustments
# (homebrew_jamtop.patch) and the headless patch, build with jam (Homebrew's, from the
# argyll-cms keg; the libraries are argyll-cms's own Homebrew dependencies), install bin/ and
# ref/ into <prefix>/<version>, run scripts/check_headless_argyll.py (byte identity against
# the official tools + port delta), and write <prefix>/<version>/stamp.json. The suite
# (tests/argyll_env.py) uses the build only when the stamp says every check passed and its
# version equals the installed Argyll's.
set -eu
setopt pipefail

REPO=${0:A:h:h}
PATCHES=$REPO/native/argyll_headless
OFFICIAL=/Applications/Argyll/bin
PREFIX="$HOME/Library/Application Support/ChromIQ-dev/argyll-headless"
PORTS=200
ALLOW_UNKNOWN=0
# sha256 of official source zips (the hashes Homebrew's argyll-cms formula pins)
typeset -A KNOWN
KNOWN[3.5.0]=f8576ce5589fd15620abb73ff049ea31f55ddbd1bba6d1ffa87452658e7bc85f

SRC=""
while (( $# )); do
  case $1 in
    --official) OFFICIAL=$2; shift 2 ;;
    --prefix) PREFIX=$2; shift 2 ;;
    --ports) PORTS=$2; shift 2 ;;
    --allow-unknown-source) ALLOW_UNKNOWN=1; shift ;;
    -h|--help) sed -n '2,22p' $0; exit 0 ;;
    *) SRC=$1; shift ;;
  esac
done
[[ -n $SRC && -e $SRC ]] || { echo "usage: $0 <Argyll source zip or folder> [options]" >&2; exit 2; }
[[ $(uname) == Darwin ]] || { echo "macOS only: other platforms need no headless build" >&2; exit 2; }
command -v jam >/dev/null || { echo "jam not found (brew install argyll-cms provides /opt/homebrew/bin/jam)" >&2; exit 2; }

WORK=$(mktemp -d "${TMPDIR:-/tmp}/chromiq-headless-argyll-build-XXXXXX")
NEW=""
trap 'rm -rf "$WORK"; [[ -n $NEW ]] && rm -rf "$NEW"' EXIT

if [[ -f $SRC ]]; then
  SRC_HASH=$(shasum -a 256 "$SRC" | cut -d' ' -f1)
  SRC_KIND=zip
  ditto -x -k "$SRC" "$WORK/x"
  TREE=$(print -l "$WORK"/x/Argyll_V*(/N) | head -1)
else
  # a folder: hash every file (path + content) so the stamp still names exactly what was built
  SRC_HASH=$(cd "$SRC" && find . -type f -print0 | sort -z | xargs -0 shasum -a 256 | shasum -a 256 | cut -d' ' -f1)
  SRC_KIND=tree
  mkdir -p "$WORK/x" && cp -R "$SRC" "$WORK/x/src"
  TREE=$WORK/x/src
fi
[[ -d $TREE/numlib ]] || { echo "not an Argyll source tree: $TREE" >&2; exit 2; }
VERSION=$(sed -n 's/^# *define ARGYLL_VERSION_STR "\(.*\)"/\1/p' "$TREE/h/aconfig.h")
[[ -n $VERSION ]] || { echo "no ARGYLL_VERSION_STR in h/aconfig.h" >&2; exit 2; }
echo "Argyll $VERSION source ($SRC_KIND sha256 $SRC_HASH)"
if [[ $SRC_KIND == zip && ${KNOWN[$VERSION]:-} != $SRC_HASH && $ALLOW_UNKNOWN == 0 ]]; then
  echo "REFUSED: sha256 is not the known official one for $VERSION (${KNOWN[$VERSION]:-none known})." >&2
  echo "Check the download, add its hash to KNOWN, or pass --allow-unknown-source." >&2
  exit 3
fi

cd "$TREE"
rm -rf jpeg png tiff zlib            # as Homebrew does: use the Homebrew libraries
patch -p1 < "$PATCHES/homebrew_jamtop.patch"
patch -p1 < "$PATCHES/ui_headless.patch"
export CPATH=/opt/homebrew/opt/openssl@4/include:/opt/homebrew/include
export LIBRARY_PATH=/opt/homebrew/opt/openssl@4/lib:/opt/homebrew/lib
export NUMBER_OF_PROCESSORS=${NUMBER_OF_PROCESSORS:-8}
sh makeall.sh > "$WORK/build.log" 2>&1 || { tail -40 "$WORK/build.log"; echo "BUILD FAILED" >&2; exit 4; }
sh makeinstall.sh >> "$WORK/build.log" 2>&1 || { tail -40 "$WORK/build.log"; echo "INSTALL FAILED" >&2; exit 4; }
[[ -x $TREE/bin/targen ]] || { echo "build produced no bin/targen" >&2; exit 4; }

DEST="$PREFIX/$VERSION"
NEW="$PREFIX/.$VERSION.new"
rm -rf "$NEW"; mkdir -p "$NEW"
cp -R "$TREE/bin" "$NEW/bin"
cp -R "$TREE/ref" "$NEW/ref"
# Tools that open windows or talk to real instruments stay the OFFICIAL ones
# (links), as tests/argyll_env.py::OFFICIAL_ONLY says.
for t in dispcal dispread dispwin specplot spotread chartread ccxxmake illumread oeminst; do
  if [[ -e $OFFICIAL/$t ]]; then rm -f "$NEW/bin/$t"; ln -s "$OFFICIAL/$t" "$NEW/bin/$t"; fi
done

OFFICIAL_VERSION=$("$OFFICIAL/targen" 2>&1 | sed -n 's/.*Version \([0-9.]*\).*/\1/p' | head -1 || true)
echo "checking against $OFFICIAL (Argyll ${OFFICIAL_VERSION:-unknown})"
set +e
python3 -I "$REPO/scripts/check_headless_argyll.py" --headless "$NEW/bin" \
    --official "$OFFICIAL" --ports "$PORTS" --json "$NEW/checks.json"
CHECK_RC=$?
set -e

python3 -I - "$NEW" "$VERSION" "$SRC_KIND" "$SRC_HASH" "$OFFICIAL" "${OFFICIAL_VERSION:-}" "$PATCHES" <<'PY'
import hashlib, json, sys, time, platform
from pathlib import Path
new, version, kind, src_hash, official, off_version, patches = sys.argv[1:]
cj = Path(new) / "checks.json"
checks = (json.loads(cj.read_text(encoding="utf-8")) if cj.is_file()
          else {"passed": False, "why": "the check script wrote no result"})

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
stamp = {
    "version": version,
    "source": {"kind": kind, "sha256": src_hash},
    "patches": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(Path(patches).glob("*.patch"))},
    # what the suite compares before it trusts this build (tests/argyll_env.py)
    "checked_against": {"bin": str(Path(official).resolve()), "version": off_version,
                        "sha256": {t: sha(Path(official) / t)
                                   for t in ("targen", "colprof", "printtarg")}},
    "checks": checks,
    "checks_passed": bool(checks.get("passed")) and off_version == version,
    "built": time.strftime("%Y-%m-%d %H:%M:%S"),
    "macos": platform.mac_ver()[0], "arch": platform.machine(),
}
(Path(new) / "stamp.json").write_text(json.dumps(stamp, indent=2) + "\n",
                                      encoding="utf-8")
print("stamp: checks_passed =", stamp["checks_passed"])
PY

rm -rf "$DEST"; mv "$NEW" "$DEST"; NEW=""
echo "installed: $DEST"
[[ $CHECK_RC == 0 ]] || { echo "CHECKS FAILED: the suite will NOT use this build (see $DEST/stamp.json)" >&2; exit 5; }
echo "the suite will use $DEST/bin while the installed Argyll is $VERSION"
