# All numbers

Measured on 23 December 2026 on the test machine, a virtual one with 8 processors of an AMD EPYC, 16 GB of memory and Linux 7.0, in Debian 13. bcore was built with Debian's clang 19 and has the SHA-256 `f4249c1d25c102910f626e532cb6a199f7194a550a3be48924d8eb96e32d742f`. Since then only the questions of `rm` have changed. Beside it ran:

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

**How to read the last column.** It compares with the fastest of all the others in that row. Within 3 in 100 counts as tied. That is less than chance can do: between two halves of the same runs, the small rows differ by 2 in 100 and the large ones by 6, and one large row in ten by 18.

**Fastest in 63 of 100 tests, tied in 21, behind in 16.**

Things to know about some rows:

- `md5sum`, `b2sum`, `sha1sum` and the other checksums of large files are GNU's speed because bcore leaves large files to the original, or is just as fast.
- `cat`, `head -c -5` and `tail -n +100` of a large file: uutils, BusyBox and FreeBSD's `cat` let the kernel move the data without looking at it. `/dev/null` takes it for nothing. For a pipe uutils does the same with `splice`, and then the reader sees changes made to the file after `cat` has finished. The originals never show those, so bcore doesn't do it.
- `timeout` and `nice` start `true`. toybox runs its own `true` instead of starting a program.

## Small files

