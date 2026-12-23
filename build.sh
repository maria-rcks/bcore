#!/bin/bash
# Build a small static Linux binary: Blood emits LLVM IR, clang and lld link it against musl.
# usage: ./build.sh OUT      Needs blood 0.0.19, clang, lld and musl-dev (musl-tools on Ubuntu).
set -eu
here=$(cd "$(dirname "$0")" && pwd); out=$(realpath -m "$1")
w=$(mktemp -d); trap 'rm -rf "$w"' EXIT
(cd "$here" && blood build bcore.main --emit ir -o "$w/ir")
cflags=$(sed -n 's/^cflags: //p' "$w/ir/MANIFEST.txt" | sed 's/-fPIC/-fno-pic/')
# The runtime's crash reporter costs seven system calls per start; the default signal action stays.
sed -i '/^@llvm.global_ctors = /d' "$w"/ir/*.ll
# Blood's block cache reads /proc/self/environ and maps 2 MiB before the first allocation. Start with
# it settled as BLOOD_RT_NOCACHE=1 would leave it (0x80000000 | 0x20000000), so blocks are malloc's.
grep -q '^@__blood_rt_tls = .*{ i64 4294967296, ' "$w"/ir/*-rt.ll || { echo "the runtime's thread state moved; check build.sh" >&2; exit 1; }
sed -i '/^@__blood_rt_tls = /s/{ i64 4294967296, /{ i64 6979321856, /' "$w"/ir/*-rt.ll
# bcore has one thread. Memory for each thread would cost a call to the system and a page at every start.
sed -i -E 's/ thread_local(\([a-z]+\))? / /; s/call [^@]*@llvm\.threadlocal\.address\.p0\(ptr [^@]*(@[^ ),]+)\)/getelementptr i8, ptr \1, i64 0/' "$w"/ir/*.ll
mkdir "$w/o"
ls "$w"/ir/*.ll | xargs -P "$(nproc)" -I{} sh -c 'clang -c '"$cflags"' -flto=full "$1" -o "$2/$(basename "$1").o"' _ {} "$w/o"
# Runs first and hands over to the original on a processor without AVX2.
clang -c -O2 -march=x86-64 -mno-sse -ffreestanding -fno-stack-protector -fno-pic -fno-jump-tables "$here/src/start.c" -o "$w/o/start.o"
# Copying and memory, in place of the C library's.
clang -c -O2 -march=x86-64-v3 -ffreestanding -fno-stack-protector -fno-pic "$here/src/memory.c" -o "$w/o/memory.o"
# Every page that a call touches costs it a page fault. So what all calls run comes first and each tool's code stays
# together, and the room for small blocks comes last, right behind the variables. In the compiled code a hash follows
# each name, and for some a second one.
grep -h '^define ' "$w"/ir/*.ll | grep -o '@"\{0,1\}[^"(]*' | tr -d '@"' > "$w/names"
names() { sed -n 's/.*\bfn \([A-Za-z_][A-Za-z_0-9.]*\).*/bcore\\.\1[$_]/p' "$here/src/$1.blood" | grep -f - "$w/names" || true; }
{
  printf '%s\n' room_at core_start _start _start_c __libc_start_main __init_libc __init_ssp static_init_tls __init_tls __init_tp __copy_tls __set_thread_area \
    libc_start_main_stage2 libc_start_init dummy dummy1 main exit _Exit __libc_exit_fini __funcs_on_exit __stdio_exit malloc free calloc realloc memcpy memmove memset \
    strlen getenv __strchrnul __getauxval __errno_location __syscall_ret poll fstat __fstatat open openat read write close
  grep -E 'std\.(rt\.(buf|block)_|push|bytes\.(r?find_byte|eq|starts_with|is_ascii|Bytes)\b)' "$w/names"
  for f in main sys ctx opts reader; do names $f; done
  grep -E 'std\.(bytes|vec|Vec|os|text)' "$w/names"
  for f in $(cd "$here/src" && ls *.blood | sed 's/\.blood$//'); do names $f; done
} | awk '!had[$0]++' > "$w/order"
echo 'unsigned char room[512 << 10] __attribute__((aligned(64)));' | clang -c -O2 -fno-pic -flto=full --target=x86_64-unknown-linux-gnu -x c - -o "$w/room.o"
m=${MUSL:-/usr/lib/x86_64-linux-musl}
clang -O2 -march=x86-64-v3 -flto=full -fuse-ld=lld -static -nostdlib -Wl,--gc-sections -Wl,-O2 -Wl,-s -Wl,--build-id=none \
  -Wl,-z,norelro -Wl,-z,noseparate-code -Wl,-e,core_start \
  -Wl,--symbol-ordering-file="$w/order" -Wl,--no-warn-symbol-ordering "$m/crt1.o" "$w"/o/*.o "$m/libc.a" "$(clang --print-libgcc-file-name)" "$w/room.o" -o "$out"
# bcore knows itself by the sign in start.c. Without it, two copies could start each other for ever.
head -c 4096 "$out" | grep -aq 'starts originals, never itself' || { echo "the sign isn't at the start of the file; check build.sh" >&2; rm "$out"; exit 1; }
