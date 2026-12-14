#!/bin/sh

set -eu

if ! command -v sdcc >/dev/null 2>&1; then
    printf '%s\n' 'Missing SDCC. Install it with: brew install sdcc' >&2
    exit 1
fi

if ! command -v make >/dev/null 2>&1; then
    printf '%s\n' 'Missing make. Install the Xcode Command Line Tools.' >&2
    exit 1
fi

printf '%s\n' 'SDCC version'
sdcc --version | sed -n '1,2p'

printf '%s\n' 'Building the AT89C52 MCS-51 target'
make -C firmware clean all

if [ ! -s firmware/build/heart_flow.ihx ]; then
    printf '%s\n' 'Build did not produce a non-empty Intel HEX file.' >&2
    exit 1
fi

printf '%s\n' 'Build artifact verified at firmware/build/heart_flow.ihx'

if command -v s51 >/dev/null 2>&1; then
    printf '%s\n' 's51 simulator found'
else
    printf '%s\n' 's51 simulator not found on PATH'
fi
