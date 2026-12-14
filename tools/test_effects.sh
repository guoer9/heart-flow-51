#!/bin/sh

set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
build_dir="$repo_root/firmware/build"
mkdir -p "$build_dir"

cc -D__code= -std=c11 -Wall -Wextra -Werror \
    -I"$repo_root/firmware/include" \
    "$repo_root/tests/test_effects.c" \
    "$repo_root/firmware/src/effects.c" \
    -o "$build_dir/test_effects"

"$build_dir/test_effects"
