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
mkdir "$w/o"
ls "$w"/ir/*.ll | xargs -P "$(nproc)" -I{} sh -c 'clang -c '"$cflags"' -flto=full "$1" -o "$2/$(basename "$1").o"' _ {} "$w/o"
# Runs first and hands over to the original on a processor without AVX2.
clang -c -O2 -march=x86-64 -mno-sse -ffreestanding -fno-stack-protector -fno-pic -fno-jump-tables "$here/src/start.c" -o "$w/o/start.o"
# Copies and large blocks, in place of the C library's.
clang -c -O2 -march=x86-64-v3 -ffreestanding -fno-stack-protector -fno-pic "$here/src/memory.c" -o "$w/o/memory.o"
m=${MUSL:-/usr/lib/x86_64-linux-musl}
clang -O2 -march=x86-64-v3 -flto=full -fuse-ld=lld -static -nostdlib -Wl,--gc-sections -Wl,-O2 -Wl,-s -Wl,--build-id=none \
  -Wl,--wrap=__mmap -Wl,-z,norelro -Wl,-z,noseparate-code -Wl,-e,core_start "$m/crt1.o" "$m/crti.o" "$w"/o/*.o "$m/libc.a" "$(clang --print-libgcc-file-name)" "$m/crtn.o" -o "$out"
