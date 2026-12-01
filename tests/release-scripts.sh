#!/usr/bin/env bash
# The developer scripts' release helpers (scripts/lib-release.sh): game id from boot.bin, REL list from <ID>.rels.txt.
# No game data: a fake boot.bin and fake symbol files in a temporary folder.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
. "$here/scripts/lib-release.sh"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

printf 'GQSEAF\0\0' > "$tmp/boot.bin"
[ "$(release_id_of "$tmp/boot.bin")" = GQSE ] || fail "game id"
printf '\x01\x02\x03\x04' > "$tmp/bad.bin"
release_id_of "$tmp/bad.bin" 2>/dev/null && fail "a binary header was accepted"
release_id_of "$tmp/none.bin" 2>/dev/null && fail "a missing boot.bin was accepted"

mkdir "$tmp/sym"
printf '0x80000000,foo\n' > "$tmp/sym/AAAA.csv"; : > "$tmp/sym/AAAA.extra_funcs.txt"
printf '# modules\n\nm_one.rel  # battle\r\n  m_two.rel\n' > "$tmp/sym/AAAA.rels.txt"
release_symbols "$tmp/sym" AAAA || fail "complete release refused"
[ "${#rel_names[@]}" = 2 ] && [ "${rel_names[0]}" = m_one.rel ] && [ "${rel_names[1]}" = m_two.rel ] || fail "REL list: ${rel_names[*]}"
[ "$sym_csv" = "$tmp/sym/AAAA.csv" ] || fail "csv path"
printf 'last.rel' > "$tmp/sym/AAAA.rels.txt"
release_symbols "$tmp/sym" AAAA && [ "${rel_names[*]}" = last.rel ] || fail "last line without newline"
release_symbols "$tmp/sym" BBBB 2>/dev/null && fail "release without symbols accepted"
echo "release-scripts: all checks passed"
