#!/bin/zsh
# Builds native/app/dist/AxiBridge Native.app from this checkout.
# The binary remembers this checkout as the place to find the engine (.venv and the
# axibridge package); set AXIBRIDGE_REPO to point it somewhere else.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
cargo build --release
APP="dist/AxiBridge Native.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp target/release/axibridge-native "$APP/Contents/MacOS/axibridge-native"
cp ../../launch/AxiBridge.app/Contents/Resources/AxiBridge.icns "$APP/Contents/Resources/AxiBridge.icns"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>CFBundleName</key>
	<string>AxiBridge Native</string>
	<key>CFBundleDisplayName</key>
	<string>AxiBridge Native</string>
	<key>CFBundleIdentifier</key>
	<string>local.axibridge.native</string>
	<key>CFBundleExecutable</key>
	<string>axibridge-native</string>
	<key>CFBundleIconFile</key>
	<string>AxiBridge.icns</string>
	<key>CFBundlePackageType</key>
	<string>APPL</string>
	<key>CFBundleShortVersionString</key>
	<string>0.1.0</string>
	<key>NSHighResolutionCapable</key>
	<true/>
	<key>LSMinimumSystemVersion</key>
	<string>12.0</string>
</dict>
</plist>
PLIST
echo "built $PWD/$APP"
