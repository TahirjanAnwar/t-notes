#!/bin/bash
# Builds ET-Notes.app and the .dmg on a Mac, with Python 3.11 from python.org (it runs on macOS 10.9+).
#   bash tools/build_mac.sh arm64    -> dist-arm64/ET-Notes-mac-AppleSilicon.dmg   (macOS 11 and newer)
#   bash tools/build_mac.sh x86_64   -> dist-x86_64/ET-Notes-mac-Intel.dmg         (macOS 10.15 and newer)
# On an Apple Silicon Mac the Intel build runs under Rosetta. GitHub runs this for every release. Made from
# Terjiman's tools/build_mac.sh (the icon-service check and the hang report come from there).
set -euo pipefail
cd "$(dirname "$0")/.."
ARCH="${1:-$(uname -m)}"
PYTHON="${PYTHON:-/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11}"
case "$ARCH" in
  arm64)  NAME=AppleSilicon; MINOS=11.0 ;;
  x86_64) NAME=Intel;        MINOS=10.15 ;;
  *) echo "Give arm64 or x86_64"; exit 1 ;;
esac
run() { arch -"$ARCH" "$@"; }

VENV="venv-$ARCH"
rm -rf "$VENV" "build-$ARCH" "dist-$ARCH"
run "$PYTHON" -m venv "$VENV"
run "$VENV/bin/python" -m pip install --quiet --upgrade pip
run "$VENV/bin/python" -m pip install --quiet -r requirements-mac.txt

finished() {   # finished SECONDS PID [quiet]: the exit code of PID, or 124 if it still ran after SECONDS (then ended)
  local limit="$1" pid="$2" waited=0
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$waited" -ge "$limit" ]; then
      if [ "${3:-}" != quiet ]; then
        echo "Still running after $limit seconds. Where its main thread waits (macOS 'sample'):"
        sample "$pid" 3 -file "build-$ARCH/hang.txt" >/dev/null 2>&1 ||
          sudo -n sample "$pid" 3 -file "build-$ARCH/hang.txt" >/dev/null 2>&1 || echo "(sample failed)"
        awk '/^Call graph:/ {on=1; next} on && /^ +[0-9]+ Thread_/ {n++; if (n == 2) exit} on {print}' \
          "build-$ARCH/hang.txt" > "build-$ARCH/hang-main.txt" 2>/dev/null || true     # the main thread
        cut -c1-260 "build-$ARCH/hang-main.txt" | head -220 || true
      fi
      kill -9 "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
      return 124
    fi
    sleep 1
    waited=$((waited + 1))
  done
  wait "$pid"
}
mkdir -p "build-$ARCH"

# When a Qt window first becomes active, Qt asks macOS's icon service for an icon. On GitHub's Intel Mac that service
# may never answer, and then every Qt window waits forever (Terjiman found it on 2026-11-30; real Macs and GitHub's
# Apple Silicon Mac answer at once). So first a 30-second check that it answers (and draws: on 2026-12-09 it handed
# out an icon but never drew it). Without it, the checks leave out real windows and the pictures are made with Qt's
# offscreen mode, which needs no window server and still renders every window with the app's own Qt, fonts and texts.
ICONS=0
arch -"$ARCH" "$VENV/bin/python" -c '
import AppKit
icon = AppKit.NSWorkspace.sharedWorkspace().iconForFileType_("txt")
try:
    icon.CGImageForProposedRect_context_hints_(None, None, None)
except Exception:
    icon.TIFFRepresentation()
' &
finished 30 $! quiet || ICONS=$?
case "$ICONS" in
  0)   PLATFORM=cocoa; export TNOTES_REAL_WINDOWS=1 ;;
  124) echo "macOS's icon service doesn't answer on this Mac: checks without real windows, pictures offscreen."
       PLATFORM=offscreen; export TNOTES_REAL_WINDOWS=0 ;;
  *)   echo "ICON SERVICE CHECK FAILED (exit code $ICONS)"; exit 1 ;;
esac

echo "== checks"
run "$VENV/bin/python" tools/check_store.py
arch -"$ARCH" "$VENV/bin/python" tools/check_mac.py &
finished 300 $! || { echo "CHECK_MAC FAILED"; exit 1; }
QT_QPA_PLATFORM=offscreen arch -"$ARCH" "$VENV/bin/python" tools/check_draw.py "build-$ARCH/check-draw" &
finished 600 $! || { echo "CHECK_DRAW FAILED"; exit 1; }

echo "== build"
export MACOSX_DEPLOYMENT_TARGET="$MINOS"
run "$VENV/bin/python" -m PyInstaller tnotes.spec --noconfirm --distpath "dist-$ARCH" --workpath "build-$ARCH"
codesign --force --deep --sign - "dist-$ARCH/ET-Notes.app"      # ad-hoc: Apple Silicon only runs signed code
run "$VENV/bin/python" tools/mac_min_version.py "dist-$ARCH/ET-Notes.app" "$ARCH" "$MINOS"

echo "== the built app draws its windows (sample data, in a test folder)"
APP="dist-$ARCH/ET-Notes.app"
SHOTS="$PWD/dist-$ARCH/screenshots"
export T_NOTES_HOME="$PWD/build-$ARCH/home"
PICTURES=$(( $(ls locales/*.json | wc -l) + 2 * 10 ))   # the window in every language; 10 more in English and Uyghur

shots() {   # shots PLATFORM: true when the app made every picture and quit within 3 minutes
  rm -rf "$SHOTS" "$T_NOTES_HOME"
  QT_QPA_PLATFORM="$1" arch -"$ARCH" "$APP/Contents/MacOS/ET-Notes" --screenshot "$SHOTS" &
  finished 180 $! && [ "$(ls "$SHOTS" 2>/dev/null | grep -c '\.png$')" -eq "$PICTURES" ]
}

if ! shots "$PLATFORM"; then
  # Only a wait for the icon service (in the main thread printed above) is this Mac's problem rather than the app's.
  if [ "$PLATFORM" = cocoa ] && grep -q "(in IconServices)" "build-$ARCH/hang-main.txt" 2>/dev/null; then
    echo "The app waited for macOS's icon service, which doesn't answer on this Mac: now with Qt's offscreen mode."
    PLATFORM=offscreen
    if ! shots "$PLATFORM"; then
      echo "SCREENSHOTS FAILED ($PLATFORM)"; cat "$T_NOTES_HOME/t-notes.log" || true; exit 1
    fi
  else
    echo "SCREENSHOTS FAILED ($PLATFORM)"; cat "$T_NOTES_HOME/t-notes.log" || true; exit 1
  fi
fi
echo "All $PICTURES pictures made ($PLATFORM):"
ls "$SHOTS"
if grep -E "Traceback|Error" "$T_NOTES_HOME/t-notes.log"; then
  echo "ERRORS IN THE LOG"; cat "$T_NOTES_HOME/t-notes.log"; exit 1
fi

echo "== the .dmg: the app and a link to Applications, to drag it there"
STAGE="build-$ARCH/dmg"
rm -rf "$STAGE" && mkdir -p "$STAGE"
cp -R "dist-$ARCH/ET-Notes.app" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
for attempt in 1 2 3; do       # hdiutil sometimes reports "Resource busy" on build machines
  if hdiutil create -volname "ET-Notes" -srcfolder "$STAGE" -ov -format UDZO "dist-$ARCH/ET-Notes-mac-$NAME.dmg"; then
    break
  fi
  [ "$attempt" = 3 ] && exit 1
  sleep 10
done
echo "Built dist-$ARCH/ET-Notes-mac-$NAME.dmg"