200 runs each on a file of 200 lines, 11 KB, all on one processor.

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD | Against the best other |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `head -n 50 t` | 0.10 | 0.31 | 0.53 | 0.11 | 0.11 | 0.11 | 0.23 | 1.11x faster than toybox |
| `head -c -5 t` | 0.11 | 0.33 | 0.51 | - | 0.15 | - | - | 1.35x faster than BusyBox |
| `tail -n 20 t` | 0.11 | 0.35 | 0.63 | 0.13 | 0.14 | 0.13 | 0.26 | 1.12x faster than sbase |
| `tail -n +100 t` | 0.11 | 0.33 | 0.60 | 0.12 | 0.12 | 0.10 | 0.26 | 1.04x slower than sbase |
| `cat t` | 0.11 | 0.36 | 0.55 | 0.13 | 0.11 | 0.11 | 0.28 | 1.07x slower than sbase |
| `cat -n t` | 0.18 | 0.46 | 0.74 | - | 0.57 | - | 0.40 | 2.2x faster than FreeBSD |
| `nl -ba t` | 0.16 | 0.46 | 0.83 | 0.24 | 0.27 | 0.21 | 0.44 | 1.29x faster than sbase |
| `cut -c1-120 t` | 0.17 | 0.48 | 0.88 | 0.24 | 0.26 | 0.19 | 0.51 | 1.06x faster than sbase |
| `cut -d: -f2 t` | 0.19 | 0.54 | 1.02 | 0.29 | 0.29 | 0.27 | 0.72 | 1.37x faster than sbase |
| `wc -l t` | 0.17 | 0.67 | 0.87 | 0.20 | 0.21 | 0.40 | 0.46\* | 1.19x faster than toybox |
| `wc t` | 0.17 | 0.62 | 0.95 | 0.20\* | 0.22\* | 0.42\* | 0.49\* | 1.20x faster than toybox |
| `wc -m t` | 0.14 | 0.49 | 0.72 | 0.27 | 0.17 | 0.33 | 0.50\* | 1.26x faster than BusyBox |
| `uniq -c t` | 0.12 | 0.35 | 0.58 | 0.16 | 0.21 | 0.16 | 0.35\* | 1.30x faster than toybox |
| `tr a-z A-Z` | 0.12 | 0.35 | 0.60 | - | 0.14 | 0.36 | 0.40 | 1.09x faster than BusyBox |
| `tr -d \n` | 0.13 | 0.35 | 0.61 | - | 0.14 | 0.35 | 0.41 | 1.08x faster than BusyBox |
| `base64 -w0 t` | 0.14 | 0.43 | 0.67 | 0.20 | 0.15 | - | - | 1.10x faster than BusyBox |
| `base64 -d b64` | 0.15 | 0.47 | 0.72 | 0.32 | 0.20 | - | - | 1.36x faster than BusyBox |
| `seq 1 100` | 0.11 | 0.35 | 0.57 | 0.14 | 0.12 | 0.12 | 0.29 | 1.15x faster than sbase |
| `seq 1 3 100` | 0.10 | 0.33 | 0.54 | 0.12 | 0.11 | 0.11 | 0.28 | 1.06x faster than sbase |
| `sort t` | 0.14 | 0.42 | 1.03 | 0.20 | 0.22 | 0.18 | 1.13 | 1.26x faster than sbase |
| `sort -u t` | 0.14 | 0.43 | 1.05 | 0.20 | 0.22 | 0.18 | 1.19 | 1.30x faster than sbase |
| `sort -rn t` | 0.17 | 0.50 | 1.22 | 0.31 | 0.39 | 0.41 | 1.37 | 1.80x faster than toybox |
| `sort -k2 t` | 0.20 | 0.61 | 1.43 | 0.68 | 0.71 | 0.39 | 1.79 | 1.93x faster than sbase |
| `sort -t: -k2,2n t` | 0.19 | 0.53 | 1.26 | 0.33 | 0.38 | 0.27 | 1.52 | 1.40x faster than sbase |
| `sha1sum t` | 0.13 | 0.88 | 0.62 | 0.16 | 0.15 | 0.15 | - | 1.15x faster than BusyBox |
| `sha256sum t` | 0.14 | 1.04 | 0.70 | 0.75 | 0.17 | 0.16 | - | 1.16x faster than sbase |
| `sha384sum t` | 0.16 | 0.96 | 0.67 | 0.58 | 0.18 | 0.15 | - | tied |
| `sha512sum t` | 0.17 | 1.10 | 0.74 | 0.62 | 0.20 | 0.17 | - | tied |
| `b2sum t` | 0.15 | 0.42 | 0.64 | - | - | - | - | 2.9x faster than GNU |
| `md5sum t` | 0.14 | 0.84 | 0.59 | 0.16 | 0.16 | 0.13 | - | 1.07x slower than sbase |
| `shasum t` | 0.22 | 10.8 | - | - | - | - | - | 48x faster than GNU |
| `shasum -a 256 t` | 0.18 | 9.75 | - | - | - | - | - | 56x faster than GNU |
| `date` | 0.11 | 0.34 | 1.16 | 0.13 | 0.12 | 0.11 | 0.27 | tied |
| `date -u +%s` | 0.11 | 0.35 | 0.66 | 0.14 | 0.12 | 0.12 | 0.28 | 1.08x faster than sbase |
| `basename /a/b.c` | 0.08 | 0.29 | 0.43 | 0.11 | 0.09 | 0.08 | 0.29 | tied |
| `dirname /a/b.c` | 0.10 | 0.33 | 0.47 | 0.12 | 0.10 | 0.10 | 0.24 | tied |
| `readlink -f t` | 0.09 | 0.32 | 0.51 | 0.12 | 0.11 | 0.09 | - | tied |
| `realpath t` | 0.11 | 0.37 | 0.60 | 0.14 | 0.13 | - | 0.27 | 1.18x faster than BusyBox |
| `true` | 0.09 | 0.25 | 0.46 | 0.11 | 0.09 | 0.09 | 0.25 | tied |
| `env A=1 true` | 0.31 | 0.52 | 0.81 | 0.31 | 0.30 | 0.30 | 0.42 | 1.04x slower than sbase |
| `timeout 5 true` | 0.35 | 0.61 | 0.86 | 0.20 | 0.37 | - | 0.53 | 1.73x slower than toybox |
| `nice -n 5 true` | 0.27 | 0.49 | 0.65 | 0.12 | 0.26 | 0.27 | 0.39 | 2.2x slower than toybox |
| `cp k3 new` | 0.11 | 0.48 | 0.70 | 0.13 | 0.11 | 0.11 | 0.29 | tied |
| `mv k3 k4` | 0.11 | 0.50 | 0.64 | 0.13 | 0.11 | 0.11 | 0.28 | tied |
| `rm -f k5` | 0.10 | 0.34 | 0.54 | 0.12 | 0.10 | 0.11 | 0.32 | tied |
| `mkdir dd` | 0.10 | 0.42 | 0.50 | 0.13 | 0.10 | 0.10 | 0.24 | 1.04x slower than sbase |
| `touch t` | 0.10 | 0.32 | 0.50 | 0.11 | 0.09 | 0.09 | 0.23 | 1.04x slower than BusyBox |
| `ln -s t ll` | 0.11 | 0.36 | 0.58 | 0.13 | 0.11 | 0.11 | 0.57 | 1.04x slower than sbase |
| `chmod 644 t` | 0.09 | 0.32 | 0.53 | 0.11 | 0.09 | 0.09 | 0.23 | tied |
| `mktemp ./mXXXXXX` | 0.11 | 0.35 | 0.54 | 0.12 | 0.11 | 0.11 | 0.26 | 1.03x faster than BusyBox |
| `cp t new` | 0.13 | 0.55 | 0.79 | 0.16 | 0.14 | 0.14 | 0.32 | tied |
| `tee new` | 0.15 | 0.43 | 0.67 | 0.17 | 0.17 | 0.16 | 0.31 | 1.08x faster than sbase |
| `\| cat t` | 0.15 | 0.43 | 0.67 | 0.17 | 0.14 | 0.17 | 0.35 | 1.09x slower than BusyBox |
| `\| tail -n +100 t` | 0.14 | 0.39 | 0.70 | 0.15 | 0.16 | 0.14 | 0.31 | tied |
| `\| tr a-z A-Z` | 0.14 | 0.39 | 0.65 | - | 0.19 | 0.43 | 0.44 | 1.29x faster than BusyBox |
| `\| seq 1 3 100` | 0.13 | 0.38 | 0.57 | 0.15 | 0.14 | 0.14 | 0.33 | 1.08x faster than sbase |
| `> cat t` | 0.12 | 0.36 | 0.57 | 0.13 | 0.11 | 0.12 | 0.28 | tied |
| `> tail -n +100 t` | 0.12 | 0.37 | 0.63 | 0.14 | 0.14 | 0.12 | 0.29 | tied |

