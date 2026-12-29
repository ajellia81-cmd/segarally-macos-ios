#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
    printf 'Usage: %s UPSTREAM_CHECKOUT PRIVATE_ROM_ZIP NEW_BUILD_NAME\n' "$0" >&2
    exit 2
fi
if [[ "$(uname -s)" != Darwin ]] || ! xcrun --sdk iphoneos --show-sdk-path >/dev/null; then
    printf 'This build needs macOS with the iPhoneOS SDK.\n' >&2
    exit 1
fi
patch_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
rom_dir="$(cd -- "$(dirname -- "$2")" && pwd)"
rom="$rom_dir/$(basename -- "$2")"
git_root="$(git -C "$1" rev-parse --show-toplevel)"
name="$3"
[[ -f "$rom" && "$name" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]]
cd -- "$git_root"
[[ "$(git rev-parse HEAD)" == e258a2d0a17cc6713082198e5b83db2cfe3ae93c ]]
if git apply --check "$patch_dir/rally-ios-motion.patch"; then
    git apply "$patch_dir/rally-ios-motion.patch"
elif ! git apply --reverse --check "$patch_dir/rally-ios-motion.patch"; then
    printf 'Cannot apply motion patch to this checkout.\n' >&2
    exit 1
fi
umask 077
out="build/$name"
python3 scripts/segarally_ios.py --roms "$rom" --output "$out" \
    --graphics metal --unsigned-ipa --bundle-id com.segarally.native.ios
app="$out/unsigned/Payload/Sega Rally Native.app"
ipa="$out/SegaRallyNative-unsigned.ipa"
install -m 600 "$patch_dir/Daytona-LICENSE.txt" "$app/Daytona-motion-LICENSE.txt"
ditto -c -k --norsrc --noextattr --noqtn --keepParent "$out/unsigned/Payload" "$out/with-notice.ipa"
mv -- "$out/with-notice.ipa" "$ipa"
unzip -tq "$ipa"
python3 - "$app/Info.plist" <<'PY'
import plistlib, sys
with open(sys.argv[1], 'rb') as stream:
    info = plistlib.load(stream)
assert info['CFBundleIdentifier'] == 'com.segarally.native.ios'
assert info['CFBundleDisplayName'] == 'Sega Rally Native'
assert info['CADisableMinimumFrameDurationOnPhone'] is True
assert info['CFBundleIcons']['CFBundlePrimaryIcon']['CFBundleIconName'] == 'AppIcon'
PY
printf 'Private IPA: %s/%s\n' "$git_root" "$ipa"
