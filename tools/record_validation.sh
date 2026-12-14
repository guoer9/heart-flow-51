#!/bin/sh

set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repo_root"

timestamp=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
run_id=$(printf '%s' "$timestamp" | tr -d ':-')
mkdir -p evidence/runs
run_dir="evidence/runs/$run_id"
suffix=1
while ! mkdir "$run_dir" 2>/dev/null; do
    if [ ! -d "$run_dir" ]; then
        printf 'Cannot create %s\n' "$run_dir" >&2
        exit 1
    fi
    run_dir="evidence/runs/$run_id-$(printf '%02d' "$suffix")"
    suffix=$((suffix + 1))
done

printf '%s\n' "$timestamp" > "$run_dir/timestamp.txt"
status_exit=0
diff_exit=0
git status --short --branch > "$run_dir/git-status.txt" 2>&1 || status_exit=$?
git --no-pager diff --no-ext-diff --stat HEAD -- > "$run_dir/git-diff-stat.txt" 2>&1 || {
    # Before the first commit there is no HEAD. Record staged and unstaged diffs.
    if git rev-parse --verify HEAD >/dev/null 2>&1; then
        diff_exit=1
    else
        {
            printf '%s\n' 'No HEAD commit. Untracked paths appear in git-status.txt.'
            git --no-pager diff --no-ext-diff --stat --cached --
            git --no-pager diff --no-ext-diff --stat --
        } > "$run_dir/git-diff-stat.txt" 2>&1 || diff_exit=$?
    fi
}

{
    for tool in git sdcc s51 make cc shasum; do
        printf '\n%s\n' "$tool"
        if ! command -v "$tool" >/dev/null 2>&1; then
            printf '%s\n' 'unavailable'
        elif [ "$tool" = s51 ]; then
            s51 -v
        else
            "$tool" --version
        fi
    done
} > "$run_dir/tool-versions.txt" 2>&1

hash_sources() {
    shasum -a 256 firmware/Makefile firmware/src/*.c firmware/include/*.h \
        tests/*.c tools/check_environment.sh tools/test_effects.sh tools/record_validation.sh
}

source_exit=0
hash_sources > "$run_dir/source-sha256.txt" 2>&1 || source_exit=$?

build_exit=0
printf '%s\n' '$ make -C firmware clean' '$ make -C firmware all' > "$run_dir/build.log"
{ make -C firmware clean && make -C firmware all; } >> "$run_dir/build.log" 2>&1 || build_exit=$?

effects_exit=0
printf '%s\n' '$ ./tools/test_effects.sh' > "$run_dir/effects.log"
./tools/test_effects.sh >> "$run_dir/effects.log" 2>&1 || effects_exit=$?

hex=firmware/build/heart_flow.ihx
hex_exit=0
if [ "$build_exit" -eq 0 ] && [ -s "$hex" ]; then
    shasum -a 256 "$hex" > "$run_dir/hex-sha256.txt" 2>&1 || hex_exit=$?
else
    hex_exit=1
    printf '%s\n' 'No HEX from a successful build' > "$run_dir/hex-sha256.txt"
fi

# P3.2 holds Mode low for the first case, then P3.2-P3.4 are pressed together.
# Timed steps stop at P3 writes so a regression leaves a finite trace.
{
    printf '%s\n' 'step 200 ms' 'set hardware port[3] 0xfb' 'break sfr w 0xb0'
    for duration in 80 80 100; do
        printf 'step %s ms\nstate\ninfo hardware port[3]\n' "$duration"
    done
    printf '%s\n' 'set hardware port[3] 0xff' 'step 30 ms' 'set hardware port[3] 0xe3'
    for duration in 80 80 80 80 80 80 100; do
        printf 'step %s ms\nstate\ninfo hardware port[3]\n' "$duration"
    done
    printf '%s\n' 'quit'
} > "$run_dir/s51-commands.txt"

s51_exit=0
pulse_exit=1
printf '$ s51 -q -t C52 -X 12M %s < %s/s51-commands.txt\n' "$hex" "$run_dir" > "$run_dir/s51.log"
if command -v s51 >/dev/null 2>&1 && [ "$hex_exit" -eq 0 ]; then
    s51 -q -t C52 -X 12M "$hex" < "$run_dir/s51-commands.txt" >> "$run_dir/s51.log" 2>&1 || s51_exit=$?
    pulse_exit=0
    # Check measured edge intervals within 0.15 ms for ISR instruction overhead.
    awk '
        /CPU state= OK .*frequency= 12000000 HZ/ { states++ }
        /^Total time since last reset=/ { now = $6 * 1000 }
        $1 == "P3" && /Value in SFR register/ {
            sample++
            level = substr($2, 1, 1)
            printf "sample=%d time_ms=%.3f P3.7=%s\n", sample, now, level
            if (level != substr("0110101011", sample, 1)) failed = 1
            if (sample == 2 || sample == 5 || sample == 7 || sample == 9) target = 60
            else if (sample == 6 || sample == 8) target = 10
            else target = 0
            if (target && (now - previous < target - 0.15 || now - previous > target + 0.15)) failed = 1
            previous = now
        }
        END {
            if (sample != 10 || states != 10 || failed) { print "FAIL P3.7 pulse sequence"; exit 1 }
            print "PASS P3.7: one 60 ms pulse for held Mode; three 60 ms pulses with 10 ms gaps for simultaneous keys"
        }
    ' "$run_dir/s51.log" > "$run_dir/s51-pulses.txt" || pulse_exit=$?
else
    s51_exit=127
    printf '%s\n' 's51 unavailable or current HEX missing' >> "$run_dir/s51.log"
    printf '%s\n' 'Pulse check skipped' > "$run_dir/s51-pulses.txt"
fi

if [ "$source_exit" -eq 0 ]; then
    shasum -a 256 -c "$run_dir/source-sha256.txt" > "$run_dir/source-check.log" 2>&1 || source_exit=$?
fi

overall=PASS
for status in "$status_exit" "$diff_exit" "$build_exit" "$effects_exit" "$s51_exit" "$pulse_exit" "$hex_exit" "$source_exit"; do
    if [ "$status" -ne 0 ]; then
        overall=FAIL
    fi
done
{
    printf 'overall=%s\n' "$overall"
    printf 'git_status_exit=%s\ngit_diff_exit=%s\n' "$status_exit" "$diff_exit"
    printf 'build_exit=%s\neffects_exit=%s\n' "$build_exit" "$effects_exit"
    printf 's51_exit=%s\ns51_pulse_exit=%s\n' "$s51_exit" "$pulse_exit"
    printf 'hex_hash_exit=%s\nsource_hash_exit=%s\n' "$hex_exit" "$source_exit"
    printf 'hex_sha256=%s\n' "$(awk 'NR == 1 && length($1) == 64 { print $1 }' "$run_dir/hex-sha256.txt")"
    printf 'evidence_dir=%s\n' "$run_dir"
    printf '%s\n' 's51_scope=instruction-level simulation only'
} > "$run_dir/summary.txt"

cat "$run_dir/summary.txt"
[ "$overall" = PASS ]