## Large files

5 runs each on a file of 3.6 million lines, 201 MB, 100 runs for calls that take less than 10 ms, and fewer for what takes longer than two seconds.

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD | Against the best other |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `head -n 50 t` | 0.18 | 0.52 | 0.85 | 0.20 | 0.21 | 0.20 | 0.36 | 1.11x faster than toybox |
| `head -c -5 t` | 23.7 | 34.1 | 10.6 | - | 526 | - | - | 2.2x slower than uutils |
| `tail -n 20 t` | 0.27 | 0.72 | 1.22 | 0.29 | 2.16 | 51.1 | 0.55 | 1.06x faster than toybox |
| `tail -n +100 t` | 20.6 | 32.1 | 10.0 | 32.2 | 79.0 | 81.2 | 559 | 2.1x slower than uutils |
| `cat t` | 18.7 | 19.5 | 7.87 | 30.0 | 7.78 | 72.3 | 10.3 | 2.4x slower than BusyBox |
| `cat -n t` | 33.9 | 101 | 199 | - | 1522 | - | 886 | 3.0x faster than GNU |
| `nl -ba t` | 72.2 | 292 | 319 | 921 | 1347 | 513 | 266\* | 3.7x faster than FreeBSD |
| `cut -c1-120 t` | 37.8 | 276 | 158 | 961 | 1260 | 291 | 1130 | 4.2x faster than uutils |
| `cut -d: -f2 t` | 52.7 | 156 | 210 | 1145 | 1316 | 1053 | 3442 | 3.0x faster than GNU |
| `wc -l t` | 34.5 | 39.2 | 36.4 | 263 | 417 | 3457 | 88.7\* | 1.05x faster than uutils |
| `wc t` | 31.3 | 210 | 234 | 239\* | 406 | 3344\* | 353\* | 6.7x faster than GNU |
| `wc -m t` | 26.9 | 187 | 27.2 | 1943 | 362 | 3129 | 1989\* | tied |
| `uniq -c t` | 76.8 | 223 | 229 | 510 | 1357 | 564 | 454\* | 2.9x faster than GNU |
| `tr a-z A-Z` | 24.6 | 77.2 | 61.4 | - | 205 | 4203 | 1018 | 2.5x faster than uutils |
| `tr -d \n` | 47.1 | 80.1 | 75.5 | - | 234 | 3968 | 1073 | 1.60x faster than uutils |
| `base64 -w0 t` | 38.2 | 99.2 | 73.2 | 786 | 249 | - | - | 1.92x faster than uutils |
| `base64 -d b64` | 48.0 | 276 | 288 | 2493 | 855 | - | - | 5.7x faster than GNU |
| `seq 1 20000000` | 6.14 | 104 | 230 | 1796 | 2559 | 2839 | 2211 | 17x faster than GNU |
| `seq 1 3 20000000` | 10.5 | 37.3 | 71.3 | 590 | 860 | 917 | 730 | 3.6x faster than GNU |
| `seq 9000000 -7 1` | 2.45 | 145 | 153 | 111 | 155 | 166 | 132 | 45x faster than toybox |
| `seq -w 1 2 9000000` | 6.91 | 513 | 26.0 | 484 | 514 | 574 | 454 | 3.8x faster than uutils |
| `sort t` | 174 | 289 | 188 | 774 | 1216 | 625 | 3982 | 1.08x faster than uutils |
| `sort -u t` | 190 | 339 | 206 | 815 | 1278 | 723 | 3544 | 1.08x faster than uutils |
| `sort -rn t` | 188 | 267 | 289 | 3110 | 6170 | 8451 | 3546 | 1.42x faster than GNU |
| `sort -k2 t` | 490 | 783 | 1958 | 30989 | 31301 | 23236 | 10629 | 1.60x faster than GNU |
| `sort -t: -k2,2n t` | 279 | 406 | 340 | 1762 | 2548 | 1047 | 4090 | 1.22x faster than uutils |
| `sha1sum t` | 96.1 | 99.4 | 99.0 | 439 | 115 | 605 | - | 1.03x faster than uutils |
| `sha256sum t` | 98.9 | 101 | 100.0 | 10005 | 123 | 524 | - | tied |
| `sha384sum t` | 157 | 160 | 205 | 7021 | 370 | 369 | - | tied |
| `sha512sum t` | 170 | 168 | 216 | 6893 | 394 | 392 | - | tied |
| `b2sum t` | 156 | 156 | 225 | - | - | - | - | tied |
| `md5sum t` | 211 | 213 | 252 | 388 | 267 | 299 | - | tied |
| `shasum t` | 100 | 191 | - | - | - | - | - | 1.90x faster than GNU |
| `shasum -a 256 t` | 102 | 348 | - | - | - | - | - | 3.4x faster than GNU |
| `cp t new` | 59.9 | 64.7 | 63.1 | 63.5 | 62.3 | 124 | 69.0 | 1.04x faster than BusyBox |
| `tee new` | 49.6 | 66.0 | 57.5 | 78.9 | 175 | 173 | 65.1 | 1.16x faster than uutils |
| `\| cat t` | 44.8 | 55.8 | 21.6 | 57.8 | 36.2 | 155 | 30.8 | 2.1x slower than uutils |
| `\| tail -n +100 t` | 54.6 | 71.6 | 23.7 | 62.4 | 153 | 138 | 592 | 2.3x slower than uutils |
| `\| tr a-z A-Z` | 64.5 | 98.1 | 85.3 | - | 355 | 4342 | 1180 | 1.32x faster than uutils |
| `\| seq 1 3 9000000` | 12.2 | 30.1 | 39.3 | 294 | 425 | 486 | 340 | 2.5x faster than GNU |
| `> cat t` | 61.1 | 59.1 | 61.4 | 69.5 | 58.5 | 130 | 62.3 | 1.04x slower than BusyBox |
| `> tail -n +100 t` | 58.9 | 73.6 | 60.6 | 78.9 | 132 | 137 | 589 | 1.03x faster than uutils |

