# All numbers

Measured on 23 December 2026 on the test machine, a virtual one with 8 processors of an AMD EPYC, 16 GB of memory and Linux 7.0, in Debian 13. bcore was built with Debian's clang 19 and has the SHA-256 `97e9abd716d84eabb285f0ffc6e193b21ee758f97ed76c8b2d5377c728abcc1f`. Beside it ran:

| | Version | How it was built |
|---|---|---|
| GNU | coreutils 9.7 | as Debian 13 ships it; `shasum` is Perl's |
| [uutils](https://github.com/uutils/coreutils) | 0.13.0 | the project's own static build |
| [toybox](https://landley.net/toybox/) | 0.8.15 | the project's own static build |
| [BusyBox](https://busybox.net) | 1.38.0 | from source with its default settings but without `tc`, static, with musl |
| [sbase](https://core.suckless.org/sbase/) | 21 December 2026 | from source as one program, `-O2`, static, with musl |
| FreeBSD | 15.1's tools as [chimerautils](https://github.com/chimera-linux/chimerautils) 15.1.2 brings them to Linux | from source, release build |

All files were in memory and `LC_ALL` was `C.UTF-8`. Each time is that of the whole process in milliseconds, and the middle of all runs, with the programs in shuffled order. The output went to `/dev/null`, after `|` into a pipe that someone reads, and after `>` into a new file. `-` means that a program doesn't have the tool or the option, and `\*` that its answer isn't GNU's: `wc` and `uniq -c` put other numbers of spaces, and so does FreeBSD's `nl` in part.

One command repeats it, with `--big` for the large files:

    python3 test/speed.py ./bcore /usr/bin --beside uutils=PROGRAM --beside toybox=PROGRAM --beside busybox=PROGRAM --beside sbase=PROGRAM --beside freebsd=FOLDER

**How to read the last column.** It compares with the fastest of all the others in that row. Within 3 in 100 counts as level. That is less than chance can do: between two halves of the same runs, the small rows differ by 2 in 100 and the large ones by 6, and one large row in ten by 18.

**The count: fastest of all in 71 of 100 rows, level in 15, behind in 14.**

Things to know about some rows:

- `md5sum`, `b2sum`, `sha1sum` and the other checksums of large files are GNU's speed because bcore leaves large files to the original, or is just as fast.
- `cat`, `head -c -5` and `tail -n +100` of a large file: uutils, BusyBox and FreeBSD's `cat` let the kernel move the data without looking at it. `/dev/null` takes it for nothing. For a pipe uutils does the same with `splice`, and then the reader sees changes made to the file after `cat` has finished. The originals never show those, so bcore doesn't do it.
- `timeout` and `nice` start `true`. toybox runs its own `true` instead of starting a program.

## Small files

200 runs each on a file of 200 lines, 11 KB, all on one processor.

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD | Against the best other |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `head -n 50 t` | 0.13 | 0.45 | 0.75 | 0.17 | 0.18 | 0.16 | 0.32 | 1.21x faster than sbase |
| `head -c -5 t` | 0.13 | 0.44 | 0.65 | - | 0.20 | - | - | 1.46x faster than BusyBox |
| `tail -n 20 t` | 0.12 | 0.40 | 0.69 | 0.15 | 0.16 | 0.14 | 0.28 | 1.17x faster than sbase |
| `tail -n +100 t` | 0.13 | 0.40 | 0.68 | 0.15 | 0.15 | 0.13 | 0.32 | level |
| `cat t` | 0.14 | 0.46 | 0.71 | 0.17 | 0.15 | 0.14 | 0.36 | level |
| `cat -n t` | 0.21 | 0.55 | 0.84 | - | 0.67 | - | 0.49 | 2.4x faster than FreeBSD |
| `nl -ba t` | 0.15 | 0.44 | 0.71 | 0.24 | 0.27 | 0.21 | 0.42 | 1.40x faster than sbase |
| `cut -c1-120 t` | 0.13 | 0.39 | 0.60 | 0.21 | 0.23 | 0.16 | 0.42 | 1.16x faster than sbase |
| `cut -d: -f2 t` | 0.14 | 0.40 | 0.65 | 0.24 | 0.24 | 0.21 | 0.55 | 1.46x faster than sbase |
| `wc -l t` | 0.13 | 0.51 | 0.59 | 0.16 | 0.17 | 0.32 | 0.36\* | 1.29x faster than toybox |
| `wc t` | 0.14 | 0.51 | 0.68 | 0.17\* | 0.18\* | 0.34\* | 0.40\* | 1.26x faster than toybox |
| `wc -m t` | 0.12 | 0.47 | 0.62 | 0.26 | 0.17 | 0.32 | 0.47\* | 1.34x faster than BusyBox |
| `uniq -c t` | 0.14 | 0.40 | 0.62 | 0.19 | 0.24 | 0.19 | 0.40\* | 1.34x faster than toybox |
| `tr a-z A-Z` | 0.13 | 0.39 | 0.63 | - | 0.16 | 0.40 | 0.43 | 1.16x faster than BusyBox |
| `tr -d \n` | 0.13 | 0.37 | 0.58 | - | 0.15 | 0.36 | 0.42 | 1.15x faster than BusyBox |
| `base64 -w0 t` | 0.13 | 0.40 | 0.55 | 0.18 | 0.15 | - | - | 1.22x faster than BusyBox |
| `base64 -d b64` | 0.13 | 0.39 | 0.55 | 0.29 | 0.18 | - | - | 1.43x faster than BusyBox |
| `seq 1 100` | 0.11 | 0.35 | 0.54 | 0.14 | 0.13 | 0.13 | 0.30 | 1.18x faster than sbase |
| `seq 1 3 100` | 0.10 | 0.35 | 0.50 | 0.13 | 0.11 | 0.11 | 0.29 | 1.12x faster than sbase |
| `sort t` | 0.14 | 0.47 | 1.02 | 0.22 | 0.24 | 0.19 | 1.28 | 1.39x faster than sbase |
| `sort -u t` | 0.15 | 0.48 | 1.07 | 0.23 | 0.25 | 0.20 | 1.35 | 1.35x faster than sbase |
| `sort -rn t` | 0.15 | 0.45 | 1.00 | 0.28 | 0.34 | 0.35 | 1.21 | 1.86x faster than toybox |
| `sort -k2 t` | 0.15 | 0.44 | 0.99 | 0.59 | 0.59 | 0.32 | 1.23 | 2.1x faster than sbase |
| `sort -t: -k2,2n t` | 0.16 | 0.46 | 0.98 | 0.29 | 0.33 | 0.23 | 1.24 | 1.45x faster than sbase |
| `sha1sum t` | 0.12 | 0.82 | 0.52 | 0.16 | 0.15 | 0.15 | - | 1.25x faster than BusyBox |
| `sha256sum t` | 0.13 | 0.89 | 0.57 | 0.75 | 0.16 | 0.16 | - | 1.21x faster than sbase |
| `sha384sum t` | 0.15 | 0.96 | 0.61 | 0.57 | 0.18 | 0.15 | - | level |
| `sha512sum t` | 0.15 | 0.99 | 0.62 | 0.58 | 0.18 | 0.16 | - | level |
| `b2sum t` | 0.13 | 0.40 | 0.56 | - | - | - | - | 3.1x faster than GNU |
| `md5sum t` | 0.13 | 0.80 | 0.52 | 0.16 | 0.15 | 0.13 | - | 1.05x slower than sbase |
| `shasum t` | 0.19 | 10.2 | - | - | - | - | - | 54x faster than GNU |
| `shasum -a 256 t` | 0.21 | 10.5 | - | - | - | - | - | 50x faster than GNU |
| `date` | 0.11 | 0.35 | 1.09 | 0.14 | 0.12 | 0.11 | 0.28 | level |
| `date -u +%s` | 0.11 | 0.36 | 0.59 | 0.14 | 0.13 | 0.13 | 0.29 | 1.12x faster than sbase |
| `basename /a/b.c` | 0.12 | 0.41 | 0.57 | 0.16 | 0.13 | 0.12 | 0.39 | 1.04x faster than sbase |
| `dirname /a/b.c` | 0.11 | 0.36 | 0.50 | 0.13 | 0.11 | 0.11 | 0.27 | 1.03x slower than sbase |
| `readlink -f t` | 0.11 | 0.36 | 0.53 | 0.14 | 0.13 | 0.11 | - | 1.06x faster than sbase |
| `realpath t` | 0.11 | 0.36 | 0.52 | 0.15 | 0.13 | - | 0.27 | 1.23x faster than BusyBox |
| `true` | 0.09 | 0.26 | 0.46 | 0.12 | 0.10 | 0.10 | 0.25 | 1.08x faster than sbase |
| `env A=1 true` | 0.36 | 0.59 | 0.90 | 0.37 | 0.36 | 0.35 | 0.49 | level |
| `timeout 5 true` | 0.42 | 0.75 | 1.06 | 0.26 | 0.47 | - | 0.61 | 1.63x slower than toybox |
| `nice -n 5 true` | 0.36 | 0.64 | 0.90 | 0.18 | 0.36 | 0.36 | 0.51 | 2.0x slower than toybox |
| `cp k3 new` | 0.14 | 0.58 | 0.83 | 0.17 | 0.15 | 0.14 | 0.34 | 1.04x faster than sbase |
| `mv k3 k4` | 0.11 | 0.53 | 0.66 | 0.15 | 0.12 | 0.12 | 0.30 | 1.04x faster than sbase |
| `rm -f k5` | 0.12 | 0.41 | 0.63 | 0.15 | 0.13 | 0.14 | 0.38 | 1.05x faster than BusyBox |
| `mkdir dd` | 0.13 | 0.55 | 0.66 | 0.17 | 0.14 | 0.13 | 0.30 | level |
| `touch t` | 0.11 | 0.42 | 0.61 | 0.14 | 0.13 | 0.12 | 0.29 | 1.06x faster than sbase |
| `ln -s t ll` | 0.14 | 0.44 | 0.72 | 0.16 | 0.14 | 0.14 | 0.76 | level |
| `chmod 644 t` | 0.13 | 0.47 | 0.76 | 0.17 | 0.15 | 0.14 | 0.33 | 1.07x faster than sbase |
| `mktemp ./mXXXXXX` | 0.13 | 0.41 | 0.61 | 0.16 | 0.14 | 0.13 | 0.31 | 1.07x faster than sbase |
| `cp t new` | 0.15 | 0.71 | 0.97 | 0.19 | 0.17 | 0.16 | 0.38 | 1.06x faster than sbase |
| `tee new` | 0.16 | 0.52 | 0.78 | 0.20 | 0.21 | 0.19 | 0.36 | 1.16x faster than sbase |
| `\| cat t` | 0.15 | 0.44 | 0.64 | 0.18 | 0.14 | 0.17 | 0.34 | level |
| `\| tail -n +100 t` | 0.15 | 0.47 | 0.78 | 0.18 | 0.20 | 0.17 | 0.35 | 1.08x faster than sbase |
| `\| tr a-z A-Z` | 0.17 | 0.49 | 0.83 | - | 0.23 | 0.52 | 0.56 | 1.36x faster than BusyBox |
| `\| seq 1 3 100` | 0.15 | 0.47 | 0.75 | 0.19 | 0.18 | 0.17 | 0.38 | 1.11x faster than sbase |
| `> cat t` | 0.15 | 0.50 | 0.81 | 0.19 | 0.17 | 0.16 | 0.38 | 1.06x faster than sbase |
| `> tail -n +100 t` | 0.16 | 0.47 | 0.83 | 0.18 | 0.18 | 0.15 | 0.37 | 1.05x slower than sbase |

## Large files

5 runs each on a file of 3.6 million lines, 201 MB, 100 runs for calls that take less than 10 ms, and fewer for what takes longer than two seconds.

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD | Against the best other |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `head -n 50 t` | 0.17 | 0.50 | 0.78 | 0.20 | 0.21 | 0.20 | 0.36 | 1.15x faster than sbase |
| `head -c -5 t` | 23.6 | 40.8 | 9.43 | - | 521 | - | - | 2.5x slower than uutils |
| `tail -n 20 t` | 0.27 | 0.79 | 1.10 | 0.30 | 2.26 | 51.7 | 0.58 | 1.14x faster than toybox |
| `tail -n +100 t` | 23.5 | 33.6 | 8.83 | 31.7 | 71.6 | 80.0 | 565 | 2.7x slower than uutils |
| `cat t` | 19.8 | 20.4 | 8.31 | 32.8 | 8.38 | 75.2 | 10.4 | 2.4x slower than uutils |
| `cat -n t` | 43.5 | 120 | 224 | - | 1753 | - | 1009 | 2.8x faster than GNU |
| `nl -ba t` | 88.3 | 285 | 375 | 1007 | 1432 | 577 | 295\* | 3.2x faster than GNU |
| `cut -c1-120 t` | 34.4 | 259 | 166 | 977 | 1310 | 333 | 1164 | 4.8x faster than uutils |
| `cut -d: -f2 t` | 91.8 | 221 | 221 | 1568 | 1735 | 1416 | 4601 | 2.4x faster than GNU |
| `wc -l t` | 36.3 | 41.7 | 45.6 | 389 | 594 | 4102 | 108\* | 1.15x faster than GNU |
| `wc t` | 37.7 | 227 | 300 | 258\* | 420 | 3705\* | 411\* | 6.0x faster than GNU |
| `wc -m t` | 32.6 | 283 | 36.7 | 2518 | 535 | 4010 | 2807\* | 1.12x faster than uutils |
| `uniq -c t` | 96.3 | 366 | 303 | 745 | 1783 | 749 | 646\* | 3.2x faster than uutils |
| `tr a-z A-Z` | 37.0 | 95.2 | 77.3 | - | 301 | 4759 | 1313 | 2.1x faster than uutils |
| `tr -d \n` | 50.4 | 88.2 | 85.9 | - | 262 | 4556 | 1206 | 1.70x faster than uutils |
| `base64 -w0 t` | 35.5 | 105 | 71.4 | 780 | 240 | - | - | 2.0x faster than uutils |
| `base64 -d b64` | 66.3 | 365 | 377 | 2919 | 1114 | - | - | 5.5x faster than GNU |
| `seq 1 20000000` | 7.08 | 115 | 275 | 2041 | 2916 | 3315 | 2520 | 16x faster than GNU |
| `seq 1 3 20000000` | 12.0 | 42.7 | 98.9 | 702 | 1028 | 1105 | 944 | 3.5x faster than GNU |
| `seq 9000000 -7 1` | 2.92 | 203 | 178 | 149 | 191 | 214 | 178 | 51x faster than toybox |
| `seq -w 1 2 9000000` | 8.00 | 688 | 35.0 | 646 | 662 | 747 | 621 | 4.4x faster than uutils |
| `sort t` | 242 | 360 | 231 | 985 | 1378 | 768 | 4027 | 1.05x slower than uutils |
| `sort -u t` | 220 | 393 | 228 | 972 | 1398 | 890 | 3999 | 1.03x faster than uutils |
| `sort -rn t` | 234 | 316 | 322 | 3449 | 6839 | 8724 | 3754 | 1.35x faster than GNU |
| `sort -k2 t` | 621 | 1065 | 2903 | 54319 | 54258 | 35968 | 15606 | 1.72x faster than GNU |
| `sort -t: -k2,2n t` | 350 | 494 | 516 | 2676 | 3500 | 1348 | 6115 | 1.41x faster than GNU |
| `sha1sum t` | 110 | 111 | 112 | 534 | 131 | 701 | - | level |
| `sha256sum t` | 131 | 131 | 139 | 11827 | 162 | 697 | - | level |
| `sha384sum t` | 223 | 219 | 258 | 8764 | 455 | 487 | - | level |
| `sha512sum t` | 212 | 207 | 299 | 8180 | 444 | 475 | - | level |
| `b2sum t` | 197 | 198 | 260 | - | - | - | - | level |
| `md5sum t` | 238 | 237 | 291 | 490 | 318 | 355 | - | level |
| `shasum t` | 126 | 296 | - | - | - | - | - | 2.4x faster than GNU |
| `shasum -a 256 t` | 124 | 513 | - | - | - | - | - | 4.1x faster than GNU |
| `cp t new` | 93.4 | 94.7 | 95.8 | 89.4 | 95.9 | 195 | 92.5 | 1.04x slower than toybox |
| `tee new` | 91.4 | 111 | 87.6 | 117 | 248 | 208 | 98.1 | 1.04x slower than uutils |
| `\| cat t` | 75.5 | 94.9 | 31.4 | 106 | 48.6 | 237 | 46.4 | 2.4x slower than uutils |
| `\| tail -n +100 t` | 98.5 | 99.6 | 40.2 | 99.0 | 267 | 222 | 905 | 2.5x slower than uutils |
| `\| tr a-z A-Z` | 86.3 | 151 | 114 | - | 494 | 5955 | 1432 | 1.32x faster than uutils |
| `\| seq 1 3 9000000` | 15.3 | 33.0 | 38.4 | 391 | 537 | 569 | 467 | 2.2x faster than GNU |
| `> cat t` | 77.8 | 72.3 | 77.8 | 87.0 | 84.1 | 159 | 75.7 | 1.08x slower than GNU |
| `> tail -n +100 t` | 67.9 | 83.1 | 79.7 | 95.8 | 164 | 160 | 654 | 1.17x faster than uutils |

## Memory

The most each process had in memory, in MB. First with the small file:

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD |
|---|--:|--:|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.4 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 1.6 |
| `head -c -5 t` | 0.4 | 1.9 | 4.7 | - | 0.6 | - | - |
| `tail -n 20 t` | 0.4 | 2.0 | 5.0 | 0.5 | 0.6 | 0.4 | 1.6 |
| `tail -n +100 t` | 0.4 | 1.9 | 5.0 | 0.5 | 0.6 | 0.4 | 1.7 |
| `cat t` | 0.3 | 1.8 | 4.3 | 0.5 | 0.6 | 0.3 | 1.8 |
| `cat -n t` | 0.4 | 1.9 | 4.5 | - | 0.6 | - | 1.9 |
| `nl -ba t` | 0.5 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.0 |
| `cut -c1-120 t` | 0.5 | 1.9 | 4.9 | 0.5 | 0.6 | 0.3 | 2.0 |
| `cut -d: -f2 t` | 0.4 | 1.9 | 4.9 | 0.5 | 0.6 | 0.3 | 2.0 |
| `wc -l t` | 0.3 | 2.6 | 4.6 | 0.5 | 0.6 | 0.4 | 2.1 |
| `wc t` | 0.3 | 2.3 | 4.6 | 0.5 | 0.6 | 0.4 | 2.2 |
| `wc -m t` | 0.3 | 2.3 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `uniq -c t` | 0.4 | 1.9 | 4.5 | 0.5 | 0.6 | 0.4 | 1.9 |
| `tr a-z A-Z` | 0.4 | 1.9 | 4.4 | - | 0.6 | 0.4 | 1.9 |
| `tr -d \n` | 0.4 | 1.9 | 4.4 | - | 0.6 | 0.4 | 1.9 |
| `base64 -w0 t` | 0.4 | 2.0 | 4.6 | 0.5 | 0.7 | - | - |
| `base64 -d b64` | 0.5 | 1.9 | 4.5 | 0.5 | 0.6 | - | - |
| `seq 1 100` | 0.4 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `seq 1 3 100` | 0.4 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `sort t` | 0.5 | 2.0 | 5.7 | 0.5 | 0.6 | 0.4 | 4.2 |
| `sort -u t` | 0.5 | 2.0 | 5.7 | 0.5 | 0.6 | 0.4 | 4.2 |
| `sort -rn t` | 0.5 | 2.0 | 5.7 | 0.5 | 0.6 | 0.4 | 4.2 |
| `sort -k2 t` | 0.6 | 2.0 | 5.8 | 0.5 | 0.6 | 0.4 | 4.3 |
| `sort -t: -k2,2n t` | 0.5 | 2.0 | 5.8 | 0.5 | 0.6 | 0.4 | 4.2 |
| `sha1sum t` | 0.5 | 4.3 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `sha256sum t` | 0.5 | 4.3 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `sha384sum t` | 0.5 | 4.3 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `sha512sum t` | 0.5 | 4.3 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `b2sum t` | 0.5 | 2.0 | 4.6 | - | - | - | - |
| `md5sum t` | 0.5 | 4.2 | 4.5 | 0.5 | 0.7 | 0.4 | - |
| `shasum t` | 0.5 | 8.2 | - | - | - | - | - |
| `shasum -a 256 t` | 0.5 | 8.3 | - | - | - | - | - |
| `date` | 0.4 | 1.9 | 5.2 | 0.6 | 0.6 | 0.4 | 1.8 |
| `date -u +%s` | 0.5 | 2.1 | 5.0 | 0.5 | 0.6 | 0.4 | 1.9 |
| `basename /a/b.c` | 0.3 | 1.9 | 4.3 | 0.5 | 0.5 | 0.3 | 2.0 |
| `dirname /a/b.c` | 0.4 | 1.9 | 4.3 | 0.5 | 0.4 | 0.3 | 1.7 |
| `readlink -f t` | 0.4 | 1.8 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `realpath t` | 0.4 | 1.9 | 4.4 | 0.5 | 0.6 | - | 1.7 |
| `true` | 0.3 | 1.4 | 3.4 | 0.5 | 0.4 | 0.4 | 1.4 |
| `env A=1 true` | 1.4 | 1.4 | 1.4 | 1.4 | 1.4 | 1.4 | 1.4 |
| `timeout 5 true` | 0.4 | 2.0 | 4.6 | 0.5 | 1.4 | - | 1.6 |
| `nice -n 5 true` | 1.4 | 1.4 | 1.4 | 0.5 | 1.4 | 1.4 | 1.4 |
| `cp k3 new` | 0.4 | 2.3 | 5.0 | 0.5 | 0.6 | 0.4 | 1.5 |
| `mv k3 k4` | 0.4 | 2.4 | 4.9 | 0.5 | 0.6 | 0.4 | 1.6 |
| `rm -f k5` | 0.4 | 1.9 | 4.6 | 0.5 | 0.5 | 0.5 | 1.8 |
| `mkdir dd` | 0.3 | 2.3 | 4.6 | 0.5 | 0.6 | 0.4 | 1.5 |
| `touch t` | 0.4 | 1.9 | 4.6 | 0.5 | 0.5 | 0.4 | 1.5 |
| `ln -s t ll` | 0.3 | 1.9 | 4.5 | 0.5 | 0.5 | 0.4 | 3.7 |
| `chmod 644 t` | 0.3 | 1.9 | 4.7 | 0.5 | 0.5 | 0.3 | 1.5 |
| `mktemp ./mXXXXXX` | 0.4 | 1.9 | 4.3 | 0.5 | 0.6 | 0.4 | 1.6 |
| `cp t new` | 0.4 | 2.4 | 5.0 | 0.5 | 0.6 | 0.4 | 1.4 |
| `tee new` | 0.4 | 1.9 | 4.5 | 0.5 | 0.7 | 0.4 | 1.4 |
| `\| cat t` | 0.3 | 1.9 | 4.3 | 0.5 | 0.6 | 0.3 | 1.8 |
| `\| tail -n +100 t` | 0.4 | 1.9 | 5.0 | 0.5 | 0.6 | 0.4 | 1.6 |
| `\| tr a-z A-Z` | 0.4 | 1.9 | 4.4 | - | 0.6 | 0.4 | 1.9 |
| `\| seq 1 3 100` | 0.4 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.2 |
| `> cat t` | 0.3 | 1.8 | 4.3 | 0.5 | 0.6 | 0.3 | 1.8 |
| `> tail -n +100 t` | 0.4 | 1.9 | 5.0 | 0.5 | 0.6 | 0.4 | 1.6 |

With the large file:

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD |
|---|--:|--:|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.4 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 1.6 |
| `head -c -5 t` | 0.5 | 1.9 | 4.7 | - | 0.6 | - | - |
| `tail -n 20 t` | 0.4 | 2.0 | 5.1 | 0.5 | 0.6 | 0.4 | 1.7 |
| `tail -n +100 t` | 0.5 | 1.9 | 5.0 | 0.5 | 0.6 | 0.4 | 1.7 |
| `cat t` | 0.4 | 2.0 | 4.3 | 0.5 | 0.6 | 0.3 | 1.8 |
| `cat -n t` | 0.4 | 2.3 | 4.5 | - | 0.6 | - | 2.0 |
| `nl -ba t` | 0.7 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.0 |
| `cut -c1-120 t` | 0.7 | 1.9 | 4.9 | 0.5 | 0.6 | 0.3 | 2.0 |
| `cut -d: -f2 t` | 0.6 | 1.9 | 4.9 | 0.5 | 0.6 | 0.3 | 2.0 |
| `wc -l t` | 0.5 | 2.5 | 4.6 | 0.5 | 0.6 | 0.4 | 2.2 |
| `wc t` | 0.5 | 2.2 | 4.6 | 0.5 | 0.6 | 0.4 | 2.1 |
| `wc -m t` | 0.5 | 2.2 | 4.8 | 0.5 | 0.6 | 0.4 | 2.2 |
| `uniq -c t` | 0.6 | 2.0 | 4.7 | 0.5 | 0.6 | 0.4 | 2.0 |
| `tr a-z A-Z` | 0.4 | 1.8 | 4.4 | - | 0.6 | 0.4 | 1.9 |
| `tr -d \n` | 0.5 | 1.9 | 4.4 | - | 0.6 | 0.4 | 1.9 |
| `base64 -w0 t` | 0.4 | 2.0 | 4.6 | 0.5 | 0.6 | - | - |
| `base64 -d b64` | 0.7 | 1.9 | 4.5 | 0.5 | 0.6 | - | - |
| `seq 1 20000000` | 0.6 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `seq 1 3 20000000` | 0.7 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `seq 9000000 -7 1` | 0.6 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.0 |
| `seq -w 1 2 9000000` | 0.6 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `sort t` | 303.9 | 633.2 | 279.8 | 260.6 | 259.5 | 286.8 | 965.4 |
| `sort -u t` | 303.5 | 633.1 | 279.9 | 260.6 | 259.5 | 286.8 | 965.3 |
| `sort -rn t` | 302.5 | 633.1 | 444.7 | 260.6 | 259.5 | 286.8 | 1047.5 |
| `sort -k2 t` | 412.3 | 633.0 | 335.1 | 260.6 | 259.5 | 286.8 | 1761.1 |
| `sort -t: -k2,2n t` | 302.4 | 633.1 | 389.9 | 260.6 | 259.5 | 286.8 | 1404.9 |
| `sha1sum t` | 0.6 | 4.3 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `sha256sum t` | 0.5 | 4.3 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `sha384sum t` | 4.2 | 4.4 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `sha512sum t` | 4.2 | 4.4 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `b2sum t` | 2.0 | 2.1 | 4.6 | - | - | - | - |
| `md5sum t` | 4.1 | 4.2 | 4.5 | 0.5 | 0.7 | 0.4 | - |
| `shasum t` | 0.6 | 8.2 | - | - | - | - | - |
| `shasum -a 256 t` | 0.5 | 8.1 | - | - | - | - | - |
| `cp t new` | 0.4 | 2.3 | 5.0 | 0.5 | 0.6 | 0.4 | 1.5 |
| `tee new` | 0.4 | 1.9 | 4.5 | 0.5 | 0.7 | 0.4 | 1.4 |
| `\| cat t` | 0.4 | 1.9 | 4.3 | 0.5 | 0.6 | 0.3 | 1.8 |
| `\| tail -n +100 t` | 0.5 | 1.9 | 5.0 | 0.5 | 0.6 | 0.4 | 1.6 |
| `\| tr a-z A-Z` | 0.4 | 1.9 | 4.4 | - | 0.6 | 0.4 | 1.9 |
| `\| seq 1 3 9000000` | 0.7 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 2.2 |
| `> cat t` | 0.4 | 2.1 | 4.3 | 0.5 | 0.6 | 0.3 | 1.8 |
| `> tail -n +100 t` | 0.5 | 2.0 | 5.0 | 0.5 | 0.6 | 0.4 | 1.6 |

## Size on disk

| | MB | |
|---|--:|---|
| sbase | 0.49 | one static file for 100 tools |
| bcore | 0.69 | one static file for 38 |
| toybox | 0.78 | one static file for 243 |
| FreeBSD | 0.82 | 29 of the 38 tools, and they need shared libraries |
| BusyBox | 1.24 | one static file for 407 |
| GNU | 2.40 | 37 of the 38 tools, and they need shared libraries |
| uutils | 13.68 | one static file for 106 |

toybox, BusyBox, sbase and uutils contain many tools that bcore doesn't have.
