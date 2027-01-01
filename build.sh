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
# Texts and tables of 300 bytes and more, see the layout below. Every call reads the names of the tools.
sed -i -E '/^@[^ ]+ = [a-z_ ]*constant \[([3-9][0-9]{2}|[0-9]{4,}) x i8\] c"/{/ section "|c" ?\[ arch /!{s/(, align [0-9]+)?$/, section ".blood_cold"\1/}}' "$w"/ir/*.ll
# Every page that a call touches costs it a page fault. So what all calls run comes first and each tool's code stays
# together, as src/order.txt has it. That lists the functions that small calls of every tool run, as
# `qemu-x86_64 -d in_asm` tells it from a build without `-s`, arranged so that each call needs few stretches of 64 KB. Of the variables, those that
# every call writes to come first and the room for blocks right behind, so that a small call needs a single page. In the compiled code a hash follows each name, and for some a second one.
grep -h '^define ' "$w"/ir/*.ll | grep -o '@"\{0,1\}[^"(]*' | tr -d '@"' |
  sed -E 'h; s/\$[0-9a-f]{16,}$//; /^__blood_drop/!s/_[0-9a-f]{16,}$//; s/^blood\$bcore_bcore\./bcore./; s/^blood\$//; G; s/\n/ /' > "$w/names"
awk 'NR == FNR { all[$1] = all[$1] $2 "\n"; next } $1 in all { printf "%s", all[$1]; next } { print $1 }' "$w/names" "$here/src/order.txt" > "$w/order"
# The shorter texts that only other functions read go behind the code as well, each with the record that points to it. What the listed
# functions call counts as listed, for it may be merged into them, but not what the one that picks the tool calls.
cat "$w"/ir/*.ll | awk '
  NR == FNR { hot[$1]; next }
  /^define / { match($0, /@"?[^"(]*/); name = substr($0, RSTART, RLENGTH); gsub(/[@"]/, "", name); inside = name ~ /main_run/ ? "" : name; next }
  /^}/ { inside = "" }
  inside != "" && / call / { if (match($0, /@"?blood\$[^"(]*/)) { to = substr($0, RSTART, RLENGTH); gsub(/[@"]/, "", to); calls[inside] = calls[inside] " " to } }
  END { for (f in hot) todo[++n] = f; while (n) { f = todo[n--]; m = split(calls[f], t, " "); for (k = 1; k <= m; k++) if (!(t[k] in hot)) { hot[t[k]]; todo[++n] = t[k] } } for (f in hot) print f }' "$w/order" - > "$w/hot"
cat > "$w/texts.awk" <<'AWK'
FNR == 1 { pass++ }
pass == 1 { hot[$1]; next }
pass == 2 && /^@"?\.[^ ]*qstrh?_[^ ]* = / { name = $1; gsub(/[@"]/, "", name); line = $0; sub(/^[^=]*= /, "", line); if (match(line, /@"?[^ ",)}]*qstr_[^ ",)}]*/)) { to = substr(line, RSTART, RLENGTH); gsub(/[@"]/, "", to); leads[name] = to }; next }
pass == 2 && /^define / { match($0, /@"?[^"(]*/); name = substr($0, RSTART, RLENGTH); gsub(/[@"]/, "", name); run = name in hot; next }
pass == 2 && /^}/ { run = 0 }
pass == 2 { if (run) while (match($0, /@"?[^ ",)}]*qstrh?_[^ ",)}]*/)) { name = substr($0, RSTART, RLENGTH); gsub(/[@"]/, "", name); keep[name]; if (name in leads) keep[leads[name]]; $0 = substr($0, RSTART + RLENGTH) }; next }
/^@"?\.[^ ]*qstrh?_[^ ]* = / && !/ section "/ { name = $1; gsub(/[@"]/, "", name); if (!(name in keep)) { if (!sub(/, align [0-9]+$/, ", section \".blood_cold\"&")) $0 = $0 ", section \".blood_cold\"" } }
{ print }
AWK
ls "$w"/ir/*.ll | xargs -P "$(nproc)" -I{} sh -c 'awk -f "$2/texts.awk" "$2/hot" "$1" "$1" > "$1.new" && mv "$1.new" "$1"' _ {} "$w"
mkdir "$w/o"
ls "$w"/ir/*.ll | xargs -P "$(nproc)" -I{} sh -c 'clang -c '"$cflags"' -flto=full "$1" -o "$2/$(basename "$1").o"' _ {} "$w/o"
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
# In front of the code stands only what small calls read. What a crash prints, long texts such as those of --help, and the
# tables of single tools go behind it: each 64 KB in between would cost every call a page fault.
echo 'SECTIONS { .blood_blame : { *(.blood_blame) } .blood_cold : { *(.blood_cold) *(.rodata.blood$bcore_bcore.[!m]*) *(.rodata.blood$bcore_bcore.m[!a]*) } } INSERT AFTER .text;' > "$w/layout.ld"
m=${MUSL:-/usr/lib/x86_64-linux-musl}
clang -O2 -march=$arch -flto=full -fuse-ld=lld -static -nostdlib -Wl,--gc-sections -Wl,-O2 -Wl,-s -Wl,--build-id=none \
  -Wl,-z,norelro -Wl,-z,noseparate-code -Wl,--no-rosegment -Wl,-e,core_start -Wl,-T,"$w/layout.ld" \
  -Wl,--symbol-ordering-file="$w/order" -Wl,--no-warn-symbol-ordering "$m/crt1.o" "$w"/o/*.o "$m/libc.a" "$(clang --print-libgcc-file-name)" "$w/room.o" -o "$out"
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
