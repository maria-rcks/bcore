# All numbers

Measured on 24 December 2026 on the test machine, a virtual one with 16 processors of an AMD EPYC, 32 GB of memory and Linux 7.0, in Debian 13. bcore was built with Blood 0.0.22 and Debian's clang 19 and has the SHA-256 `677dbc21f9ad895c232638f775d2c75eec49d747c8f16665bb0bcd3165f6b795`. Beside it ran:

| | Version | How it was built |
|---|---|---|
| GNU | coreutils 9.7 | as Debian 13 ships it; `shasum` is Perl's |
| [uutils](https://github.com/uutils/coreutils) | 0.13.0 | the project's own static build |
| [toybox](https://landley.net/toybox/) | 0.8.15 | the project's own static build |
| [BusyBox](https://busybox.net) | 1.38.0 | from source with its default settings but without `tc`, static, with musl |
| [sbase](https://core.suckless.org/sbase/) | 21 December 2026 | from source as one program, `-O2`, static, with musl |
| FreeBSD | 15.1's tools as [chimerautils](https://github.com/chimera-linux/chimerautils) 15.1.2 brings them to Linux | from source, release build |

All files were in memory and `LC_ALL` was `C.UTF-8`. Each time is that of the whole process in milliseconds, and the middle of all runs, with the programs in shuffled order. Everything ran twice, some minutes apart. The output went to `/dev/null`, after `|` into a pipe that someone reads, and after `>` into a new file. `-` means that a program doesn't have the tool or the option, and `\*` that its answer isn't GNU's: `wc` and `uniq -c` put other numbers of spaces, and so does FreeBSD's `nl` in part.

One command repeats it, with `--big` for the large files:

    python3 test/speed.py ./bcore /usr/bin --beside uutils=PROGRAM --beside toybox=PROGRAM --beside busybox=PROGRAM --beside sbase=PROGRAM --beside freebsd=FOLDER

**How to read the last column.** It compares with the fastest of all the others in that row. Won or lost means by more than 3 in 100 in both runs. Everything else counts as tied.

**Fastest in 89 of 100 tests, tied in 6, behind in 5.**

Things to know about some rows:

- `cat` and `tail -n +100` of a large file into a pipe: uutils hands over the file's own pages with `splice`, and then the reader sees changes made to the file after `cat` has finished. The originals never show those, so bcore copies.
- `timeout` and `nice` start `true`. toybox runs its own `true` instead of starting a program.
- `cp`, `tee` and `>` with a large file: nearly all of the time goes into the new file, which the kernel makes in the same way for every program.
- `sort` of a large file takes either about 0.16 or about 0.5 seconds here. It works for 0.07 seconds of its own, against 0.19 for uutils, but holds the whole file in memory, and after a pause of some seconds this virtual machine takes 0.3 seconds to hand that memory out. In this table slow programs run in between, so most runs were of the slow kind.
- `sha384sum` and `sha512sum` of large files are bcore's own only on a processor with AVX-512, as here. On others the original does them.
- The checksums of large files use a second thread, which reads.

## Small files

Twice 200 runs each on a file of 200 lines, 11 KB, all on one processor.

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD | Against the best other |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `head -n 50 t` | 0.25 | 1.02 | 1.79 | 0.35 | 0.35 | 0.33 | 0.66 | 1.29x faster than sbase |
| `head -c -5 t` | 0.28 | 1.01 | 1.60 | - | 0.41 | - | - | 1.50x faster than BusyBox |
| `tail -n 20 t` | 0.27 | 1.05 | 1.91 | 0.36 | 0.39 | 0.34 | 0.68 | 1.23x faster than sbase |
| `tail -n +100 t` | 0.28 | 1.05 | 1.93 | 0.38 | 0.36 | 0.31 | 0.75 | 1.12x faster than sbase |
| `cat t` | 0.25 | 1.00 | 1.64 | 0.35 | 0.29 | 0.28 | 0.75 | 1.11x faster than sbase |
| `cat -n t` | 0.36 | 1.04 | 1.66 | - | 1.28 | - | 0.89 | 2.5x faster than FreeBSD |
| `nl -ba t` | 0.30 | 1.09 | 1.79 | 0.50 | 0.54 | 0.41 | 1.03 | 1.36x faster than sbase |
| `cut -c1-120 t` | 0.30 | 1.03 | 1.70 | 0.49 | 0.51 | 0.37 | 1.12 | 1.22x faster than sbase |
| `cut -d: -f2 t` | 0.34 | 1.11 | 1.93 | 0.59 | 0.56 | 0.48 | 1.56 | 1.41x faster than sbase |
| `wc -l t` | 0.28 | 1.40 | 1.66 | 0.41 | 0.41 | 0.66 | 0.97\* | 1.44x faster than toybox |
| `wc t` | 0.29 | 1.29 | 1.77 | 0.42\* | 0.41\* | 0.67\* | 1.03\* | 1.43x faster than BusyBox |
| `wc -m t` | 0.29 | 1.32 | 1.88 | 0.67 | 0.43 | 0.68 | 1.35\* | 1.46x faster than BusyBox |
| `uniq -c t` | 0.32 | 1.06 | 1.76 | 0.43 | 0.52 | 0.41 | 1.06\* | 1.29x faster than sbase |
| `tr a-z A-Z` | 0.28 | 0.94 | 1.60 | - | 0.36 | 0.68 | 1.08 | 1.30x faster than BusyBox |
| `tr -d \n` | 0.29 | 0.94 | 1.56 | - | 0.36 | 0.67 | 1.07 | 1.24x faster than BusyBox |
| `base64 -w0 t` | 0.30 | 1.06 | 1.59 | 0.47 | 0.38 | - | - | 1.27x faster than BusyBox |
| `base64 -d b64` | 0.30 | 1.10 | 1.71 | 0.86 | 0.47 | - | - | 1.58x faster than BusyBox |
| `seq 1 100` | 0.24 | 1.00 | 1.61 | 0.36 | 0.32 | 0.29 | 0.77 | 1.21x faster than sbase |
| `seq 1 3 100` | 0.24 | 1.02 | 1.62 | 0.36 | 0.32 | 0.29 | 0.78 | 1.19x faster than sbase |
| `sort t` | 0.32 | 1.21 | 2.76 | 0.63 | 0.56 | 0.46 | 3.33 | 1.41x faster than sbase |
| `sort -u t` | 0.32 | 1.19 | 2.73 | 0.61 | 0.55 | 0.46 | 3.26 | 1.43x faster than sbase |
| `sort -rn t` | 0.33 | 1.18 | 2.77 | 0.75 | 0.81 | 0.80 | 3.29 | 2.2x faster than toybox |
| `sort -k2 t` | 0.37 | 1.24 | 2.93 | 1.59 | 1.50 | 0.75 | 3.47 | 2.0x faster than sbase |
| `sort -t: -k2,2n t` | 0.34 | 1.19 | 2.73 | 0.81 | 0.76 | 0.53 | 3.31 | 1.56x faster than sbase |
| `sha1sum t` | 0.30 | 2.65 | 1.70 | 0.46 | 0.39 | 0.37 | - | 1.22x faster than sbase |
| `sha256sum t` | 0.27 | 2.38 | 1.56 | 1.29 | 0.34 | 0.33 | - | 1.25x faster than sbase |
| `sha384sum t` | 0.29 | 2.43 | 1.59 | 1.03 | 0.38 | 0.33 | - | 1.12x faster than sbase |
| `sha512sum t` | 0.29 | 2.46 | 1.59 | 1.05 | 0.37 | 0.32 | - | 1.13x faster than sbase |
| `b2sum t` | 0.25 | 0.93 | 1.44 | - | - | - | - | 3.7x faster than GNU |
| `md5sum t` | 0.28 | 2.40 | 1.58 | 0.40 | 0.37 | 0.31 | - | 1.10x faster than sbase |
| `shasum t` | 0.37 | 22.0 | - | - | - | - | - | 60x faster than GNU |
| `shasum -a 256 t` | 0.39 | 21.6 | - | - | - | - | - | 55x faster than GNU |
| `date` | 0.28 | 1.03 | 3.20 | 0.39 | 0.33 | 0.31 | 0.77 | 1.10x faster than sbase |
| `date -u +%s` | 0.26 | 0.99 | 1.82 | 0.39 | 0.33 | 0.31 | 0.76 | 1.17x faster than sbase |
| `basename /a/b.c` | 0.21 | 0.90 | 1.41 | 0.33 | 0.26 | 0.25 | 0.87 | 1.15x faster than sbase |
| `dirname /a/b.c` | 0.22 | 0.92 | 1.39 | 0.33 | 0.26 | 0.25 | 0.60 | 1.11x faster than sbase |
| `readlink -f t` | 0.23 | 0.94 | 1.45 | 0.34 | 0.31 | 0.25 | - | 1.11x faster than sbase |
| `realpath t` | 0.24 | 0.96 | 1.56 | 0.36 | 0.32 | - | 0.62 | 1.33x faster than BusyBox |
| `true` | 0.21 | 0.58 | 1.21 | 0.30 | 0.25 | 0.24 | 0.55 | 1.14x faster than sbase |
| `env A=1 true` | 0.72 | 1.40 | 2.24 | 0.83 | 0.78 | 0.74 | 1.04 | 1.03x faster than sbase |
| `timeout 5 true` | 0.83 | 1.67 | 2.45 | 0.57 | 0.98 | - | 1.33 | 1.44x slower than toybox |
| `nice -n 5 true` | 0.70 | 1.36 | 1.96 | 0.38 | 0.74 | 0.71 | 1.01 | 1.85x slower than toybox |
| `cp k3 new` | 0.27 | 1.39 | 2.08 | 0.37 | 0.32 | 0.29 | 0.71 | 1.10x faster than sbase |
| `mv k3 k4` | 0.25 | 1.43 | 1.89 | 0.36 | 0.29 | 0.28 | 0.70 | 1.12x faster than sbase |
| `rm -f k5` | 0.25 | 0.98 | 1.67 | 0.35 | 0.29 | 0.28 | 0.92 | 1.12x faster than sbase |
| `mkdir dd` | 0.24 | 1.25 | 1.55 | 0.35 | 0.29 | 0.27 | 0.62 | 1.09x faster than sbase |
| `touch t` | 0.24 | 1.00 | 1.64 | 0.34 | 0.28 | 0.27 | 0.61 | 1.11x faster than sbase |
| `ln -s t ll` | 0.26 | 1.02 | 1.71 | 0.36 | 0.29 | 0.28 | 1.55 | 1.08x faster than sbase |
| `chmod 644 t` | 0.25 | 1.03 | 1.76 | 0.35 | 0.29 | 0.27 | 0.65 | 1.11x faster than sbase |
| `mktemp ./mXXXXXX` | 0.25 | 1.02 | 1.61 | 0.35 | 0.31 | 0.29 | 0.66 | 1.16x faster than sbase |
| `cp t new` | 0.28 | 1.47 | 2.16 | 0.39 | 0.34 | 0.33 | 0.75 | 1.17x faster than sbase |
| `tee new` | 0.27 | 0.99 | 1.61 | 0.37 | 0.37 | 0.34 | 0.64 | 1.25x faster than sbase |
| `\| cat t` | 0.27 | 1.01 | 1.61 | 0.38 | 0.30 | 0.35 | 0.75 | 1.13x faster than BusyBox |
| `\| tail -n +100 t` | 0.29 | 1.03 | 1.89 | 0.38 | 0.39 | 0.34 | 0.74 | 1.17x faster than sbase |
| `\| tr a-z A-Z` | 0.31 | 1.02 | 1.75 | - | 0.45 | 0.80 | 1.17 | 1.42x faster than BusyBox |
| `\| seq 1 3 100` | 0.25 | 0.95 | 1.54 | 0.35 | 0.31 | 0.30 | 0.72 | 1.20x faster than sbase |
| `> cat t` | 0.23 | 0.89 | 1.49 | 0.33 | 0.28 | 0.27 | 0.68 | 1.17x faster than sbase |
| `> tail -n +100 t` | 0.26 | 0.98 | 1.79 | 0.34 | 0.33 | 0.29 | 0.68 | 1.13x faster than sbase |

## Large files

Twice 5 runs each on a file of 3.6 million lines, 201 MB, twice 100 runs for calls that take less than 10 ms, and fewer for what takes longer than two seconds.

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD | Against the best other |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `head -n 50 t` | 0.56 | 1.56 | 2.58 | 0.72 | 0.71 | 0.66 | 1.13 | 1.17x faster than sbase |
| `head -c -5 t` | 14.2 | 99.9 | 16.0 | - | 1082 | - | - | 1.12x faster than uutils |
| `tail -n 20 t` | 0.71 | 1.79 | 2.97 | 0.85 | 6.36 | 135 | 1.30 | 1.19x faster than toybox |
| `tail -n +100 t` | 14.2 | 99.9 | 16.4 | 115 | 298 | 306 | 1379 | 1.15x faster than uutils |
| `cat t` | 13.8 | 46.3 | 15.2 | 107 | 14.2 | 305 | 23.2 | tied |
| `cat -n t` | 73.2 | 232 | 295 | - | 2884 | - | 1823 | 3.2x faster than GNU |
| `nl -ba t` | 146 | 677 | 480 | 1446 | 2377 | 918 | 686\* | 3.3x faster than uutils |
| `cut -c1-120 t` | 63.7 | 566 | 237 | 1721 | 2386 | 761 | 2844 | 3.7x faster than uutils |
| `cut -d: -f2 t` | 119 | 335 | 285 | 2637 | 2678 | 1966 | 7169 | 2.4x faster than uutils |
| `wc -l t` | 46.8 | 50.9 | 51.0 | 689 | 828 | 5603 | 148\* | 1.09x faster than GNU |
| `wc t` | 59.0 | 480 | 646 | 668\* | 826 | 5652\* | 826\* | 8.1x faster than GNU |
| `wc -m t` | 46.0 | 469 | 49.5 | 3779 | 941 | 5216 | 4527\* | 1.08x faster than uutils |
| `uniq -c t` | 190 | 609 | 424 | 909 | 2672 | 1079 | 1108\* | 2.2x faster than uutils |
| `tr a-z A-Z` | 52.0 | 206 | 149 | - | 801 | 6528 | 2898 | 2.9x faster than uutils |
| `tr -d \n` | 121 | 243 | 199 | - | 827 | 6151 | 3010 | 1.64x faster than uutils |
| `base64 -w0 t` | 64.6 | 233 | 155 | 1984 | 771 | - | - | 2.4x faster than uutils |
| `base64 -d b64` | 114 | 860 | 834 | 7259 | 2054 | - | - | 7.3x faster than uutils |
| `seq 1 20000000` | 17.1 | 215 | 315 | 2507 | 3445 | 2906 | 5019 | 13x faster than GNU |
| `seq 1 3 20000000` | 20.0 | 90.0 | 114 | 832 | 1259 | 1090 | 1827 | 4.5x faster than GNU |
| `seq 9000000 -7 1` | 4.43 | 371 | 254 | 162 | 248 | 194 | 352 | 37x faster than toybox |
| `seq -w 1 2 9000000` | 12.7 | 1193 | 53.2 | 833 | 760 | 667 | 1155 | 4.2x faster than uutils |
| `sort t` | 502 | 672 | 436 | 3106 | 2594 | 1519 | 8901 | 1.15x slower than uutils |
| `sort -u t` | 469 | 780 | 474 | 3478 | 2512 | 1747 | 9187 | tied |
| `sort -rn t` | 474 | 687 | 756 | 8866 | 15841 | 17940 | 8476 | 1.45x faster than GNU |
| `sort -k2 t` | 1075 | 2089 | 2211 | 60270 | 66622 | 38461 | 17170 | 1.94x faster than GNU |
| `sort -t: -k2,2n t` | 513 | 834 | 726 | 4878 | 4949 | 2006 | 7631 | 1.41x faster than uutils |
| `sha1sum t` | 120 | 157 | 160 | 973 | 191 | 1143 | - | 1.31x faster than GNU |
| `sha256sum t` | 118 | 157 | 157 | 15069 | 194 | 938 | - | 1.32x faster than GNU |
| `sha384sum t` | 275 | 311 | 479 | 11293 | 627 | 658 | - | 1.13x faster than GNU |
| `sha512sum t` | 269 | 329 | 470 | 11044 | 627 | 660 | - | 1.22x faster than GNU |
| `b2sum t` | 174 | 297 | 216 | - | - | - | - | 1.24x faster than uutils |
| `md5sum t` | 258 | 301 | 359 | 660 | 396 | 492 | - | 1.16x faster than GNU |
| `shasum t` | 112 | 377 | - | - | - | - | - | 3.4x faster than GNU |
| `shasum -a 256 t` | 117 | 734 | - | - | - | - | - | 6.3x faster than GNU |
| `cp t new` | 95.4 | 96.5 | 99.9 | 95.7 | 92.1 | 372 | 102 | tied |
| `tee new` | 110 | 177 | 118 | 221 | 595 | 562 | 161 | tied |
| `\| cat t` | 106 | 145 | 50.2 | 236 | 72.8 | 531 | 66.9 | 2.1x slower than uutils |
| `\| tail -n +100 t` | 94.0 | 259 | 46.7 | 251 | 587 | 542 | 1587 | 2.0x slower than uutils |
| `\| tr a-z A-Z` | 147 | 330 | 211 | - | 1198 | 6312 | 2797 | 1.43x faster than uutils |
| `\| seq 1 3 9000000` | 28.2 | 56.9 | 57.5 | 410 | 635 | 534 | 714 | 2.0x faster than GNU |
| `> cat t` | 101 | 99.3 | 104 | 187 | 114 | 381 | 110 | tied |
| `> tail -n +100 t` | 104 | 179 | 101 | 199 | 421 | 412 | 1397 | tied |

## Memory

The most each process had in memory, in MB. First with the small file:

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD |
|---|--:|--:|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.3 | 2.2 | 3.9 | 0.4 | 0.5 | 0.3 | 1.7 |
| `head -c -5 t` | 0.2 | 2.2 | 3.9 | - | 0.5 | - | - |
| `tail -n 20 t` | 0.3 | 2.2 | 4.2 | 0.4 | 0.5 | 0.4 | 1.8 |
| `tail -n +100 t` | 0.3 | 2.2 | 4.2 | 0.4 | 0.5 | 0.4 | 1.8 |
| `cat t` | 0.2 | 2.1 | 3.7 | 0.5 | 0.5 | 0.3 | 2.0 |
| `cat -n t` | 0.2 | 2.2 | 3.8 | - | 0.6 | - | 2.0 |
| `nl -ba t` | 0.4 | 2.2 | 4.0 | 0.5 | 0.6 | 0.4 | 2.2 |
| `cut -c1-120 t` | 0.4 | 2.1 | 4.2 | 0.5 | 0.6 | 0.4 | 2.1 |
| `cut -d: -f2 t` | 0.5 | 2.2 | 4.2 | 0.5 | 0.6 | 0.4 | 2.2 |
| `wc -l t` | 0.2 | 2.8 | 4.0 | 0.4 | 0.6 | 0.4 | 2.5 |
| `wc t` | 0.2 | 2.5 | 4.0 | 0.4 | 0.6 | 0.4 | 2.4 |
| `wc -m t` | 0.2 | 2.5 | 4.1 | 0.5 | 0.6 | 0.4 | 2.3 |
| `uniq -c t` | 0.6 | 2.3 | 3.9 | 0.4 | 0.6 | 0.4 | 2.2 |
| `tr a-z A-Z` | 0.3 | 2.2 | 3.9 | - | 0.6 | 0.4 | 2.1 |
| `tr -d \n` | 0.4 | 2.1 | 3.8 | - | 0.6 | 0.4 | 2.0 |
| `base64 -w0 t` | 0.3 | 2.2 | 4.0 | 0.5 | 0.6 | - | - |
| `base64 -d b64` | 0.3 | 2.1 | 3.9 | 0.5 | 0.6 | - | - |
| `seq 1 100` | 0.3 | 2.1 | 4.3 | 0.4 | 0.6 | 0.4 | 2.3 |
| `seq 1 3 100` | 0.3 | 2.2 | 4.3 | 0.4 | 0.6 | 0.4 | 2.2 |
| `sort t` | 0.4 | 2.2 | 5.1 | 0.4 | 0.6 | 0.4 | 4.2 |
| `sort -u t` | 0.4 | 2.2 | 5.0 | 0.4 | 0.6 | 0.4 | 4.3 |
| `sort -rn t` | 0.4 | 2.1 | 5.0 | 0.4 | 0.6 | 0.5 | 4.3 |
| `sort -k2 t` | 0.5 | 2.2 | 5.2 | 0.5 | 0.6 | 0.4 | 4.4 |
| `sort -t: -k2,2n t` | 0.4 | 2.1 | 5.2 | 0.4 | 0.6 | 0.5 | 4.3 |
| `sha1sum t` | 0.3 | 4.5 | 4.0 | 0.4 | 0.6 | 0.4 | - |
| `sha256sum t` | 0.3 | 4.3 | 4.1 | 0.4 | 0.6 | 0.4 | - |
| `sha384sum t` | 0.3 | 4.5 | 4.1 | 0.4 | 0.6 | 0.4 | - |
| `sha512sum t` | 0.3 | 4.5 | 4.1 | 0.4 | 0.6 | 0.4 | - |
| `b2sum t` | 0.3 | 2.3 | 4.2 | - | - | - | - |
| `md5sum t` | 0.3 | 4.3 | 4.1 | 0.4 | 0.6 | 0.4 | - |
| `shasum t` | 0.3 | 8.3 | - | - | - | - | - |
| `shasum -a 256 t` | 0.3 | 8.2 | - | - | - | - | - |
| `date` | 0.5 | 2.1 | 4.8 | 0.5 | 0.5 | 0.4 | 1.9 |
| `date -u +%s` | 0.4 | 2.1 | 4.6 | 0.5 | 0.6 | 0.4 | 2.1 |
| `basename /a/b.c` | 0.1 | 2.1 | 4.0 | 0.5 | 0.5 | 0.4 | 2.1 |
| `dirname /a/b.c` | 0.2 | 2.1 | 3.9 | 0.5 | 0.5 | 0.4 | 1.7 |
| `readlink -f t` | 0.3 | 2.1 | 4.0 | 0.5 | 0.6 | 0.4 | - |
| `realpath t` | 0.3 | 2.1 | 4.0 | 0.5 | 0.6 | - | 1.7 |
| `true` | 0.2 | 1.6 | 3.2 | 0.4 | 0.5 | 0.4 | 1.6 |
| `env A=1 true` | 1.6 | 1.6 | 1.6 | 1.6 | 1.6 | 1.6 | 1.4 |
| `timeout 5 true` | 0.5 | 2.2 | 4.2 | 0.5 | 1.6 | - | 1.8 |
| `nice -n 5 true` | 1.6 | 1.7 | 1.6 | 0.5 | 1.7 | 1.6 | 1.6 |
| `cp k3 new` | 0.5 | 2.5 | 4.5 | 0.5 | 0.6 | 0.4 | 1.7 |
| `mv k3 k4` | 0.5 | 2.7 | 4.5 | 0.5 | 0.5 | 0.4 | 1.8 |
| `rm -f k5` | 0.4 | 2.2 | 4.2 | 0.4 | 0.5 | 0.4 | 2.0 |
| `mkdir dd` | 0.3 | 2.4 | 4.3 | 0.5 | 0.6 | 0.4 | 1.6 |
| `touch t` | 0.3 | 2.1 | 4.2 | 0.4 | 0.5 | 0.4 | 1.8 |
| `ln -s t ll` | 0.3 | 2.2 | 4.1 | 0.5 | 0.5 | 0.4 | 3.7 |
| `chmod 644 t` | 0.3 | 2.2 | 4.3 | 0.5 | 0.5 | 0.4 | 1.6 |
| `mktemp ./mXXXXXX` | 0.4 | 2.2 | 3.9 | 0.4 | 0.6 | 0.4 | 1.8 |
| `cp t new` | 0.4 | 2.5 | 4.5 | 0.5 | 0.6 | 0.4 | 1.7 |
| `tee new` | 0.3 | 2.1 | 4.1 | 0.4 | 0.6 | 0.4 | 1.6 |
| `\| cat t` | 0.2 | 2.0 | 4.0 | 0.5 | 0.5 | 0.4 | 1.9 |
| `\| tail -n +100 t` | 0.3 | 2.2 | 4.7 | 0.4 | 0.5 | 0.4 | 1.8 |
| `\| tr a-z A-Z` | 0.3 | 2.0 | 4.1 | - | 0.6 | 0.4 | 2.2 |
| `\| seq 1 3 100` | 0.3 | 2.2 | 4.5 | 0.4 | 0.6 | 0.4 | 2.3 |
| `> cat t` | 0.2 | 2.0 | 4.0 | 0.5 | 0.5 | 0.4 | 2.0 |
| `> tail -n +100 t` | 0.3 | 2.1 | 4.7 | 0.4 | 0.5 | 0.4 | 1.9 |

With the large file:

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD |
|---|--:|--:|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.3 | 2.2 | 4.8 | 0.5 | 0.6 | 0.4 | 1.7 |
| `head -c -5 t` | 2.5 | 2.2 | 4.7 | - | 0.6 | - | - |
| `tail -n 20 t` | 0.3 | 2.1 | 5.0 | 0.5 | 0.6 | 0.4 | 1.8 |
| `tail -n +100 t` | 2.5 | 2.1 | 5.0 | 0.5 | 0.5 | 0.4 | 1.8 |
| `cat t` | 2.4 | 2.1 | 4.3 | 0.5 | 0.6 | 0.4 | 1.9 |
| `cat -n t` | 0.4 | 2.6 | 4.5 | - | 0.6 | - | 2.1 |
| `nl -ba t` | 0.8 | 2.3 | 4.8 | 0.5 | 0.6 | 0.4 | 2.2 |
| `cut -c1-120 t` | 0.8 | 2.1 | 4.9 | 0.5 | 0.6 | 0.4 | 2.2 |
| `cut -d: -f2 t` | 0.7 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.3 |
| `wc -l t` | 0.4 | 2.7 | 4.6 | 0.5 | 0.6 | 0.4 | 2.3 |
| `wc t` | 0.4 | 2.5 | 4.6 | 0.5 | 0.6 | 0.4 | 2.5 |
| `wc -m t` | 0.4 | 2.5 | 4.8 | 0.5 | 0.6 | 0.4 | 2.4 |
| `uniq -c t` | 0.8 | 2.1 | 4.6 | 0.5 | 0.6 | 0.4 | 2.2 |
| `tr a-z A-Z` | 0.5 | 2.1 | 4.4 | - | 0.5 | 0.4 | 2.2 |
| `tr -d \n` | 0.8 | 2.1 | 4.4 | - | 0.5 | 0.4 | 2.1 |
| `base64 -w0 t` | 0.4 | 2.2 | 4.6 | 0.5 | 0.6 | - | - |
| `base64 -d b64` | 0.6 | 2.1 | 4.5 | 0.5 | 0.6 | - | - |
| `seq 1 20000000` | 0.5 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.3 |
| `seq 1 3 20000000` | 0.5 | 2.2 | 4.8 | 0.5 | 0.6 | 0.4 | 2.3 |
| `seq 9000000 -7 1` | 0.5 | 2.3 | 4.8 | 0.5 | 0.6 | 0.4 | 2.3 |
| `seq -w 1 2 9000000` | 0.5 | 2.3 | 4.8 | 0.5 | 0.6 | 0.4 | 2.2 |
| `sort t` | 303.1 | 633.2 | 279.8 | 260.6 | 259.5 | 286.8 | 965.5 |
| `sort -u t` | 302.3 | 633.0 | 280.0 | 260.6 | 259.5 | 286.8 | 965.5 |
| `sort -rn t` | 304.1 | 633.0 | 444.5 | 260.6 | 259.5 | 286.8 | 1047.8 |
| `sort -k2 t` | 414.0 | 633.3 | 335.0 | 260.6 | 259.5 | 286.8 | 1761.5 |
| `sort -t: -k2,2n t` | 302.3 | 632.9 | 390.0 | 260.6 | 259.5 | 286.8 | 1405.0 |
| `sha1sum t` | 4.6 | 4.5 | 4.4 | 0.5 | 0.6 | 0.4 | - |
| `sha256sum t` | 4.5 | 4.3 | 4.4 | 0.5 | 0.6 | 0.4 | - |
| `sha384sum t` | 4.5 | 4.4 | 4.4 | 0.5 | 0.6 | 0.4 | - |
| `sha512sum t` | 4.4 | 4.5 | 4.4 | 0.5 | 0.6 | 0.4 | - |
| `b2sum t` | 4.4 | 2.3 | 4.6 | - | - | - | - |
| `md5sum t` | 4.4 | 4.3 | 4.5 | 0.5 | 0.6 | 0.4 | - |
| `shasum t` | 4.6 | 8.3 | - | - | - | - | - |
| `shasum -a 256 t` | 4.5 | 8.2 | - | - | - | - | - |
| `cp t new` | 0.4 | 2.6 | 5.0 | 0.5 | 0.7 | 0.4 | 1.7 |
| `tee new` | 0.5 | 2.1 | 4.5 | 0.5 | 0.6 | 0.4 | 1.6 |
| `\| cat t` | 2.4 | 2.2 | 4.4 | 0.5 | 0.6 | 0.4 | 2.1 |
| `\| tail -n +100 t` | 2.5 | 2.2 | 5.0 | 0.5 | 0.6 | 0.4 | 1.8 |
| `\| tr a-z A-Z` | 0.5 | 2.2 | 4.4 | - | 0.5 | 0.4 | 2.1 |
| `\| seq 1 3 9000000` | 0.5 | 2.2 | 4.8 | 0.5 | 0.6 | 0.4 | 2.2 |
| `> cat t` | 2.4 | 2.2 | 4.3 | 0.5 | 0.6 | 0.3 | 2.0 |
| `> tail -n +100 t` | 2.5 | 2.2 | 5.0 | 0.5 | 0.5 | 0.4 | 1.7 |

## Size on disk

| | MB | |
|---|--:|---|
| sbase | 0.49 | one static file for 100 tools |
| bcore | 0.72 | one static file for 38 |
| toybox | 0.78 | one static file for 243 |
| FreeBSD | 0.74 | 28 of the 38 tools, and they need shared libraries |
| BusyBox | 1.20 | one static file for 407 |
| GNU | 2.40 | 37 of the 38 tools, and they need shared libraries |
| uutils | 13.68 | one static file for 106 |

toybox, BusyBox, sbase and uutils contain many tools that bcore doesn't have.
