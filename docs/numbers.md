# All numbers

Measured on a virtual machine with 8 processors of an AMD EPYC and 16 GB of memory, Linux 6.8. bcore was built with Debian 13's clang 19. Beside it ran GNU coreutils 9.7 as Debian 13 ships it, and [uutils](https://github.com/uutils/coreutils) 0.13.0, the static build from its releases. `shasum` is Perl's, and uutils has none.

The three ran in turns, with `LC_ALL=C.UTF-8`, output to `/dev/null` and all files in memory. Each time is that of the whole process, in milliseconds, and the middle of all runs. The last two columns say how many times faster bcore is. Below 1 it is slower. Differences of a tenth are noise.

Two things to know:

- Several calls on large files go to the original, so they show GNU's own speed: `sort -k2`, `md5sum`, `b2sum`, `sha384sum` and `sha512sum`.
- Where uutils is three times faster at passing on a large file, it lets the kernel move the data without looking at it. `/dev/null` then takes it for nothing. Into a file or to another program the gap is not the same, and we haven't measured it.

## Small files

200 runs each on a file of 200 lines, 11 KB.

| Call | bcore | GNU | uutils | GNU / bcore | uutils / bcore |
|---|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.64 | 1.56 | 2.70 | 2.4 | 4.2 |
| `head -c -5 t` | 0.65 | 1.55 | 2.60 | 2.4 | 4.0 |
| `tail -n 20 t` | 0.60 | 1.55 | 2.90 | 2.6 | 4.8 |
| `tail -n +100 t` | 0.64 | 1.44 | 2.47 | 2.2 | 3.8 |
| `cat t` | 0.65 | 1.55 | 2.42 | 2.4 | 3.7 |
| `cat -n t` | 0.69 | 1.68 | 2.53 | 2.5 | 3.7 |
| `nl -ba t` | 0.69 | 1.51 | 2.42 | 2.2 | 3.5 |
| `cut -c1-120 t` | 0.77 | 1.56 | 2.58 | 2.0 | 3.3 |
| `cut -d: -f2 t` | 0.78 | 1.49 | 2.54 | 1.91 | 3.2 |
| `wc -l t` | 0.56 | 1.82 | 2.25 | 3.3 | 4.0 |
| `wc t` | 0.51 | 1.45 | 2.11 | 2.8 | 4.1 |
| `wc -m t` | 0.56 | 1.51 | 2.23 | 2.7 | 4.0 |
| `uniq -c t` | 0.62 | 1.29 | 2.06 | 2.1 | 3.3 |
| `tr a-z A-Z` | 0.61 | 1.57 | 2.49 | 2.6 | 4.1 |
| `tr -d \n` | 0.62 | 1.37 | 2.28 | 2.2 | 3.7 |
| `base64 -w0 t` | 0.60 | 1.31 | 2.11 | 2.2 | 3.5 |
| `base64 -d b64` | 0.67 | 1.47 | 2.40 | 2.2 | 3.6 |
| `seq 1 100` | 0.47 | 1.21 | 1.99 | 2.6 | 4.3 |
| `seq 1 3 100` | 0.48 | 1.23 | 1.99 | 2.5 | 4.1 |
| `sort t` | 0.62 | 1.47 | 4.19 | 2.4 | 6.8 |
| `sort -u t` | 0.52 | 1.34 | 3.80 | 2.6 | 7.3 |
| `sort -rn t` | 0.63 | 1.37 | 4.03 | 2.2 | 6.4 |
| `sort -k2 t` | 0.66 | 1.55 | 4.42 | 2.3 | 6.7 |
| `sort -t: -k2,2n t` | 0.61 | 1.50 | 4.12 | 2.5 | 6.8 |
| `sha1sum t` | 0.71 | 2.23 | 2.48 | 3.1 | 3.5 |
| `sha256sum t` | 0.72 | 2.34 | 2.49 | 3.3 | 3.5 |
| `sha384sum t` | 0.71 | 2.16 | 2.37 | 3.0 | 3.3 |
| `sha512sum t` | 0.78 | 2.41 | 2.63 | 3.1 | 3.4 |
| `b2sum t` | 0.77 | 1.63 | 2.64 | 2.1 | 3.4 |
| `md5sum t` | 0.76 | 2.31 | 2.54 | 3.0 | 3.3 |
| `shasum t` | 0.73 | 26.2 | - | 35.9 | - |
| `shasum -a 256 t` | 0.71 | 25.4 | - | 35.6 | - |
| `date` | 0.59 | 1.39 | 4.12 | 2.4 | 7.0 |
| `date -u +%s` | 0.52 | 1.45 | 2.68 | 2.8 | 5.2 |
| `basename /a/b.c` | 0.58 | 1.37 | 2.11 | 2.4 | 3.7 |
| `dirname /a/b.c` | 0.62 | 1.52 | 2.36 | 2.4 | 3.8 |
| `readlink -f t` | 0.49 | 1.23 | 2.05 | 2.5 | 4.2 |
| `realpath t` | 0.50 | 1.23 | 2.07 | 2.4 | 4.1 |
| `true` | 0.42 | 0.78 | 1.55 | 1.85 | 3.7 |
| `env A=1 true` | 1.34 | 1.88 | 3.06 | 1.41 | 2.3 |
| `timeout 5 true` | 1.55 | 2.40 | 3.25 | 1.55 | 2.1 |
| `nice -n 5 true` | 1.21 | 1.91 | 2.92 | 1.58 | 2.4 |
| `cp k3 new` | 0.70 | 2.08 | 3.07 | 3.0 | 4.4 |
| `mv k3 k4` | 0.59 | 1.93 | 2.61 | 3.3 | 4.4 |
| `rm -f k5` | 0.63 | 1.51 | 2.49 | 2.4 | 4.0 |
| `mkdir dd` | 0.65 | 1.79 | 2.40 | 2.8 | 3.7 |
| `touch t` | 0.62 | 1.48 | 2.48 | 2.4 | 4.0 |
| `ln -s t ll` | 0.62 | 1.43 | 2.33 | 2.3 | 3.7 |
| `chmod 644 t` | 0.66 | 1.53 | 2.72 | 2.3 | 4.2 |
| `mktemp ./mXXXXXX` | 0.71 | 1.54 | 2.55 | 2.2 | 3.6 |
| `tee new` | 0.67 | 1.44 | 2.26 | 2.2 | 3.4 |