## Memory

The most each process had in memory, in MB. First with the small file:

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD |
|---|--:|--:|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.5 | 1.9 | 3.8 | 0.4 | 0.5 | 0.3 | 1.6 |
| `head -c -5 t` | 0.5 | 1.9 | 3.9 | - | 0.5 | - | - |
| `tail -n 20 t` | 0.5 | 2.0 | 4.2 | 0.4 | 0.6 | 0.4 | 1.6 |
| `tail -n +100 t` | 0.5 | 2.0 | 4.2 | 0.4 | 0.6 | 0.4 | 1.7 |
| `cat t` | 0.4 | 1.9 | 3.7 | 0.5 | 0.5 | 0.3 | 1.8 |
| `cat -n t` | 0.4 | 1.9 | 3.8 | - | 0.6 | - | 1.8 |
| `nl -ba t` | 0.5 | 1.9 | 4.0 | 0.5 | 0.6 | 0.4 | 2.0 |
| `cut -c1-120 t` | 0.5 | 1.8 | 4.2 | 0.5 | 0.6 | 0.3 | 1.9 |
| `cut -d: -f2 t` | 0.4 | 1.9 | 4.2 | 0.5 | 0.6 | 0.3 | 1.9 |
| `wc -l t` | 0.4 | 2.4 | 4.0 | 0.4 | 0.6 | 0.4 | 2.1 |
| `wc t` | 0.4 | 2.3 | 4.0 | 0.4 | 0.6 | 0.4 | 2.0 |
| `wc -m t` | 0.4 | 2.2 | 4.1 | 0.5 | 0.6 | 0.4 | 2.2 |
| `uniq -c t` | 0.4 | 2.0 | 3.9 | 0.4 | 0.6 | 0.4 | 2.0 |
| `tr a-z A-Z` | 0.5 | 1.9 | 3.9 | - | 0.6 | 0.4 | 1.9 |
| `tr -d \n` | 0.5 | 1.9 | 3.9 | - | 0.6 | 0.4 | 1.9 |
| `base64 -w0 t` | 0.4 | 1.8 | 4.0 | 0.5 | 0.6 | - | - |
| `base64 -d b64` | 0.4 | 1.9 | 3.9 | 0.5 | 0.6 | - | - |
| `seq 1 100` | 0.5 | 1.9 | 4.3 | 0.4 | 0.6 | 0.4 | 2.1 |
| `seq 1 3 100` | 0.5 | 2.0 | 4.3 | 0.4 | 0.6 | 0.4 | 2.0 |
| `sort t` | 0.5 | 2.0 | 5.1 | 0.4 | 0.6 | 0.4 | 4.1 |
| `sort -u t` | 0.5 | 1.9 | 5.0 | 0.4 | 0.6 | 0.4 | 4.2 |
| `sort -rn t` | 0.5 | 2.0 | 5.0 | 0.4 | 0.6 | 0.4 | 4.2 |
| `sort -k2 t` | 0.6 | 2.0 | 5.2 | 0.4 | 0.6 | 0.4 | 4.2 |
| `sort -t: -k2,2n t` | 0.5 | 2.0 | 5.2 | 0.4 | 0.6 | 0.4 | 4.3 |
| `sha1sum t` | 0.4 | 4.4 | 4.0 | 0.4 | 0.6 | 0.4 | - |
| `sha256sum t` | 0.4 | 4.2 | 4.1 | 0.4 | 0.6 | 0.4 | - |
| `sha384sum t` | 0.5 | 4.3 | 4.1 | 0.4 | 0.6 | 0.4 | - |
| `sha512sum t` | 0.5 | 4.3 | 4.1 | 0.4 | 0.6 | 0.4 | - |
| `b2sum t` | 0.4 | 2.0 | 4.2 | - | - | - | - |
| `md5sum t` | 0.4 | 4.1 | 4.1 | 0.4 | 0.6 | 0.4 | - |
| `shasum t` | 0.4 | 8.3 | - | - | - | - | - |
| `shasum -a 256 t` | 0.4 | 8.1 | - | - | - | - | - |
| `date` | 0.4 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 1.8 |
| `date -u +%s` | 0.5 | 2.1 | 4.6 | 0.5 | 0.6 | 0.4 | 1.9 |
| `basename /a/b.c` | 0.3 | 2.0 | 4.0 | 0.5 | 0.5 | 0.3 | 2.0 |
| `dirname /a/b.c` | 0.3 | 1.9 | 3.9 | 0.5 | 0.4 | 0.3 | 1.6 |
| `readlink -f t` | 0.3 | 1.9 | 4.1 | 0.5 | 0.6 | 0.4 | - |
| `realpath t` | 0.3 | 1.9 | 4.1 | 0.5 | 0.6 | - | 1.6 |
| `true` | 0.3 | 1.3 | 3.2 | 0.4 | 0.4 | 0.4 | 1.4 |
| `env A=1 true` | 1.4 | 1.4 | 1.4 | 1.4 | 1.4 | 1.4 | 1.4 |
| `timeout 5 true` | 0.3 | 1.9 | 4.2 | 0.5 | 1.4 | - | 1.6 |
| `nice -n 5 true` | 1.4 | 1.4 | 1.3 | 0.5 | 1.4 | 1.4 | 1.4 |
| `cp k3 new` | 0.4 | 2.2 | 4.5 | 0.5 | 0.6 | 0.4 | 1.5 |
| `mv k3 k4` | 0.4 | 2.4 | 4.5 | 0.5 | 0.5 | 0.4 | 1.6 |
| `rm -f k5` | 0.4 | 1.9 | 4.2 | 0.4 | 0.5 | 0.5 | 1.8 |
| `mkdir dd` | 0.3 | 2.1 | 4.3 | 0.5 | 0.5 | 0.4 | 1.4 |
| `touch t` | 0.4 | 1.9 | 4.2 | 0.4 | 0.5 | 0.4 | 1.5 |
| `ln -s t ll` | 0.4 | 1.9 | 4.1 | 0.5 | 0.5 | 0.4 | 3.6 |
| `chmod 644 t` | 0.3 | 1.9 | 4.3 | 0.5 | 0.5 | 0.4 | 1.5 |
| `mktemp ./mXXXXXX` | 0.3 | 1.9 | 3.9 | 0.4 | 0.5 | 0.4 | 1.7 |
| `cp t new` | 0.4 | 2.4 | 4.5 | 0.5 | 0.6 | 0.4 | 1.5 |
| `tee new` | 0.4 | 1.9 | 4.1 | 0.4 | 0.7 | 0.4 | 1.4 |
| `\| cat t` | 0.4 | 1.9 | 4.0 | 0.5 | 0.5 | 0.3 | 1.7 |
| `\| tail -n +100 t` | 0.5 | 2.0 | 4.7 | 0.4 | 0.6 | 0.4 | 1.6 |
| `\| tr a-z A-Z` | 0.5 | 1.8 | 4.1 | - | 0.6 | 0.4 | 1.9 |
| `\| seq 1 3 100` | 0.5 | 2.0 | 4.5 | 0.4 | 0.6 | 0.4 | 2.1 |
| `> cat t` | 0.4 | 1.9 | 4.0 | 0.5 | 0.5 | 0.3 | 1.7 |
| `> tail -n +100 t` | 0.5 | 2.0 | 4.7 | 0.4 | 0.6 | 0.4 | 1.6 |

