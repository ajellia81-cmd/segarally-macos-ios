#!/usr/bin/env bash
set -euo pipefail
patch="$(cd -- "$(dirname -- "$0")" && pwd)/rally-ios-motion.patch"
scratch="$(mktemp -d "${RUNNER_TEMP:-/tmp}/rally-ios-source.XXXXXXXX")"
trap 'rm -rf -- "$scratch"' EXIT
fetch() {
    git init -q "$3"
    git -C "$3" fetch -q --depth 1 "https://github.com/$1.git" "$2"
    git -C "$3" checkout -q --detach FETCH_HEAD
    test "$(git -C "$3" rev-parse HEAD)" = "$2"
}
fetch LaurentGarcia/sega-rally-recomp e258a2d0a17cc6713082198e5b83db2cfe3ae93c "$scratch/source"
cd "$scratch/source"
git apply --check "$patch"
git apply "$patch"
fetch libsdl-org/SDL fa2c02bb6e21974a89ea9824bc53c9932abe5f9c extern/sdl3
fetch ocornut/imgui f1cc2ae15e53a861a874c3034aae6798fde194ab extern/imgui
fetch ip7z/7zip 0766b733fe3e06dd2a7f9a3cfbf2108ac73abd17 extern/lzma
xcodebuild -version
xcrun --sdk iphoneos --show-sdk-version
cmake -S platform/segarally -B "$scratch/source/build/iphoneos-fixture" -G Xcode \
    -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_SYSROOT=iphoneos \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=15.0 -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DSEGARALLY_FRONTEND_COMPILE_ONLY=ON -DSEGARALLY_NATIVE_METAL=ON \
    -DSEGARALLY_SOUND=ON -DSEGARALLY_INPUT_RECORDING=OFF -DSEGARALLY_IOS_SIGNING=OFF \
    -DSEGARALLY_IOS_BUNDLE_ID=com.segarally.native.ios
cmake --build "$scratch/source/build/iphoneos-fixture" --config Release --target segarally_frontend_compile --parallel 3
python3 - "$scratch/source/build/iphoneos-fixture" <<'PY'
from pathlib import Path
import plistlib, sys
root = Path(sys.argv[1])
apps = list(root.rglob("segarally_frontend_compile.app"))
assert len(apps) == 1, apps
app, = apps
with (app / "Info.plist").open("rb") as file:
    info = plistlib.load(file)
assert info["CFBundleIdentifier"] == "com.segarally.native.ios"
assert info["CFBundleDisplayName"] == "Sega Rally Native"
assert info["CADisableMinimumFrameDurationOnPhone"]
assert not (app / "assets").exists()
assert (app / info["CFBundleExecutable"]).is_file()
print("ROM-free iPhoneOS app fixture linked. No game data or playable package was produced.")
PY
