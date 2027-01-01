#!/bin/bash
# Build a small static Linux binary: Blood emits LLVM IR, clang and lld link it against musl.
# usage: ./build.sh OUT [x86-64]      For processors with AVX2, or with `x86-64` for every one of 64 bits, which is slower on
# large inputs. Makes `xz`, a program of its own, in the same folder. Needs Blood 0.0.30, clang, lld and musl-dev (musl-tools on Ubuntu).
set -eu
here=$(cd "$(dirname "$0")" && pwd); out=$(realpath -m "$1"); arch=${2:-x86-64-v3}; base=
case $arch in x86-64) base=-DBASELINE ;; x86-64-v3) ;; *) echo "usage: ./build.sh OUT [x86-64]" >&2; exit 2 ;; esac
w=$(mktemp -d); trap 'rm -rf "$w"' EXIT
# `xz` is large and seldom called, so it isn't in bcore. It is made from the same source, with its names in the place of bcore's.
if [ "${BCORE_MAKES-}" = xz ]; then
  cp -r "$here/." "$w/source"; here=$w/source
  sed -i -E -e 's/^(priv const MAIN_NAMES: str = ).*/\1" xz unxz xzcat "/' -e '/^        "[^"]+" => /d' \
    -e '/^    match name \{/a\        "xz" => xz_run(mut c)\n        "unxz" => xz_run(mut c)\n        "xzcat" => xz_run(mut c)' "$here/src/main.blood"
else
  BCORE_MAKES=xz "$here/build.sh" "$(dirname "$out")/xz" "$arch" & other=$!
