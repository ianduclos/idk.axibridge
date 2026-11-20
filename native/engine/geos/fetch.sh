#!/bin/sh
# Fetch the GEOS 3.13.1 source release that build.rs compiles (statically).
# 3.13.1 is the GEOS inside the shapely 2.1.2 wheel the Python engine uses;
# see build.rs and PORTING.md "GEOS". The checksum is verified here and again
# in build.rs.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
dest="$here/target/geos"
ver=3.13.1
sha=df2c50503295f325e7c8d7b783aca8ba4773919cde984193850cf9e361dfd28c
mkdir -p "$dest"
f="$dest/geos-$ver.tar.bz2"
[ -f "$f" ] || curl -fL --retry 3 -o "$f" "https://download.osgeo.org/geos/geos-$ver.tar.bz2"
echo "$sha  $f" | shasum -a 256 -c -