## Large files

5 runs each on a file of 3.6 million lines, 201 MB. `cp` copies 200 MB of random bytes, `tee` writes the large file to a new one.

| Call | bcore | GNU | uutils | GNU / bcore | uutils / bcore |
|---|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.50 | 1.23 | 2.43 | 2.5 | 4.9 |
| `head -c -5 t` | 28.9 | 88.5 | 10.8 | 3.1 | 0.37 |
| `tail -n 20 t` | 0.73 | 1.46 | 2.31 | 2.0 | 3.2 |
| `tail -n +100 t` | 28.2 | 81.7 | 11.1 | 2.9 | 0.39 |
| `cat t` | 36.1 | 32.4 | 10.5 | 0.90 | 0.29 |
| `cat -n t` | 82.4 | 285 | 251 | 3.5 | 3.1 |
| `nl -ba t` | 141 | 580 | 410 | 4.1 | 2.9 |
| `cut -c1-120 t` | 74.6 | 567 | 209 | 7.6 | 2.8 |
| `cut -d: -f2 t` | 138 | 327 | 242 | 2.4 | 1.75 |
| `wc -l t` | 29.8 | 32.2 | 31.7 | 1.08 | 1.06 |
| `wc t` | 39.8 | 357 | 545 | 9.0 | 13.7 |
| `wc -m t` | 42.3 | 336 | 38.6 | 7.9 | 0.91 |
| `uniq -c t` | 200 | 526 | 364 | 2.6 | 1.82 |
| `tr a-z A-Z` | 41.5 | 165 | 137 | 4.0 | 3.3 |
| `tr -d \n` | 138 | 276 | 169 | 2.0 | 1.22 |
| `base64 -w0 t` | 50.4 | 185 | 160 | 3.7 | 3.2 |
| `base64 -d b64` | 120 | 662 | 692 | 5.5 | 5.8 |
| `seq 1 20000000` | 14.9 | 242 | 338 | 16.3 | 22.7 |
| `seq 1 3 20000000` | 130 | 81.8 | 106 | 0.63 | 0.82 |
| `sort t` | 321 | 639 | 391 | 2.0 | 1.22 |
| `sort -u t` | 321 | 768 | 394 | 2.4 | 1.23 |
| `sort -rn t` | 518 | 616 | 626 | 1.19 | 1.21 |
| `sort -k2 t` | 2228 | 2197 | 3037 | 0.99 | 1.36 |
| `sort -t: -k2,2n t` | 416 | 872 | 682 | 2.1 | 1.64 |
| `sha1sum t` | 164 | 169 | 168 | 1.03 | 1.03 |
| `sha256sum t` | 169 | 174 | 174 | 1.03 | 1.03 |
| `sha384sum t` | 336 | 347 | 467 | 1.03 | 1.39 |
| `sha512sum t` | 335 | 328 | 483 | 0.98 | 1.44 |
| `b2sum t` | 342 | 320 | 243 | 0.94 | 0.71 |
| `md5sum t` | 370 | 364 | 430 | 0.99 | 1.16 |
| `shasum t` | 168 | 443 | - | 2.6 | - |
| `shasum -a 256 t` | 174 | 840 | - | 4.8 | - |
| `cp m200 new` | 73.5 | 67.3 | 68.2 | 0.92 | 0.93 |
| `tee new` | 85.2 | 144 | 74.2 | 1.69 | 0.87 |

## Memory

The most each process had in memory, in MB. `s` is the small file, `t` the large one.

| Call | bcore | GNU | uutils |
|---|--:|--:|--:|
| `true` | 0.5 | 1.2 | 3.2 |
| `cat s` | 0.6 | 2.0 | 4.2 |
| `sort s` | 0.6 | 2.1 | 5.6 |
| `cat t` | 0.8 | 2.0 | 4.2 |
| `wc t` | 0.9 | 2.2 | 4.5 |
| `sort t` | 302.5 | 633.2 | 279.9 |
| `sort -k2 t` | 633.2 | 633.2 | 335.0 |
| `uniq -c t` | 0.8 | 2.0 | 4.6 |
| `cut -d: -f2 t` | 0.9 | 1.9 | 4.8 |
| `sha256sum t` | 0.6 | 3.6 | 4.4 |
| `tail -n 20 t` | 0.6 | 2.1 | 5.0 |
