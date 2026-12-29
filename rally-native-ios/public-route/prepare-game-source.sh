#!/usr/bin/env bash
set -euo pipefail
base="$(cd -- "$(dirname -- "$0")/.." && pwd)"
stage="$RUNNER_TEMP/rally-native-owner-${GITHUB_RUN_ID}"
umask 077
mkdir "$stage"
fetch() {
    git init -q "$3"
    git -C "$3" fetch -q --depth 1 "https://github.com/$1.git" "$2"
    git -C "$3" checkout -q --detach FETCH_HEAD
    test "$(git -C "$3" rev-parse HEAD)" = "$2"
}
fetch LaurentGarcia/sega-rally-recomp e258a2d0a17cc6713082198e5b83db2cfe3ae93c "$stage/source"
cd "$stage/source"
fetch libsdl-org/SDL fa2c02bb6e21974a89ea9824bc53c9932abe5f9c extern/sdl3
fetch ocornut/imgui f1cc2ae15e53a861a874c3034aae6798fde194ab extern/imgui
fetch ip7z/7zip 0766b733fe3e06dd2a7f9a3cfbf2108ac73abd17 extern/lzma
git apply --check "$base/rally-ios-motion.patch"
sdkbuild="$(xcrun --sdk iphoneos --show-sdk-build-version)"
test "$sdkbuild" = 22F76
xcodebuild -version
