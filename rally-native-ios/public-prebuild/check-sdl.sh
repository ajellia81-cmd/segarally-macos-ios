#!/usr/bin/env bash
set -euo pipefail
# Preflight the already extracted package before invoking any ROM step.
[[ $# == 1 && -d "$1" ]]
prefix="$(cd -- "$1" && pwd)"
pin=fa2c02bb6e21974a89ea9824bc53c9932abe5f9c
test "$(cat "$prefix/rally-sdl-revision.txt")" = "$pin"
test "$(cat "$prefix/rally-xcode.txt")" = "$(xcodebuild -version)"
test "$(cat "$prefix/rally-sdk.txt")" = "$(xcrun --sdk iphoneos --show-sdk-build-version)"
test -f "$prefix/lib/cmake/SDL3/SDL3Config.cmake"
test "$(xcrun lipo -archs "$prefix/lib/libSDL3.a")" = arm64
# Reject a simulator or desktop archive even if its architecture is arm64.
scratch="$(mktemp -d "${RUNNER_TEMP:-/tmp}/rally-sdl-platform.XXXXXXXX")"
trap 'rm -rf -- "$scratch"' EXIT
(cd "$scratch" && xcrun ar -x "$prefix/lib/libSDL3.a")
first_object="$(find "$scratch" -type f -name '*.o' -print -quit)"
test -n "$first_object"
xcrun vtool -show-build "$first_object" | awk '
    /platform/ { seen++; if ($2 != "IOS") wrong++ }
    /minos/ { minimum++; if ($2 !~ /^15[.]0([.]0)?$/) wrong++ }
    END { exit !(seen && minimum && !wrong) }'
printf '%s\n' "$prefix/lib/cmake/SDL3"
