#!/usr/bin/env sh
# Construit le compilateur FlatBuffers `flatc` à la version épinglée (ADR-0002)
# et l'installe dans contracts/toolchain/dist/flatc. Idempotent : ne refait rien
# si la bonne version est déjà présente. La CI met `dist/` en cache par version.
set -eu

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
VERSION=$(cat "$HERE/VERSION")
DIST="$HERE/dist"
BUILD="$HERE/.build"

if [ -x "$DIST/flatc" ] && "$DIST/flatc" --version | grep -q "$VERSION"; then
    echo "flatc $VERSION déjà présent : $DIST/flatc"
    exit 0
fi

echo "Construction de flatc v$VERSION…"
rm -rf "$BUILD"
mkdir -p "$BUILD" "$DIST"
git clone --depth 1 --branch "v$VERSION" \
    https://github.com/google/flatbuffers.git "$BUILD/flatbuffers"
cmake -S "$BUILD/flatbuffers" -B "$BUILD/out" \
    -DCMAKE_BUILD_TYPE=Release \
    -DFLATBUFFERS_BUILD_TESTS=OFF \
    -DFLATBUFFERS_BUILD_FLATLIB=OFF \
    -DFLATBUFFERS_BUILD_FLATHASH=OFF \
    -DFLATBUFFERS_INSTALL=OFF
cmake --build "$BUILD/out" --target flatc -j "$(nproc)"
cp "$BUILD/out/flatc" "$DIST/flatc"
rm -rf "$BUILD"
"$DIST/flatc" --version
