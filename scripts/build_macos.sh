#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_NAME="AndroidRetrace"

cd "$ROOT_DIR"

PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="python3"
fi

export PYINSTALLER_CONFIG_DIR="${ROOT_DIR}/.pyinstaller-cache"

"$PYTHON_BIN" -m PyInstaller --clean --noconfirm "${APP_NAME}.spec"

DMG_DIR="dist/dmg-root"
DMG_PATH="dist/${APP_NAME}-macos.dmg"
ZIP_PATH="dist/${APP_NAME}-macos.zip"

rm -rf "$DMG_DIR" "$DMG_PATH" "$ZIP_PATH"
mkdir -p "$DMG_DIR"
cp -R "dist/${APP_NAME}.app" "$DMG_DIR/"

if hdiutil create \
    -volname "$APP_NAME" \
    -srcfolder "$DMG_DIR" \
    -ov \
    -format UDZO \
    "$DMG_PATH"; then
  echo "macOS dmg: $DMG_PATH"
else
  echo "DMG creation failed; creating zip instead."
  ditto -c -k --keepParent "dist/${APP_NAME}.app" "$ZIP_PATH"
  echo "macOS zip: $ZIP_PATH"
fi

echo "macOS app: dist/${APP_NAME}.app"
