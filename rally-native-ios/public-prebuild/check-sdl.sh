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
# Check the actual Mach-O platform of the core SDL translation unit.
scratch="$(mktemp -d "${RUNNER_TEMP:-/tmp}/rally-sdl-platform.XXXXXXXX")"
trap 'rm -rf -- "$scratch"' EXIT
member="$(xcrun ar -t "$prefix/lib/libSDL3.a" | awk '/^SDL[.]o$/ { print; exit }')"
test "$member" = SDL.o || { echo "Missing core SDL.o in archive" >&2; exit 1; }
xcrun ar -p "$prefix/lib/libSDL3.a" "$member" > "$scratch/SDL.o"
xcrun otool -l "$scratch/SDL.o" > "$scratch/load-commands.txt"
if ! awk '
    $1=="platform" { seen++; if (toupper($2) != "IOS" && $2 != "2") wrong++ }
    $1=="minos" { minimum++; if ($2 !~ /^15[.]0([.]0)?$/) wrong++ }
    END { exit !(seen && minimum && !wrong) }' "$scratch/load-commands.txt"; then
    cat "$scratch/load-commands.txt" >&2
    exit 1
fi
printf '%s\n' "$prefix/lib/cmake/SDL3"
