# Sourced by the developer scripts (regen.sh, try-symbols.sh, run.sh, play.sh): which release a disc folder holds and where
# its symbol files are. The release is the game id in the first four bytes of the disc's sys/boot.bin (GQSF, GQSE, GTOJ ...),
# the same id tos-prepare uses to pick symbols/<ID>.csv, <ID>.extra_funcs.txt and <ID>.rels.txt.

# release_id_of BOOT_BIN: prints the four-letter game id, fails when the file is not a disc header.
release_id_of() {
  local id
  [ -f "$1" ] || { echo "no $1: extract the disc first (docs/DEVELOPING.md)" >&2; return 1; }
  id="$(head -c 4 "$1" 2>/dev/null | LC_ALL=C tr -d '\0')"
  case "$id" in
    [A-Z0-9][A-Z0-9][A-Z0-9][A-Z0-9]) printf '%s\n' "$id" ;;
    *) echo "$1 does not start with a game id" >&2; return 1 ;;
  esac
}

# release_symbols SYMBOLS_DIR ID: sets sym_csv, sym_extra, sym_rels (the files), sym_patches_args (`--patches FILE` when the
# release has an <ID>.patches.txt, else empty) and rel_names (the .rel files the game loads, one array element each). Fails, saying what is missing, for a release the repository has no symbols for.
release_symbols() {
  local dir="$1" id="$2" f line
  sym_csv="$dir/$id.csv"; sym_extra="$dir/$id.extra_funcs.txt"; sym_rels="$dir/$id.rels.txt"
  for f in "$sym_csv" "$sym_extra" "$sym_rels"; do
    [ -f "$f" ] || { echo "release $id has no $(basename "$f") in $dir: no symbols for it yet" >&2; return 1; }
  done
  sym_patches_args=()
  [ -f "$dir/$id.patches.txt" ] && sym_patches_args=(--patches "$dir/$id.patches.txt")
  rel_names=()
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%%#*}"; line="${line%$'\r'}"
    line="$(printf '%s' "$line" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
    [ -n "$line" ] && rel_names+=("$line")
  done < "$sym_rels"
  return 0
}
