#!/bin/sh

set -u

release_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
archive="$release_dir/source-snapshot.tar.gz"
manifest="$release_dir/source-sha256.txt"
expected_hex="$release_dir/heart_flow.hex"
expected_hex_sha="$release_dir/hex-sha256.txt"
s51_commands="$release_dir/s51-commands.txt"
run_stamp=$(date -u '+%Y-%m-%dT%H:%M:%SZ')
work_root=$(mktemp -d "/tmp/heart-flow-rebuild.XXXXXX")
unpack_dir="$work_root/unpacked"
mkdir -p "$unpack_dir"

cleanup() {
    rm -rf "$work_root"
}
trap cleanup EXIT HUP INT TERM

status=PASS
failures=""

record_issue() {
    status=ISSUES
    failures="$failures$1\n"
}

record_blocked() {
    status=BLOCKED
    failures="$failures$1\n"
}

tool_versions="$release_dir/rebuild-tool-versions.txt"
{
    printf 'generated_utc=%s\n' "$run_stamp"
    printf '$ sdcc --version\n'
    if command -v sdcc >/dev/null 2>&1; then
        sdcc --version
    else
        printf '%s\n' 'unavailable'
        record_blocked "sdcc is unavailable"
    fi
    printf '$ s51 -v\n'
    if command -v s51 >/dev/null 2>&1; then
        s51 -v
    else
        printf '%s\n' 'unavailable'
        record_blocked "s51 is unavailable"
    fi
    printf '$ make --version\n'
    if command -v make >/dev/null 2>&1; then
        make --version | sed -n '1,2p'
    else
        printf '%s\n' 'unavailable'
        record_blocked "make is unavailable"
    fi
    printf '$ cc --version\n'
    if command -v cc >/dev/null 2>&1; then
        cc --version | sed -n '1,2p'
    else
        printf '%s\n' 'unavailable'
        record_blocked "cc is unavailable"
    fi
    printf '$ python3 --version\n'
    if command -v python3 >/dev/null 2>&1; then
        python3 --version
    else
        printf '%s\n' 'unavailable'
        record_blocked "python3 is unavailable"
    fi
} > "$tool_versions" 2>&1

cat > "$release_dir/rebuild-commands.txt" <<'EOF'
$ python3 tarfile archive entry and path-safety check
$ tar -xzf source-snapshot.tar.gz into an isolated temporary directory
$ shasum -a 256 -c SNAPSHOT_SOURCE_SHA256.txt
$ make -C firmware all
$ ./tools/test_effects.sh
$ s51 -q -t C52 -X 12M firmware/build/heart_flow.ihx < evidence/release/s51-commands.txt
$ cmp -s firmware/build/heart_flow.ihx evidence/release/heart_flow.hex
$ shasum -a 256 -c evidence/release/hex-sha256.txt
EOF

archive_check="$release_dir/rebuild-archive-check.log"
archive_ok=0
if [ ! -f "$archive" ] || [ ! -f "$manifest" ]; then
    printf '%s\n' 'archive or source manifest is missing' > "$archive_check"
    record_blocked "archive or source manifest is missing"
else
    if python3 - "$archive" "$manifest" > "$archive_check" 2>&1 <<'PY'
import hashlib
import sys
import tarfile
from pathlib import PurePosixPath
from pathlib import Path

archive_path = Path(sys.argv[1])
manifest_path = Path(sys.argv[2])
source_paths = [
    line.split()[1]
    for line in manifest_path.read_text().splitlines()
    if line.strip()
]
expected_names = ["SNAPSHOT_SOURCE_SHA256.txt"] + source_paths

with tarfile.open(archive_path, "r:gz") as archive:
    members = archive.getmembers()
    names = archive.getnames()
    if sorted(names) != sorted(expected_names):
        raise SystemExit(
            f"archive entries mismatch: expected {sorted(expected_names)!r}, "
            f"actual {sorted(names)!r}"
        )
    if len(names) != len(set(names)):
        raise SystemExit("duplicate archive entries found")
    if any(name.startswith("._") or "/._" in name for name in names):
        raise SystemExit("AppleDouble archive entry found")
    for name, member in zip(names, members):
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts:
            raise SystemExit(f"unsafe archive path: {name}")
        if not member.isfile():
            raise SystemExit(f"non-regular archive member: {name}")
    manifest_member = archive.extractfile("SNAPSHOT_SOURCE_SHA256.txt")
    if manifest_member is None:
        raise SystemExit("snapshot source manifest is missing")
    if manifest_member.read() != manifest_path.read_bytes():
        raise SystemExit("snapshot source manifest differs from release manifest")

digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
print("package=source-snapshot.tar.gz")
print(f"package_sha256={digest}")
print(f"entry_count={len(names)}")
print("relative_path_check=PASS")
print("appledouble_entry_check=PASS")
print("duplicate_entry_check=PASS")
print("snapshot_manifest_match=PASS")
PY
    then
        archive_ok=1
    else
        record_issue "archive path or content validation failed"
    fi
fi

extract_ok=0
if [ "$archive_ok" -eq 1 ]; then
    {
        printf '%s\n' '$ tar -xzf source-snapshot.tar.gz into an isolated temporary directory'
        if tar -xzf "$archive" -C "$unpack_dir"; then
            printf '%s\n' 'extract=PASS'
            extract_ok=1
        else
            printf '%s\n' 'extract=FAIL'
            record_issue "snapshot extraction failed"
        fi
    } > "$release_dir/rebuild-extract.log" 2>&1
else
    printf '%s\n' 'extract=SKIPPED because archive validation failed' > "$release_dir/rebuild-extract.log"
fi

source_ok=0
if [ "$extract_ok" -eq 1 ] && [ -f "$unpack_dir/SNAPSHOT_SOURCE_SHA256.txt" ]; then
    {
        printf '%s\n' '$ shasum -a 256 -c SNAPSHOT_SOURCE_SHA256.txt'
        if (cd "$unpack_dir" && shasum -a 256 -c SNAPSHOT_SOURCE_SHA256.txt); then
            source_ok=1
        else
            record_issue "extracted source hash check failed"
        fi
    } > "$release_dir/rebuild-source-check.log" 2>&1
else
    printf '%s\n' 'source check=SKIPPED because extraction failed' > "$release_dir/rebuild-source-check.log"
fi

build_ok=0
if [ "$source_ok" -eq 1 ]; then
    {
        printf '%s\n' '$ make -C firmware all'
        if (cd "$unpack_dir" && make -C firmware all); then
            build_ok=1
        else
            record_issue "isolated SDCC build failed"
        fi
    } > "$release_dir/rebuild-build.log" 2>&1
else
    printf '%s\n' 'build=SKIPPED because source hash check failed' > "$release_dir/rebuild-build.log"
fi

effects_ok=0
if [ "$source_ok" -eq 1 ]; then
    {
        printf '%s\n' '$ ./tools/test_effects.sh'
        if (cd "$unpack_dir" && ./tools/test_effects.sh); then
            effects_ok=1
        else
            record_issue "isolated effects test failed"
        fi
    } > "$release_dir/rebuild-effects.log" 2>&1
else
    printf '%s\n' 'effects=SKIPPED because source hash check failed' > "$release_dir/rebuild-effects.log"
fi

rebuilt_hex="$unpack_dir/firmware/build/heart_flow.ihx"
hex_hash_ok=0
hex_compare_ok=0
if [ "$build_ok" -eq 1 ] && [ -s "$rebuilt_hex" ]; then
    actual_hex_hash=$(shasum -a 256 "$rebuilt_hex" | awk '{print $1}')
    expected_hex_hash=$(awk 'NR == 1 {print $1}' "$expected_hex_sha")
    printf '%s  firmware/build/heart_flow.ihx\n' "$actual_hex_hash" > "$release_dir/rebuild-hex-sha256.txt"
    {
        printf '$ shasum -a 256 firmware/build/heart_flow.ihx\n'
        printf '%s  firmware/build/heart_flow.ihx\n' "$actual_hex_hash"
        printf 'expected_baseline_sha256=%s\n' "$expected_hex_hash"
        if [ "$actual_hex_hash" = "$expected_hex_hash" ]; then
            printf '%s\n' 'baseline_hash=PASS'
            hex_hash_ok=1
        else
            printf '%s\n' 'baseline_hash=FAIL'
            record_issue "isolated HEX SHA-256 differs from the recorded baseline"
        fi
    } >> "$release_dir/rebuild-hex-sha256.txt"

    {
        printf '%s\n' '$ cmp -s firmware/build/heart_flow.ihx evidence/release/heart_flow.hex'
        if cmp -s "$rebuilt_hex" "$expected_hex"; then
            printf '%s\n' 'byte_for_byte_compare=PASS'
            hex_compare_ok=1
        else
            printf '%s\n' 'byte_for_byte_compare=FAIL'
            record_issue "isolated HEX differs byte-for-byte from heart_flow.hex"
        fi
    } > "$release_dir/rebuild-hex-compare.txt" 2>&1