With the large file:

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD |
|---|--:|--:|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.5 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 1.7 |
| `head -c -5 t` | 0.6 | 2.0 | 4.7 | - | 0.6 | - | - |
| `tail -n 20 t` | 0.5 | 2.0 | 5.1 | 0.5 | 0.6 | 0.4 | 1.7 |
| `tail -n +100 t` | 0.6 | 2.0 | 5.0 | 0.5 | 0.6 | 0.4 | 1.7 |
| `cat t` | 0.4 | 2.0 | 4.3 | 0.5 | 0.6 | 0.3 | 1.8 |
| `cat -n t` | 0.4 | 2.2 | 4.5 | - | 0.6 | - | 1.9 |
| `nl -ba t` | 0.8 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 1.9 |
| `cut -c1-120 t` | 0.7 | 1.9 | 4.9 | 0.5 | 0.6 | 0.4 | 1.9 |
| `cut -d: -f2 t` | 0.7 | 1.9 | 4.9 | 0.5 | 0.6 | 0.4 | 1.9 |
| `wc -l t` | 0.5 | 2.5 | 4.6 | 0.5 | 0.6 | 0.4 | 2.2 |
| `wc t` | 0.5 | 2.2 | 4.6 | 0.5 | 0.6 | 0.4 | 2.2 |
| `wc -m t` | 0.5 | 2.3 | 4.8 | 0.5 | 0.6 | 0.4 | 2.3 |
| `uniq -c t` | 0.6 | 2.0 | 4.7 | 0.5 | 0.6 | 0.4 | 2.0 |
| `tr a-z A-Z` | 0.5 | 1.8 | 4.4 | - | 0.6 | 0.4 | 1.8 |
| `tr -d \n` | 0.7 | 1.8 | 4.4 | - | 0.6 | 0.4 | 1.9 |
| `base64 -w0 t` | 0.5 | 2.0 | 4.6 | 0.5 | 0.6 | - | - |
| `base64 -d b64` | 0.6 | 1.9 | 4.5 | 0.5 | 0.6 | - | - |
| `seq 1 20000000` | 0.6 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 2.2 |
| `seq 1 3 20000000` | 0.7 | 1.9 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `seq 9000000 -7 1` | 0.7 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `seq -w 1 2 9000000` | 0.7 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.2 |
| `sort t` | 302.7 | 633.1 | 279.8 | 260.6 | 259.5 | 286.8 | 965.4 |
| `sort -u t` | 303.3 | 633.0 | 279.8 | 260.6 | 259.5 | 286.8 | 965.4 |
| `sort -rn t` | 304.1 | 633.1 | 444.7 | 260.6 | 259.5 | 286.8 | 1047.5 |
| `sort -k2 t` | 412.8 | 632.8 | 335.1 | 260.6 | 259.5 | 286.8 | 1761.2 |
| `sort -t: -k2,2n t` | 303.7 | 633.3 | 389.9 | 260.6 | 259.5 | 286.8 | 1405.0 |
| `sha1sum t` | 0.5 | 4.3 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `sha256sum t` | 0.5 | 4.3 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `sha384sum t` | 4.3 | 4.3 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `sha512sum t` | 4.4 | 4.4 | 4.4 | 0.5 | 0.7 | 0.4 | - |
| `b2sum t` | 2.0 | 2.1 | 4.6 | - | - | - | - |
| `md5sum t` | 4.1 | 4.1 | 4.5 | 0.5 | 0.7 | 0.4 | - |
| `shasum t` | 0.5 | 8.1 | - | - | - | - | - |
| `shasum -a 256 t` | 0.5 | 8.2 | - | - | - | - | - |
| `cp t new` | 0.4 | 2.4 | 5.0 | 0.5 | 0.6 | 0.4 | 1.4 |
| `tee new` | 0.5 | 1.9 | 4.5 | 0.5 | 0.7 | 0.4 | 1.5 |
| `\| cat t` | 0.4 | 2.0 | 4.3 | 0.5 | 0.6 | 0.3 | 1.7 |
| `\| tail -n +100 t` | 0.6 | 2.0 | 5.0 | 0.5 | 0.6 | 0.4 | 1.7 |
| `\| tr a-z A-Z` | 0.5 | 1.9 | 4.4 | - | 0.6 | 0.4 | 1.8 |
| `\| seq 1 3 9000000` | 0.8 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `> cat t` | 0.4 | 2.0 | 4.3 | 0.5 | 0.6 | 0.3 | 1.8 |
| `> tail -n +100 t` | 0.6 | 1.9 | 5.0 | 0.5 | 0.6 | 0.4 | 1.6 |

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
