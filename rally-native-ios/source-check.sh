#!/usr/bin/env bash
set -euo pipefail
here="$(cd -- "$(dirname -- "$0")" && pwd)"
patch="$here/rally-ios-motion.patch"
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
start=$SECONDS
cmake -S platform/segarally -B "$scratch/source/build/iphoneos-fixture" -G Xcode \
    -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_SYSROOT=iphoneos \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=15.0 -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DSEGARALLY_FRONTEND_COMPILE_ONLY=ON -DSEGARALLY_INSTRUCTION_BOUNDARY_HOOK=ON -DSEGARALLY_NATIVE_METAL=ON \
    -DSEGARALLY_SOUND=ON -DSEGARALLY_INPUT_RECORDING=OFF -DSEGARALLY_IOS_SIGNING=OFF \
    -DSEGARALLY_IOS_BUNDLE_ID=com.segarally.native.ios
printf 'Fixture configure: %ss\n' "$((SECONDS-start))"
start=$SECONDS
cmake --build "$scratch/source/build/iphoneos-fixture" --config Release --target segarally_frontend_compile --parallel 3
printf 'Fixture compile/link: %ss\n' "$((SECONDS-start))"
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
print("Fixture app file bytes:", sum(p.stat().st_size for p in app.rglob("*") if p.is_file()))
print("ROM-free iPhoneOS app fixture linked. No game data or playable package was produced.")
PY

if [[ -n "${SEGARALLY_PREBUILT_SDL:-}" ]]; then
    for name in fixture geo_fixture pair_fixture; do
        xcrun clang++ -std=c++20 -O2 -Isrc -Isrc/app/rally_motion             "$here/public-prebuild/tests/$name.cpp" src/runtime/geo.cpp -o "$scratch/$name"
        "$scratch/$name"
    done
    # The host SDK's libc++ disables floating from_chars. Replace the test's
    # reference conversion with independently specified IEEE-754 values.
    python3 - tests/test_segarally_display_preferences_ios.cpp "$scratch/parser-fixture.cpp" <<'END_PARSER_FIXTURE'
import sys
from pathlib import Path
s=Path(sys.argv[1]).read_text()
a=s.index('    for(const auto *text:{"0","-0"')
b=s.index('    uint32_t state=',a)
s=s[:a]+"""    const char *texts[]={"0","-0",".5","0.5","1.","5e-1","1e-40","1.40129846e-45","3.40282347e38"};
    const uint32_t bits[]={0x0,0x80000000,0x3f000000,0x3f000000,0x3f800000,0x3f000000,0x116c2,0x1,0x7f7fffff};
    for(unsigned i=0;i<sizeof(bits)/sizeof(*bits);++i) {
        float value=0;
        check(dp::parse_float(texts[i],value));
        check(std::bit_cast<uint32_t>(value)==bits[i]);
    }
"""+s[b:]
Path(sys.argv[2]).write_text(s)
END_PARSER_FIXTURE
    for item in "$here/public-prebuild/tests/resolution.cpp" "$scratch/parser-fixture.cpp"; do
        xcrun clang++ -std=c++20 -O2 -DSEGARALLY_IOS=1 -Isrc             -Iextern/sdl3/include "$item" -o "$scratch/resolution-test"
        "$scratch/resolution-test"
    done
    xcrun clang++ -std=c++20 -O2 -Isrc "$here/public-prebuild/tests/phone_feedback.cpp" -o "$scratch/phone-feedback"
    "$scratch/phone-feedback"
    echo 'Synthetic geometry, cadence, resolution, and haptics regressions passed.'
fi