else
    printf '%s\n' 'HEX hash and byte comparison skipped because build failed' > "$release_dir/rebuild-hex-sha256.txt"
    printf '%s\n' 'byte_for_byte_compare=SKIPPED because build failed' > "$release_dir/rebuild-hex-compare.txt"
fi

s51_ok=0
pulse_ok=0
if [ "$build_ok" -eq 1 ] && [ -s "$rebuilt_hex" ] && command -v s51 >/dev/null 2>&1; then
    {
        printf '$ s51 -q -t C52 -X 12M firmware/build/heart_flow.ihx < evidence/release/s51-commands.txt\n'
        if s51 -q -t C52 -X 12M "$rebuilt_hex" < "$s51_commands"; then
            s51_ok=1
        else
            record_issue "s51 instruction-level simulation failed"
        fi
    } > "$release_dir/rebuild-s51.log" 2>&1
    {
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
                if (sample != 10 || states != 10 || failed) {
                    print "FAIL P3.7 pulse sequence"
                    exit 1
                }
                print "PASS P3.7: one 60 ms pulse for held Mode; three 60 ms pulses with 10 ms gaps for simultaneous keys"
            }
        ' "$release_dir/rebuild-s51.log"
    } > "$release_dir/rebuild-s51-pulses.txt" 2>&1
    if [ "$?" -eq 0 ]; then
        pulse_ok=1
    else
        record_issue "P3.7 pulse validation failed"
    fi
elif [ "$build_ok" -eq 1 ] && [ -s "$rebuilt_hex" ]; then
    printf '%s\n' 's51 is unavailable' > "$release_dir/rebuild-s51.log"
    printf '%s\n' 'Pulse check blocked because s51 is unavailable' > "$release_dir/rebuild-s51-pulses.txt"
    record_blocked "s51 is unavailable"
else
    printf '%s\n' 's51=SKIPPED because build failed' > "$release_dir/rebuild-s51.log"
    printf '%s\n' 'Pulse check skipped because build failed' > "$release_dir/rebuild-s51-pulses.txt"
fi

release_hex_ok=0
if [ -f "$expected_hex" ] && [ -f "$expected_hex_sha" ]; then
    if (cd "$release_dir" && shasum -a 256 -c hex-sha256.txt) > "$release_dir/rebuild-release-hex-check.log" 2>&1; then
        release_hex_ok=1
    else
        record_issue "release HEX copy hash check failed"
    fi
else
    printf '%s\n' 'release HEX copy or hash manifest is missing' > "$release_dir/rebuild-release-hex-check.log"
    record_blocked "release HEX copy or hash manifest is missing"
fi

archive_sha=$(shasum -a 256 "$archive" | awk '{print $1}')
archive_entries=$(python3 - "$archive" <<'PY'
import sys
import tarfile
with tarfile.open(sys.argv[1], "r:gz") as archive:
    print(len(archive.getnames()))
PY
)
{
    printf 'status=%s\n' "$status"
    printf 'generated_utc=%s\n' "$run_stamp"
    printf 'archive=source-snapshot.tar.gz\n'
    printf 'archive_sha256=%s\n' "$archive_sha"
    printf 'archive_entries=%s\n' "$archive_entries"
    printf 'snapshot_source_check=%s\n' "$source_ok"
    printf 'isolated_build=%s\n' "$build_ok"
    printf 'effects_test=%s\n' "$effects_ok"
    printf 'isolated_hex_hash=%s\n' "$hex_hash_ok"
    printf 'hex_byte_compare=%s\n' "$hex_compare_ok"
    printf 's51_command=%s\n' "$s51_ok"
    printf 'p37_pulse_check=%s\n' "$pulse_ok"
    printf 'release_hex_hash=%s\n' "$release_hex_ok"
    printf '%s\n' 's51_scope=instruction-level simulation only'
    if [ -n "$failures" ]; then
        printf '%s\n' 'failures:'
        printf '%b' "$failures"
    fi
} > "$release_dir/rebuild-summary.txt"

cat "$release_dir/rebuild-summary.txt"
[ "$status" = PASS ]
