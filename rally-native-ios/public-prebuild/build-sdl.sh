#!/usr/bin/env bash
set -euo pipefail
# Run on a standard public macOS runner with no private inputs or credentials.
[[ $# == 1 && ! -e "$1" ]]
output="$1"
scratch="$(mktemp -d "${RUNNER_TEMP:-/tmp}/rally-public-sdl.XXXXXXXX")"
trap 'rm -rf -- "$scratch"' EXIT
pin=fa2c02bb6e21974a89ea9824bc53c9932abe5f9c
git init -q "$scratch/sdl"
git -C "$scratch/sdl" fetch -q --depth 1 https://github.com/libsdl-org/SDL.git "$pin"
git -C "$scratch/sdl" checkout -q --detach FETCH_HEAD
test "$(git -C "$scratch/sdl" rev-parse HEAD)" = "$pin"
cmake -S "$scratch/sdl" -B "$scratch/build" -G Xcode \
    -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_SYSROOT=iphoneos \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=15.0 -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DSDL_SHARED=OFF -DSDL_STATIC=ON -DSDL_FRAMEWORK=OFF \
    -DSDL_TEST_LIBRARY=OFF -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF \
    -DSDL_INSTALL=ON -DSDL_RELOCATABLE=ON -DSDL_INSTALL_CPACK=OFF -DCMAKE_INSTALL_LIBDIR=lib
cmake --build "$scratch/build" --config Release --target SDL3-static --parallel 3
cmake --install "$scratch/build" --config Release --prefix "$scratch/package"
test -f "$scratch/package/lib/cmake/SDL3/SDL3Config.cmake"
test "$(xcrun lipo -archs "$scratch/package/lib/libSDL3.a")" = arm64
xcodebuild -version > "$scratch/package/rally-xcode.txt"
xcrun --sdk iphoneos --show-sdk-build-version > "$scratch/package/rally-sdk.txt"
printf '%s\n' "$pin" > "$scratch/package/rally-sdl-revision.txt"
tar -czf "$output" -C "$scratch/package" .
shasum -a 256 "$output"