fi
(cd "$here" && blood build bcore.main --emit ir -o "$w/ir")
cflags=$(sed -n 's/^cflags: //p' "$w/ir/MANIFEST.txt" | sed 's/-fPIC/-fno-pic/')
# The runtime's crash reporter costs seven system calls per start; the default signal action stays.
sed -i '/^@llvm.global_ctors = /d' "$w"/ir/*.ll
# Blood's block cache reads /proc/self/environ and maps 2 MiB before the first allocation. Start with
# it settled as BLOOD_RT_NOCACHE=1 would leave it (0x80000000 | 0x20000000), so blocks are malloc's.
# The runtime reads the flags at tls_get(0). Check the offset and masks before changing that word.
moved() { echo "the runtime's thread state moved; check build.sh" >&2; exit 1; }
awk '
  /^define hidden .*@blood\$std\.rt\.rt_sanitize_flags\$/, /^}/ {
    if (/rt\.tls_get\$[0-9a-f]+\(i64 0\)$/) flags++
    if (/ = and i64 .*, 2147483648$/) ready++
  }
  /^define hidden .*@blood\$std\.rt\.rt_nocache_enabled\$/, /^}/ {
    if (/ = and i64 .*, 536870912$/) nocache++
  }
  END { exit !(flags == 1 && ready == 1 && nocache == 1) }
' "$w"/ir/*-shard_std_*.ll || moved
tls='@__blood_rt_tls = hidden thread_local(initialexec) global'
[ "$(grep -h '^@__blood_rt_tls = ' "$w"/ir/*-rt.ll)" = "$tls [512 x i8] zeroinitializer, align 16" ] || moved
flags=$((0x80000000 | 0x20000000))
sed -i "/^@__blood_rt_tls = /c\\$tls { i64, [63 x i64] } { i64 $flags, [63 x i64] zeroinitializer }, align 16" "$w"/ir/*-rt.ll
# bcore has one thread. Memory for each thread would cost a call to the system and a page at every start.
sed -i -E 's/ thread_local(\([a-z]+\))? / /; s/call [^@]*@llvm\.threadlocal\.address\.p0\(ptr [^@]*(@[^ ),]+)\)/getelementptr i8, ptr \1, i64 0/' "$w"/ir/*.ll
if [ -n "$base" ]; then
  # The one instruction in there that these processors may lack, in both its sizes, spelled out: every byte picks one of the 16
  # in its half, or 0.
  cflags=${cflags//x86-64-v3/x86-64}
  sed -i 's/"target-cpu"="x86-64-v3"/"target-cpu"="x86-64"/' "$w"/ir/*.ll
  for n in 16 32; do
    [ $n = 16 ] && name='llvm\.x86\.ssse3\.pshuf\.b\.128' || name='llvm\.x86\.avx2\.pshuf\.b'
    {
      echo "define internal <$n x i8> @base_pick$n(<$n x i8> %d, <$n x i8> %by) alwaysinline {"
      echo "  %s = alloca <$n x i8>, align 32"; echo "  store <$n x i8> %d, ptr %s, align 32"
      for ((i = 0; i < n; i++)); do
        echo "  %b$i = extractelement <$n x i8> %by, i32 $i"; echo "  %k$i = and i8 %b$i, 15"; echo "  %n$i = or i8 %k$i, $((i & 16))"
        echo "  %w$i = zext i8 %n$i to i64"; echo "  %p$i = getelementptr i8, ptr %s, i64 %w$i"; echo "  %v$i = load i8, ptr %p$i"
        echo "  %z$i = icmp slt i8 %b$i, 0"; echo "  %x$i = select i1 %z$i, i8 0, i8 %v$i"
        echo "  %r$i = insertelement <$n x i8> $([ $i = 0 ] && echo poison || echo "%r$((i - 1))"), i8 %x$i, i32 $i"
      done
      echo "  ret <$n x i8> %r$((n - 1))"; echo '}'
    } > "$w/pick"
    for f in $(grep -l "$name" "$w"/ir/*.ll); do
      sed -i -E "/^declare .*@$name\\(/d; s/@$name\\(/@base_pick$n(/g" "$f"
      cat "$w/pick" >> "$f"
    done
  done
fi
# Every page that a call touches costs it a page fault, and the kernel maps 64 KB of the program at once. src/order.txt says what stands where. Up to
# `# own` it lists the variables that every call writes to, and the functions that nearly every call runs: with what they read they have to fit into the
# first 64 KB. Then come the functions that small calls of the tools run, arranged so that each call needs few such pieces; `valgrind --tool=lackey
# --trace-mem=yes` tells what a call touches. A new function needs no entry: it goes behind all of these and moves none of them. In the compiled code
# a hash follows each name, and for some a second one.
grep -h '^define ' "$w"/ir/*.ll | grep -o '@"\{0,1\}[^"(]*' | tr -d '@"' |
  sed -E 'h; s/\$[0-9a-f]{16,}$//; /^__blood_drop/!s/_[0-9a-f]{16,}$//; s/^blood\$bcore_bcore\./bcore./; s/^blood\$//; G; s/\n/ /' > "$w/names"
awk 'NR == FNR { all[$1] = all[$1] $2 "\n"; next } /^#/ { print "#"; next } $1 in all { printf "%s", all[$1]; next } { print $1 }' "$w/names" "$here/src/order.txt" > "$w/order"
# Texts and tables go to the front only if one of the functions there reads them. Each of the others stands with one of its readers, the first by
# name, so that another order of the functions moves nothing else. What isn't listed may be merged into its callers, so it counts for one of
# them, but not what the one that picks the tool calls.
awk '/^#/ { own = 1; next } !own { print $1, 0 }' "$w/order" > "$w/ranks"
awk '/^#/ { own = 1; next } own' "$w/order" | LC_ALL=C sort -u | awk '{ print $1, NR }' >> "$w/ranks"
cat "$w"/ir/*.ll | awk '
  FNR == NR { if (!($1 in place)) { place[$1] = $2; todo[++k] = $1 }; next }
  /^define / { match($0, /@"?[^"(]*/); name = substr($0, RSTART, RLENGTH); gsub(/[@"]/, "", name); inside = name ~ /main_run/ ? "" : name; next }
  /^}/ { inside = "" }
  inside != "" && / call / { if (match($0, /@"?blood\$[^"(]*/)) { to = substr($0, RSTART, RLENGTH); gsub(/[@"]/, "", to); calls[inside] = calls[inside] " " to } }
  END {
    for (i = 1; i <= k; i++) { f = todo[i]; m = split(calls[f], t, " "); for (j = 1; j <= m; j++) if (!(t[j] in place)) { place[t[j]] = place[f]; if (place[f]) later[++l] = t[j] }
      # One listed function with all that only it calls comes before the next. From the front only the first step counts, or it would get the
      # messages of every mistake.
      while (done < l) { g = later[++done]; m = split(calls[g], t, " "); for (j = 1; j <= m; j++) if (!(t[j] in place)) { place[t[j]] = place[f]; later[++l] = t[j] } } }
    for (f in place) print f, place[f]
  }' "$w/ranks" - > "$w/readers"
cat > "$w/texts.awk" <<'AWK'
# `place` has where a function stands, 0 for the front. Tells for each text and table the first place of those that read it.
function named(text) { gsub(/[@"]/, "", text); return text }
function lower(name, at) { if (!(name in first) || at < first[name]) first[name] = at; if (!((name, at) in seen)) { seen[name, at]; readers[name]++ } }
FNR == NR { place[$1] = $2; next }
/^@"?\.?[^ ]*q(str|const)[^ ]* = / { name = named($1); if (length($0) > 1500) large[name]; line = $0; sub(/^[^=]*= /, "", line); while (match(line, /@"?[^ ",)}]*q(str|const)[^ ",)}]*/)) { leads[name] = leads[name] " " named(substr(line, RSTART, RLENGTH)); line = substr(line, RSTART + RLENGTH) }; next }
/^define / { match($0, /@"?[^"(]*/); name = named(substr($0, RSTART, RLENGTH)); run = name in place; at = run ? place[name] : 0; next }
/^}/ { run = 0 }
run { while (match($0, /@"?[^ ",)}]*q(str|const)[^ ",)}]*/)) { lower(named(substr($0, RSTART, RLENGTH)), at); $0 = substr($0, RSTART + RLENGTH) } }
END {
  do { more = 0; for (name in leads) if (name in first) { m = split(leads[name], t, " "); for (i = 1; i <= m; i++) if (!(t[i] in first) || first[name] < first[t[i]]) { first[t[i]] = first[name]; more = 1 } } } while (more)
  # What is small and read by many is in front, too.
  for (name in leads) if (readers[name] >= 25) { m = split(leads[name], t, " "); for (i = 1; i <= m; i++) readers[t[i]] = readers[name] }
  for (name in first) print name, first[name] && (readers[name] < 25 || name in large) ? sprintf(".blood_cold.%05d", first[name]) : ".blood_front"
}
AWK
cat "$w"/ir/*.ll | awk -f "$w/texts.awk" "$w/readers" - > "$w/texts"
cat > "$w/parts.awk" <<'AWK'
FNR == NR { part[$1] = $2; next }
/^@"?\.?[^ ]*q(str|const)[^ ]* = .*constant/ && !/ section "/ {
  # Without a place of its own it stays one of those that are only there once.
  name = $1; gsub(/[@"]/, "", name); if (!(name in part)) { print; next }
  # The linker puts all texts that end with a zero in one place. A byte behind that, which nobody reads, keeps each where it belongs.
  if (match($0, /constant \[[0-9]+ x i8\] c"/) && /\\00"/) {
    size = substr($0, RSTART + 10, RLENGTH - 10); sub(/ .*/, "", size); head = substr($0, 1, RSTART - 1); rest = substr($0, RSTART); sub(/\[[0-9]+/, "[" size + 1, rest); sub(/\\00"/, "\\00\\01\"", rest); $0 = head rest
  }
  to = part[name]; if (!sub(/, align [0-9]+$/, ", section \"" to "\"&")) $0 = $0 ", section \"" to "\""
}
{ print }
AWK
ls "$w"/ir/*.ll | xargs -P "$(nproc)" -I{} sh -c 'awk -f "$2/parts.awk" "$2/texts" "$1" > "$1.new" && mv "$1.new" "$1"' _ {} "$w"
mkdir "$w/o"
# clang 19 makes now one thing and now another of the same file, depending on where things lie in memory. At fixed addresses, with an empty
# environment and with names that don't depend on where this is built, it is always the same. The link below also needs a single thread for that.
fixed=(env -i "PATH=$PATH"); if setarch -R true 2>/dev/null; then fixed=(setarch -R "${fixed[@]}"); fi
(cd "$w" && ls ir/*.ll | xargs -P "$(nproc)" -I{} "${fixed[@]}" sh -c 'clang -c '"$cflags"' -flto=full "$1" -o "o/${1#ir/}.o"' _ {})
# Runs first, and says so on a processor that the rest isn't for.
clang -c -O2 -march=x86-64 -mno-sse -ffreestanding -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic -fno-jump-tables $base "$here/src/start.c" -o "$w/o/start.o"
# Copying and memory, in place of the C library's, passing files on, and checksums.
clang -c -O2 -march=$arch -ffreestanding -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/memory.c" -o "$w/o/memory.o"
clang -c -O2 -march=$arch -ffreestanding -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/sum.c" -o "$w/o/sum.o"
clang -c -O2 -march=$arch -ffreestanding -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/many.c" -o "$w/o/many.o"
clang -c -Os -march=$arch -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/number.c" -o "$w/o/number.o"
clang -c -Os -march=$arch -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/deflate.c" -o "$w/o/deflate.o"
clang -c -Os -march=$arch -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/host.c" -o "$w/o/host.o"
clang -c -Os -march=$arch -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/signals.c" -o "$w/o/signals.o"
clang -c -Os -march=$arch -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/pager.c" -o "$w/o/pager.o"
clang -c -Os -march=$arch -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/scale.c" -o "$w/o/scale.o"
clang -c -O2 -march=$arch -ffreestanding -ffunction-sections -fdata-sections -fno-stack-protector -fno-pic "$here/src/factor.c" -o "$w/o/factor.o"
echo 'unsigned char room[512 << 10] __attribute__((aligned(64)));' | clang -c -O2 -fno-pic -flto=full --target=x86_64-unknown-linux-gnu -x c - -o "$w/room.o"
# First comes what nearly every call runs and reads, code, tables and texts together. The kernel maps 64 KB at once, and each further piece of that
# size costs a call a page fault. Then, from the next such border on, so that the front can grow without moving them, each listed function with what it reads, and behind the other code what it reads and what a crash prints.
{
  echo 'SECTIONS { .blood_start : { *(.rodata.start_image* .rodata..L__const.start_able*) *(.blood_front) *(.rodata) *crt1.o(.text) *start.o(.text) *libc.a:memset.*(.text) *libc.a:__set_thread_area.*(.text)'
  awk 'FNR == NR { rank[$1] = $2; next } /^#/ { own = 1; print "*(.rodata.cst*) . = ALIGN(0x10000);"; next }
    { if (own) printf "*(.blood_cold.%05d) ", rank[$1]; printf "*(\".text.%s\" \".text.unlikely.%s\") *(\".rodata.%s\")\n", $1, $1, $1 }' "$w/ranks" "$w/order"
  echo '} } INSERT BEFORE .text;'
  echo 'SECTIONS { .blood_blame : { *(.blood_blame) } .blood_cold : { *(.blood_cold.*) *(.rodata.*) } } INSERT AFTER .text;'
} > "$w/layout.ld"
m=$(realpath "${MUSL:-/usr/lib/x86_64-linux-musl}")
(cd "$w" && "${fixed[@]}" clang -O2 -march=$arch -flto=full -fuse-ld=lld -static -nostdlib -Wl,--threads=1 -Wl,--gc-sections -Wl,-O2 -Wl,-s -Wl,--build-id=none \
  -Wl,-z,norelro -Wl,-z,noseparate-code -Wl,--no-rosegment -Wl,-e,core_start -Wl,-T,layout.ld -Wl,-Map=map \
  -Wl,--symbol-ordering-file=order -Wl,--no-warn-symbol-ordering "$m/crt1.o" o/*.o "$m/libc.a" "$(clang --print-libgcc-file-name)" room.o -o linked)
mv "$w/linked" "$out"
# The front has to end before the next border, or every call pays for one more piece.
front=$(awk '/ALIGN \( 0x10000 \)/ { print $1; exit }' "$w/map"); [ -n "$front" ] || { echo "the map doesn't show where the front ends; check build.sh" >&2; rm "$out"; exit 1; }
over=$((0x$front - 0x210000))
[ $over -le 0 ] || { echo "what nearly every call needs is $over bytes too large for its 64 KB: move a function of src/order.txt behind \`# own\`" >&2; rm "$out"; exit 1; }
# The first values of the variables move into start_image in start.c, see there.
number() { od -An -v -t "u$3" -j "$2" -N "$3" "$1" | tr -d ' '; }
bytes() { local v=$1 i; for i in 1 2 3 4 5 6 7 8; do printf "\\x$(printf %02x $((v & 255)))"; v=$((v >> 8)); done; }
put() { dd of="$out" bs=1 seek="$1" conv=notrunc status=none; }
image=$(grep -abo 'bcore variables go here' "$out" | head -n 1 | cut -d: -f1); moved=
for ((i = 0, p = 64; i < $(number "$out" 56 2); i++, p += 56)); do
  [ "$(number "$out" $p 4)$(number "$out" $((p + 4)) 4)" = 16 ] || continue  # PT_LOAD, to be read and written
  from=$(number "$out" $((p + 8)) 8); at=$(number "$out" $((p + 16)) 8); size=$(number "$out" $((p + 32)) 8); words=$(((size + 7) / 8))
  [ $words -le 256 ] && [ $((at % 4096)) = 0 ] || break
  tail -c +$((from + 1)) "$out" | head -c "$size" > "$w/values"
  put $((image + 40)) < "$w/values"; bytes "$at" | put $((image + 24)); bytes $words | put $((image + 32)); bytes 0 | put $((p + 32)); moved=1
done
[ -n "$image" ] && [ -n "$moved" ] || { echo "the variables didn't fit into start_image; check build.sh" >&2; rm "$out"; exit 1; }
# bcore knows itself by the mark in start.c. Without it, two copies could start each other for ever.
head -c 1024 "$out" | grep -aq blood-tool || { echo "the mark isn't at the start of the file; check build.sh" >&2; rm "$out"; exit 1; }
[ -z "${other-}" ] || wait "$other"
