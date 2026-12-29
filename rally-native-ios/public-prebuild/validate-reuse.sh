#!/usr/bin/env bash
set -euo pipefail
here="$(cd -- "$(dirname -- "$0")" && pwd)"
[[ $# == 1 && -d "$1" ]]
scratch="$(mktemp -d "${RUNNER_TEMP:-/tmp}/rally-reuse.XXXXXXXX")"
trap 'rm -rf -- "$scratch"' EXIT
start=$SECONDS
archive="$1/sdl-iphoneos.tar.gz"
if [[ ! -f "$archive" ]]; then
    bash "$here/build-sdl.sh" "$archive" 2>&1 | tee "$scratch/sdl.log"
    printf 'SDL prebuild: %ss, archive_bytes=%s\n' "$((SECONDS-start))" "$(wc -c < "$archive" | tr -d ' ')"
    for backend in 'Video drivers:.*uikit' 'Render drivers:.*metal' 'Audio drivers:.*coreaudio' 'Joystick drivers:.*hidapi.*mfi'; do
        grep -E "$backend" "$scratch/sdl.log" >/dev/null
    done
else
    printf 'SDL cache hit: archive_bytes=%s\n' "$(wc -c < "$archive" | tr -d ' ')"
fi
shasum -a 256 "$archive"
mkdir "$scratch/dependency"
tar -xzf "$archive" -C "$scratch/dependency"
export SEGARALLY_PREBUILT_SDL
SEGARALLY_PREBUILT_SDL="$(bash "$here/check-sdl.sh" "$scratch/dependency")"
printf 'SDL static library: %s bytes\n' "$(wc -c < "$scratch/dependency/lib/libSDL3.a" | tr -d ' ')"
xcodebuild -version
xcrun --sdk iphoneos --show-sdk-version
xcrun --sdk iphoneos --show-sdk-build-version
start=$SECONDS
bash "$here/../source-check.sh" 2>&1 | tee "$scratch/reuse.log"
if grep -Eq '(CompileC|Libtool).*in target .SDL3-static.' "$scratch/reuse.log"; then
    echo 'Unexpected rebuild of SDL in consumption test' >&2
    exit 1
fi
printf 'SDL reuse fixture and regressions: %ss\n' "$((SECONDS-start))"
