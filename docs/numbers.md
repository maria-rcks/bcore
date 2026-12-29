# All numbers

## Processor and environment queries

On December 26, 2026, both programs ran on CPU 1 of a 16-vCPU AMD EPYC 7B13 machine with Linux 6.18.60, at nice level 12. The static musl build used Blood 0.0.23 and clang 19. GNU coreutils was Debian's 9.7. The affinity mask allowed one CPU and the installed count was 16.

These are median microseconds from process launch through exit for 300 shuffled pairs. Both received only `LC_ALL=C.UTF-8` and `PATH=/usr/bin`. Output matched before timing and went to `/dev/null` during timing.

| Command | bcore | GNU |
|---|---:|---:|
| `nproc` | 282 | 1,263 |
| `nproc --all` | 315 | 1,261 |
| `printenv` | 292 | 1,242 |
| `printenv PATH` | 299 | 1,272 |
| `printenv -0 LC_ALL PATH` | 289 | 1,181 |

To repeat the five calls, run `python3 test/speed.py ./bcore /usr/bin --only nproc,printenv --runs 300`.

A second check used 100 shuffled pairs with larger environments. Looking up the last of 4,096 variables with `printenv -0` took 3,289 µs in bcore and 3,731 µs in GNU, including the time to pass the environment. With 64 variables, `printenv --bad-option` took 1,433 µs in bcore and 1,237 µs in GNU. That build started GNU to report the error.

### Native printenv diagnostics

On December 29, 2026, CPU 1 of the same machine ran bcore at `2967173`, the native diagnostic build and GNU 9.7 at nice level 15. Each row gives median wall time in µs across two rounds of 100 shuffled triples. The synthetic environments started with `LC_ALL=C.UTF-8` and `PATH=/usr/bin`, followed by `TEST_0002=v0002` and so on up to the indicated size. Timing included passing the environment and waiting for exit. Both output streams went to `/dev/null` after checking their bytes and the exit status with fallback blocked on the new build.

| Arguments | Variables | Before | Native | GNU |
|---|---:|---:|---:|---:|
| `--bad-option` | 64 | 1,213 | 293 | 1,083 |
| `-00 --nu --unexpected=42` | 64 | 1,274 | 314 | 1,109 |
| `-0` | 64 | 271 | 274 | 1,110 |
| `-0 TEST_4095` | 4,096 | 2,395 | 2,424 | 3,058 |
| `PATH` | 2 | 230 | 239 | 1,043 |
| `NO_SUCH_NAME` | 64 | 255 | 258 | 1,038 |

For `--bad-option`, the new build wrote the diagnostic once and exited with status 2. Median child CPU time fell from 1,101 to 205 µs and peak resident memory from 1,820 to 532 KiB. Both bcore binaries were 1,038,040 bytes. The successful calls had slightly higher wall-time medians, with the largest increase at 30 µs for the last of 4,096 variables.

## bos tool calls

December 26, 2026. Median microseconds from Python subprocess launch through exit. A four-vCPU Boat VM ran all calls on CPU 0 in the C locale. Each command read a warm regular file of repeated `red blue green` lines with a newline after each. Each program produced identical bytes on stdout and no stderr before timing. Timed calls wrote to /dev/null. We rotated the starting program over six warmups and 60 measured rounds. BusyBox 1.36.1 here lacks cksum.

The static x86-64 binary built with blibc has SHA-256 `6cacf65b4e605204518b09a5e224a3ace2b5a796e48890af20796b2e2b7a3b1d`. GNU coreutils was 9.4. These measurements include process startup. They do not measure pipe throughput.

| Command | Bytes | bcore | GNU | BusyBox |
|---|---:|---:|---:|---:|
| `od -An -tx1` | 960 | 169 | 492 | 394 |
| `cat` | 3932160 | 249 | 1062 | 458 |
| `head -n 50` | 3932160 | 146 | 328 | 275 |
| `tail -n 20` | 3932160 | 438 | 803 | 3262 |
| `wc -w` | 3932160 | 2513 | 51966 | 11241 |
| `cksum` | 960 | 164 | 757 | n/a |
| `cksum` | 3932160 | 2049 | 2315 | n/a |
| `sha256sum` | 3932160 | 3738 | 5001 | 4224 |

### Does the checksum speedup hold on a second VM?

A second Boat VM ran the same input pattern, six warmups and 60 interleaved calls, rotating four binaries on one CPU. All four printed the same sums. Median microseconds per call include process startup. The previous build used a single lookup per byte. The two experimental builds process 16 bytes together. The build labelled Current bcore in this table allocated the larger table only when a read reached 2,048 bytes.

| Bytes | Previous bcore | Fixed-size table | Current bcore | GNU |
|---:|---:|---:|---:|---:|
| 960 | 165 | 159 | 188 | 646 |
| 3,932,160 | 8,191 | 1,897 | 1,867 | 1,500 |
| 16,777,216 | 34,070 | 7,783 | 7,588 | 3,961 |

The 3.75 MiB call took about a quarter of its previous time. GNU still led on both large inputs here. The small input was slower than the previous build despite skipping the large table. [Previous eight calls](https://github.com/maria-rcks/bcore/blob/66e528fc29302d1250525605dfdd277b9f8760ca/docs/numbers.md#bos-tool-calls)

### POSIX cksum with carry-less multiplication

On December 28, 2026, two focused builds included only the `cksum` dispatch entry. Both used Blood 0.0.23, clang 19 and musl. The baseline was `897a5fb`. The new build uses PCLMULQDQ to process groups of 64 bytes when available and keeps the table implementation on other CPUs. Both executables were 206,536 bytes. The text size grew by 760 bytes.

Each cell gives the median microseconds from launch through exit for two runs on CPU 1 of an AMD EPYC 7B13 at nice level 15. Python rotated the three programs for six warmups and 60 measured rounds (300 for one 960-byte file), reversing order in the second run. All used the C locale and matched GNU before timing. Timed output went to `/dev/null`. Files used the warm input pattern above. The pipe carried 513 repetitions of bytes 0 through 255 followed by `x`.

| Input | Baseline | PCLMULQDQ | GNU 9.7 |
|---|---:|---:|---:|
| 960 bytes | 386 / 348 | 375 / 366 | 2,398 / 2,139 |
| 2,047 bytes | 366 / 356 | 363 / 360 | 2,232 / 2,102 |
| 2,048 bytes | 417 / 367 | 392 / 368 | 2,463 / 2,131 |
| 2,049 bytes | 400 / 379 | 359 / 366 | 2,262 / 2,140 |
| 3.75 MiB | 2,971 / 2,892 | 1,302 / 1,233 | 3,575 / 3,403 |
| 16 MiB | 12,643 / 12,863 | 5,380 / 5,355 | 7,472 / 7,572 |
| 960 bytes repeated 128 times in one call | 1,500 / 1,510 | 1,180 / 1,224 | 3,563 / 3,650 |
| Pipe, 131,329 bytes | 770 / 729 | 687 / 662 | 2,765 / 2,561 |

Both large files took 56–58% less time. The 128-file call improved by 19–21%. A single 960-byte file was 2.8% faster in one run and 5.2% slower in the other. In a further 1,800 pairs with the starting program shuffled, the median was 370 µs before and 373 µs after. There was no consistent speedup for one small file.

## Version sorting

On December 29, 2026, `sort -V t` ran in the C locale on CPU 1 of an AMD EPYC 7B13 at nice level 15. The earlier bcore build (`e945d50`) was already faster than GNU 9.7 here. Both bcore builds used Blood 0.0.23, clang 19 and musl. They read one file at a time from tmpfs and kept the input in memory. Output matched GNU byte for byte with fallback blocked before timing to `/dev/null`.

Each cell gives the median wall time in milliseconds for round one and round two. Each shuffle included two calls to each program. A round had two shuffles per large file and four for the version list. The large files came from `test/speed.py --big`, with and without `--other`. For the 300,000 versions, `random.Random(51)` drew the first two choices in `nums` in `test/fuzz.py` until they selected 300 version lines. Restoring the state before those two draws and calling `nums` produced one batch. Repeating this 1,000 times gave 6,625,127 bytes.

| Input | Before | After | GNU 9.7 |
|---|---:|---:|---:|
| Standard | 469 / 467 | 307 / 323 | 5,198 / 5,325 |
| `--other` | 1,871 / 1,930 | 581 / 672 | 5,527 / 5,782 |
| Versions | 194 / 192 | 180 / 181 | 869 / 878 |

On the standard file, different numeric prefixes settled the order without comparing neighboring lines again. On `--other`, which repeats lines from a pool, checking for identical bytes avoided parsing the same version twice. Median CPU time fell from 462 to 310 ms and from 1,905 to 653 ms respectively. Peak memory stayed at 303 and 139 MiB, compared with GNU's 358 and 124 MiB.

On the version list, median CPU time fell from 190 to 177 ms. Both builds used 25 MiB at peak, compared with 22 MiB for GNU. The new build was slower than the old one in one of 16 pairs on that list and none of the 16 pairs across the two large inputs.

Plain `sort` took 149 / 143 ms before and 150 / 143 after on the standard file, 247 / 238 before and 256 / 236 after on `--other`. For `sort -k2` those numbers were 659 / 643 and 664 / 655, then 356 / 376 and 380 / 373. Median paired slowdowns were at most 6 ms, smaller than the variation between duplicate calls to the new build. Peak memory changed by less than 0.1 MiB on each control.

### Sort memory

A second comparison on December 29 used `57ff011` as the baseline and the same inputs, toolchain and CPU as above. Both full bcore executables were 1,038,040 bytes. The text size reported by `size` fell from 1,034,416 to 1,032,688 bytes. GNU 9.7's standalone `sort` was 121,552 bytes.

The 500 MiB limit lets two 32-bit offsets locate the key. The prefix and line position still have 64 bits each. That brings a record down from 32 to 24 bytes. Radix passes now alternate between the records and one temporary array. On `--other` the largest record allocation fell from 33.0 to 24.7 MiB and two 16.5 MiB temporary arrays became one of 24.7 MiB. The standard file needed no temporary array for `-V`. Both builds kept a private copy of the input.

Peak RSS comes from Linux `VmHWM` at process exit in a separate run. Wall times are round medians in milliseconds, with two shuffled calls per program in each repetition. The version sort used the same repetition counts as above. The controls used two repetitions per round on each large input and three on the version list. CPU times combine both rounds and give median user plus system milliseconds. Slower pairs count calls taking longer than the corresponding baseline call.

| Input | Sort | Peak MiB before → after | Wall ms before | Wall ms after | CPU ms before → after | Slower pairs |
|---|---|---:|---:|---:|---:|---:|
| Standard | `-V` | 302.5 → 275.0 | 338 / 329 | 325 / 322 | 324 → 315 | 1/8 |
| `--other` | `-V` | 139.4 → 122.9 | 614 / 670 | 575 / 652 | 641 → 581 | 2/8 |
| Versions | `-V` | 25.2 → 20.5 | 166 / 177 | 165 / 169 | 166 → 165 | 7/16 |
| Standard | Plain | 302.6 → 275.0 | 167 / 163 | 155 / 155 | 162 → 151 | 0/8 |
| `--other` | Plain | 139.8 → 123.2 | 271 / 254 | 236 / 230 | 260 → 232 | 0/8 |
| Versions | Plain | 25.2 → 20.6 | 48 / 49 | 40 / 41 | 48 → 39 | 0/12 |
| Standard | `-k2` | 412.3 → 357.3 | 610 / 640 | 577 / 560 | 604 → 552 | 0/8 |
| `--other` | `-k2` | 139.7 → 123.2 | 389 / 388 | 350 / 355 | 381 → 349 | 0/8 |
| Versions | `-k2` | 25.2 → 20.6 | 69 / 70 | 57 / 60 | 68 → 57 | 0/12 |

| GNU 9.7 `sort -V` | Peak MiB | Wall ms | CPU ms |
|---|---:|---:|---:|
| Standard | 358.2 | 5,086 / 5,062 | 4,962 |
| `--other` | 123.7 | 5,522 / 5,852 | 5,579 |
| Versions | 21.6 | 861 / 877 | 862 |

The new `-V` finished ahead of GNU in all 32 pairs. Its peak was within about 1 MiB of GNU on the two smaller inputs. Against `57ff011`, the median paired savings were 12.2, 37.7 and 1.4 ms respectively. Each was smaller than the median absolute difference between duplicate calls to the new build (20.5, 44.9 and 5.8 ms). These runs show lower memory use with no clear change in version sort speed.

Output bytes and status matched GNU with fallback blocked on all nine workloads. The version list also matched with `-Vs`, `-Vu` and `-Vr`. Separate checks covered ties, keys with 131,072 digits, restricted address space and overwriting the input after the first 64 output bytes.

## Counting lines

On December 29, 2026, `wc -l t` at `f20e76f` took 40.9 ms against GNU 9.7's 44.2 ms on the standard large file and 15.2 against 17.2 ms on `--other` (24 calls each). Both read 256 KiB at a time. On the standard file bcore spent a median 37.4 ms in the kernel and 2.9 ms in user space, which includes scanning the bytes. On `--other` the split was 13.1 and 1.5 ms. These are separate medians from `wait4`. uutils was unavailable, so this comparison cannot settle the earlier three-way tie.

A trial reduced reads to 32 KiB only for line counts with or without byte counts. Both full bcore builds used Blood 0.0.23, clang 19 and musl and were 1,038,040 bytes each. GNU's standalone `wc` was 68,048 bytes. The files came from `test/speed.py` in tmpfs, one at a time. All calls ran on CPU 1 of an AMD EPYC 7B13 at nice level 15 with `LC_ALL=C.UTF-8` and output to `/dev/null`. The first round shuffled two calls per program 12 times for large line counts, 3 times for large controls and 50 times for small inputs. The second round repeated each shuffle in reverse order.

The table gives median wall times in milliseconds for each round. CPU time and peak RSS list the original build, trial and GNU in that order. CPU time combines both rounds. Peak RSS came from `VmHWM` at exit in a separate call. Slower pairs count trial calls that took longer than the original build.

| `wc -l t` | 256 KiB | 32 KiB | GNU 9.7 | CPU ms | Peak KiB | Slower pairs |
|---|---:|---:|---:|---:|---:|---:|
| `--big` | 45.49 / 46.54 | 48.32 / 48.28 | 48.51 / 49.16 | 45.06 / 47.38 / 47.77 | 388 / 148 / 2,428 | 43/48 |
| `--big --other` | 17.36 / 17.40 | 18.02 / 18.04 | 19.36 / 19.58 | 16.86 / 17.49 / 18.93 | 388 / 144 / 2,432 | 40/48 |
| Small | 0.294 / 0.273 | 0.290 / 0.279 | 1.549 / 1.434 | 0.182 / 0.184 / 1.349 | 148 / 144 / 2,392 | 113/200 |
| Small `--other` | 0.288 / 0.290 | 0.292 / 0.298 | 1.568 / 1.519 | 0.188 / 0.190 / 1.402 | 148 / 140 / 2,532 | 96/200 |

On the two large files the trial raised the number of data reads from 768 to 6,141 and from 291 to 2,328. Median paired slowdowns were 2.41 and 0.63 ms, larger than the median absolute gaps between duplicate calls to either build (at most 1.10 and 0.42 ms). The original build lost 2 and 0 pairs to GNU. The trial lost 16 and 2. On the small files median paired differences were under 8 µs with duplicate gaps of 26–37 µs.

Plain `wc` still used 256 KiB reads. It went from 59.0 to 60.6 ms and 162.4 to 167.6 ms on the two large files, slower in 9 and 8 of 12 pairs. `wc -m` went from 45.6 to 45.4 ms and 24.1 to 24.0 ms, slower in 6 of 12 pairs each. On the small files the median paired difference for either control was under 5 µs. Output bytes, diagnostics and status matched GNU with fallback blocked on all twelve workloads. The 256 KiB reads stayed in place.

Both builds also matched GNU with fallback blocked in 214 checks covering interrupted reads, fragmented pipes, stdin offsets, binary data, missing final newlines and counts across block boundaries. The retained build passed all 11 `wc` calls in `test/forms.txt` on generated inputs.

## Finding the last 20 lines

On December 29, 2026, `tail -n 20 t` ran on CPU 1 of an AMD EPYC 7B13 at nice level 15. Both full bcore builds used Blood 0.0.23, clang 19 and musl. Each round shuffled two copies of each command 110 times, with the input from `test/speed.py` in tmpfs and output to `/dev/null`. The table gives median wall time in microseconds from launch through exit for each round. Output and status matched GNU 9.7 with fallback blocked. Toybox was unavailable.

| Input | Before (`573c52d`) | Smaller second read | GNU 9.7 |
|---|---:|---:|---:|
| `--big` | 388 / 387 | 280 / 277 | 1,107 / 1,106 |
| `--big --other` | 276 / 265 | 272 / 266 | 1,096 / 1,058 |
| Small | 269 / 264 | 266 / 266 | 1,073 / 1,077 |
| Small `--other` | 267 / 271 | 269 / 266 | 1,069 / 1,085 |

The standard large file ends 288 bytes into a block. Finding the last 1,118 bytes took another 8 KiB read in place of 128 KiB. Median minor faults fell from 45 to 13 and CPU time from 297 to 189 µs. The median paired saving of 110 µs exceeded the 25 µs median absolute gap between duplicate calls. All three other inputs fit the requested lines in the first read. Longer searches still use 128 KiB blocks after the second read and can need an extra seek.

## Copying to a new regular file

On December 29, 2026, `cat t > new` on m64's `/tmp` tmpfs took 141.4 ms at `dec4934` and 141.8 ms with GNU 9.7 on the standard large file. The earlier suite's 61.9 and 56.5 ms were on a different machine. Here both programs transferred the entire file in one `copy_file_range` call and made one more call to check for EOF. No user-space buffer carried the data. Both versions of `cp` used the same calls after tmpfs refused a clone.

The next run included a fix for the offsets that `cat` leaves after checking an append to its own input or failing a buffered write from stdin. The direct copy stayed the same. Both full builds used Blood 0.0.23, clang 19 and musl and were 1,038,040 bytes. GNU's standalone `cat` was 47,592 bytes.

The files came from `test/speed.py`. The parent opened a fresh destination before timing each call from launch to exit on CPU 1 of an AMD EPYC 7B13 at nice level 15 in `C.UTF-8`. Each shuffle included two calls per program. Round one had six shuffles per large input and 50 per small one. Round two reversed each order. Wall times are median milliseconds per round. CPU times are medians over both rounds, and peak RSS comes from separate runs. The last two columns list the baseline, fixed build and GNU in order.

| Input | `dec4934` | Fixed offsets | GNU 9.7 | CPU ms | Peak KiB |
|---|---:|---:|---:|---:|---:|
| Standard | 145.85 / 152.25 | 146.12 / 151.03 | 146.68 / 149.16 | 144.97 / 144.79 / 145.17 | 396 / 396 / 1,912 |
| `--other` | 55.38 / 55.94 | 55.78 / 56.47 | 57.19 / 57.55 | 54.63 / 54.97 / 56.26 | 396 / 396 / 1,912 |
| Small | 0.255 / 0.245 | 0.249 / 0.243 | 1.063 / 1.037 | 0.180 / 0.177 / 0.950 | 396 / 396 / 1,844 |
| Small `--other` | 0.248 / 0.248 | 0.252 / 0.246 | 0.993 / 0.999 | 0.175 / 0.176 / 0.905 | 400 / 396 / 1,840 |

On the two large inputs, the fixed build lost 11 and 12 of 24 pairs to the baseline and 12 and 7 to GNU. Median paired changes against the baseline were −0.71 and +0.01 ms, within the 5.23 and 0.89 ms median absolute gaps between duplicate calls to the fixed build. Nearly all CPU time went to the kernel. These runs show no clear speed change.

For the standard and alternate large files, the fixed build lost 4 and 5 of 8 pairs to the baseline writing to a pipe, 5 and 1 to `/dev/null`, and 5 and 4 for `cp t new`. Standard `cp` took 147.4 ms against 145.1 ms before and 146.8 ms for GNU. On small files all four comparisons had median paired changes below 6 µs. File and pipe bytes matched GNU with handover blocked.

## Copying from line 100 into a pipe

On December 28, 2026, a focused build of `41208b5` dispatched only `cat` and `tail`. The writer and reader shared CPU 1 of an AMD EPYC 7B13 at nice level 15. These are median milliseconds for nine shuffled rounds using the `--big` inputs, 64 KiB pipe reader and output checks from `test/speed.py`, with the files in tmpfs. Both outputs matched GNU 9.7.

| Input | Bytes | bcore `tail -n +100 t` | GNU `tail -n +100 t` | bcore `cat t` | bcore `cat` on a copy of the suffix |
|---|---:|---:|---:|---:|---:|
| Standard | 201,204,000 | 140.9 | 531.5 | 139.1 | 127.5 |
| `--other` | 76,254,299 | 48.5 | 197.4 | 45.7 | 45.8 |

The focused executable was 243,400 bytes. Peak resident memory for `tail` was 0.3 MiB for bcore and 1.9 MiB for GNU on both inputs. On the larger file bcore spent 2.8 ms of CPU time in user space and 93.7 ms in the kernel. The reader used 42.1 ms of CPU time.

To compare the same bytes on the same file, a separate 13-round run positioned standard input for `cat` at the start of line 100 before timing. On the standard input file, `tail` took 225.1 ms and `cat` 229.1 ms. On the alternate file they took 84.5 and 85.6 ms. Compare programs within each run because the machine's load varied.

Tracing showed one extra write to split the first block after skipping 5,530 or 8,715 bytes. Subsequent full blocks went from `read` to `write` at the same buffer address in 64 KiB units. There was no repeatable cost from skipping the prefix that warranted changing the loop. uutils was unavailable here. Its earlier `splice` result has [different behavior when the file changes](climb.md).

## Earlier suite

Measured on 24 December 2026 on the test machine, a virtual one with 16 processors of an AMD EPYC, 32 GB of memory and Linux 7.0, in Debian 13. bcore was built with Blood 0.0.22 and Debian's clang 19 and has the SHA-256 `85209f2253e061811546320b0c5b63144d16e03f935a6b090f905c41c66257bd`. Beside it ran:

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

**Fastest in 89 of 102 tests, tied in 9, behind in 4.**

Things to know about some rows:

- `cat` and `tail -n +100` of a large file into a pipe: uutils hands over the file's own pages with `splice`, and then the reader sees changes made to the file after `cat` has finished. The originals never show those, so bcore copies.
- `timeout` and `nice` start `true`. toybox runs its own `true` instead of starting a program.
- `cp`, `tee` and `>` with a large file: nearly all of the time goes into the new file, which the kernel makes in the same way for every program.
- `sort` of a large file holds the whole file in memory, and how fast this virtual machine hands memory out changes from run to run. So `sort t` took between 0.11 and 0.23 seconds, and one of ten runs of `sort -k2 t` took 1.26 instead of about 0.44. Up to four threads read the file and fetch the memory; one does the sorting.
- `sha384sum` and `sha512sum` of large files are bcore's own only on a processor with AVX-512, as here. On others the original does them.
- The checksums of large files use a second thread, which reads.

## Small files

Twice 200 runs each on a file of 200 lines, 11 KB, all on one processor.

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD | Against the best other |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `head -n 50 t` | 0.10 | 0.39 | 0.57 | 0.13 | 0.12 | 0.12 | 0.27 | 1.24x faster than sbase |
| `head -c -5 t` | 0.11 | 0.40 | 0.55 | - | 0.16 | - | - | 1.51x faster than BusyBox |
| `tail -n 20 t` | 0.09 | 0.39 | 0.60 | 0.13 | 0.13 | 0.12 | 0.28 | 1.24x faster than sbase |
| `tail -n +100 t` | 0.10 | 0.40 | 0.61 | 0.13 | 0.12 | 0.11 | 0.30 | 1.05x faster than sbase |
| `cat t` | 0.10 | 0.40 | 0.53 | 0.13 | 0.10 | 0.10 | 0.31 | tied |
| `cat -n t` | 0.14 | 0.40 | 0.54 | - | 0.52 | - | 0.38 | 2.8x faster than FreeBSD |
| `nl -ba t` | 0.11 | 0.40 | 0.53 | 0.20 | 0.20 | 0.16 | 0.38 | 1.46x faster than sbase |
| `cut -c1-120 t` | 0.11 | 0.40 | 0.56 | 0.20 | 0.20 | 0.14 | 0.45 | 1.20x faster than sbase |
| `cut -d: -f2 t` | 0.12 | 0.40 | 0.55 | 0.21 | 0.20 | 0.18 | 0.58 | 1.55x faster than sbase |
| `wc -l t` | 0.11 | 0.51 | 0.52 | 0.14 | 0.14 | 0.32 | 0.39\* | 1.33x faster than BusyBox |
| `wc t` | 0.10 | 0.46 | 0.53 | 0.14\* | 0.14\* | 0.31\* | 0.41\* | 1.33x faster than BusyBox |
| `wc -m t` | 0.10 | 0.46 | 0.54 | 0.25 | 0.14 | 0.32 | 0.51\* | 1.32x faster than BusyBox |
| `uniq -c t` | 0.11 | 0.40 | 0.55 | 0.16 | 0.21 | 0.16 | 0.41\* | 1.40x faster than sbase |
| `tr a-z A-Z` | 0.11 | 0.40 | 0.55 | - | 0.13 | 0.40 | 0.46 | 1.12x faster than BusyBox |
| `tr -d \n` | 0.12 | 0.40 | 0.56 | - | 0.13 | 0.37 | 0.46 | 1.14x faster than BusyBox |
| `base64 -w0 t` | 0.11 | 0.39 | 0.51 | 0.17 | 0.13 | - | - | 1.17x faster than BusyBox |
| `base64 -d b64` | 0.11 | 0.42 | 0.55 | 0.31 | 0.17 | - | - | 1.54x faster than BusyBox |
| `seq 1 100` | 0.09 | 0.38 | 0.50 | 0.14 | 0.12 | 0.11 | 0.32 | 1.21x faster than sbase |
| `seq 1 3 100` | 0.09 | 0.38 | 0.50 | 0.13 | 0.10 | 0.10 | 0.30 | 1.15x faster than sbase |
| `sort t` | 0.12 | 0.46 | 0.92 | 0.21 | 0.22 | 0.17 | 1.15 | 1.43x faster than sbase |
| `sort -u t` | 0.12 | 0.45 | 0.90 | 0.21 | 0.22 | 0.17 | 1.13 | 1.46x faster than sbase |
| `sort -rn t` | 0.12 | 0.45 | 0.90 | 0.27 | 0.32 | 0.33 | 1.10 | 2.2x faster than toybox |
| `sort -k2 t` | 0.13 | 0.46 | 0.94 | 0.63 | 0.61 | 0.31 | 1.18 | 2.4x faster than sbase |
| `sort -t: -k2,2n t` | 0.13 | 0.45 | 0.89 | 0.27 | 0.31 | 0.20 | 1.17 | 1.58x faster than sbase |
| `sha1sum t` | 0.11 | 0.86 | 0.51 | 0.15 | 0.13 | 0.14 | - | 1.21x faster than BusyBox |
| `sha256sum t` | 0.11 | 0.90 | 0.55 | 0.80 | 0.13 | 0.14 | - | 1.20x faster than BusyBox |
| `sha384sum t` | 0.12 | 0.87 | 0.54 | 0.59 | 0.14 | 0.13 | - | 1.08x faster than sbase |
| `sha512sum t` | 0.12 | 0.87 | 0.54 | 0.60 | 0.15 | 0.13 | - | 1.13x faster than sbase |
| `b2sum t` | 0.11 | 0.38 | 0.51 | - | - | - | - | 3.4x faster than GNU |
| `md5sum t` | 0.11 | 0.88 | 0.54 | 0.15 | 0.13 | 0.12 | - | tied |
| `shasum t` | 0.14 | 9.96 | - | - | - | - | - | 72x faster than GNU |
| `shasum -a 256 t` | 0.13 | 9.72 | - | - | - | - | - | 75x faster than GNU |
| `date` | 0.11 | 0.41 | 1.23 | 0.15 | 0.12 | 0.11 | 0.33 | 1.05x faster than sbase |
| `date -u +%s` | 0.10 | 0.40 | 0.61 | 0.14 | 0.12 | 0.12 | 0.32 | 1.16x faster than sbase |
| `basename /a/b.c` | 0.08 | 0.37 | 0.45 | 0.12 | 0.09 | 0.09 | 0.35 | 1.07x faster than BusyBox |
| `dirname /a/b.c` | 0.09 | 0.37 | 0.45 | 0.12 | 0.09 | 0.09 | 0.25 | 1.07x faster than sbase |
| `readlink -f t` | 0.09 | 0.38 | 0.50 | 0.13 | 0.12 | 0.09 | - | 1.09x faster than sbase |
| `realpath t` | 0.09 | 0.37 | 0.50 | 0.13 | 0.11 | - | 0.25 | 1.22x faster than BusyBox |
| `true` | 0.07 | 0.24 | 0.40 | 0.11 | 0.08 | 0.08 | 0.23 | 1.12x faster than BusyBox |
| `expr 474 + 1` | 0.09 | 0.40 | 0.46 | - | 0.11 | 0.11 | 0.35 | 1.13x faster than sbase |
| `expr conftest.o : .*\.\(.*\)` | 0.10 | 0.42 | 0.53 | - | 0.13 | 0.14 | 0.38 | 1.34x faster than BusyBox |
| `env A=1 true` | 0.29 | 0.56 | 0.76 | 0.33 | 0.31 | 0.30 | 0.44 | tied |
| `timeout 5 true` | 0.34 | 0.69 | 0.84 | 0.21 | 0.39 | - | 0.57 | 1.61x slower than toybox |
| `nice -n 5 true` | 0.30 | 0.57 | 0.68 | 0.14 | 0.30 | 0.30 | 0.45 | 2.2x slower than toybox |
| `cp k3 new` | 0.10 | 0.54 | 0.71 | 0.14 | 0.11 | 0.11 | 0.31 | 1.08x faster than sbase |
| `mv k3 k4` | 0.09 | 0.54 | 0.61 | 0.13 | 0.10 | 0.10 | 0.29 | 1.05x faster than sbase |
| `rm -f k5` | 0.10 | 0.38 | 0.53 | 0.13 | 0.10 | 0.10 | 0.36 | tied |
| `mkdir dd` | 0.09 | 0.46 | 0.48 | 0.12 | 0.09 | 0.09 | 0.25 | 1.09x faster than sbase |
| `touch t` | 0.08 | 0.37 | 0.51 | 0.12 | 0.09 | 0.09 | 0.24 | 1.07x faster than BusyBox |
| `ln -s t ll` | 0.09 | 0.37 | 0.52 | 0.13 | 0.10 | 0.10 | 0.57 | 1.06x faster than sbase |
| `chmod 644 t` | 0.08 | 0.37 | 0.54 | 0.12 | 0.09 | 0.09 | 0.26 | 1.12x faster than sbase |
| `mktemp ./mXXXXXX` | 0.10 | 0.40 | 0.52 | 0.14 | 0.11 | 0.11 | 0.28 | 1.09x faster than BusyBox |
| `cp t new` | 0.10 | 0.55 | 0.71 | 0.14 | 0.11 | 0.11 | 0.31 | 1.09x faster than BusyBox |
| `tee new` | 0.10 | 0.38 | 0.50 | 0.13 | 0.13 | 0.11 | 0.26 | 1.10x faster than sbase |
| `\| cat t` | 0.10 | 0.40 | 0.52 | 0.14 | 0.11 | 0.13 | 0.31 | 1.04x faster than BusyBox |
| `\| tail -n +100 t` | 0.11 | 0.40 | 0.61 | 0.14 | 0.13 | 0.12 | 0.31 | 1.15x faster than sbase |
| `\| tr a-z A-Z` | 0.12 | 0.40 | 0.55 | - | 0.15 | 0.42 | 0.46 | 1.28x faster than BusyBox |
| `\| seq 1 3 100` | 0.10 | 0.39 | 0.50 | 0.13 | 0.12 | 0.11 | 0.31 | 1.17x faster than sbase |
| `> cat t` | 0.10 | 0.38 | 0.51 | 0.13 | 0.10 | 0.11 | 0.31 | 1.05x faster than BusyBox |
| `> tail -n +100 t` | 0.10 | 0.39 | 0.60 | 0.13 | 0.12 | 0.10 | 0.30 | 1.06x faster than sbase |

## Large files

Twice 5 runs each on a file of 3.6 million lines, 201 MB, twice 100 runs for calls that take less than 10 ms, and fewer for what takes longer than two seconds.

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD | Against the best other |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| `head -n 50 t` | 0.11 | 0.47 | 0.67 | 0.16 | 0.14 | 0.14 | 0.31 | 1.27x faster than sbase |
| `head -c -5 t` | 8.46 | 32.7 | 9.08 | - | 612 | - | - | tied |
| `tail -n 20 t` | 0.25 | 0.72 | 0.99 | 0.25 | 1.88 | 53.0 | 0.46 | tied |
| `tail -n +100 t` | 7.87 | 33.6 | 9.27 | 34.6 | 80.6 | 94.8 | 636 | 1.18x faster than uutils |
| `cat t` | 7.25 | 20.6 | 8.39 | 33.2 | 8.30 | 85.7 | 9.84 | 1.14x faster than BusyBox |
| `cat -n t` | 38.3 | 115 | 223 | - | 1735 | - | 989 | 3.0x faster than GNU |
| `nl -ba t` | 68.3 | 301 | 309 | 1086 | 1416 | 572 | 271\* | 4.0x faster than FreeBSD |
| `cut -c1-120 t` | 30.5 | 254 | 160 | 1070 | 1360 | 330 | 1163 | 5.3x faster than uutils |
| `cut -d: -f2 t` | 47.3 | 157 | 185 | 1347 | 1263 | 1062 | 3841 | 3.3x faster than GNU |
| `wc -l t` | 21.4 | 23.2 | 23.4 | 262 | 417 | 3873 | 113\* | tied |
| `wc t` | 26.3 | 239 | 267 | 255\* | 438 | 3940\* | 422\* | 9.1x faster than GNU |
| `wc -m t` | 22.4 | 230 | 24.1 | 2323 | 417 | 3647 | 2422\* | 1.08x faster than uutils |
| `uniq -c t` | 88.5 | 280 | 262 | 658 | 1703 | 720 | 563\* | 3.0x faster than uutils |
| `tr a-z A-Z` | 23.3 | 84.5 | 64.8 | - | 235 | 4927 | 1293 | 2.8x faster than uutils |
| `tr -d \n` | 46.4 | 95.3 | 84.9 | - | 265 | 4487 | 1349 | 1.83x faster than uutils |
| `base64 -w0 t` | 30.3 | 96.0 | 64.6 | 884 | 243 | - | - | 2.1x faster than uutils |
| `base64 -d b64` | 52.4 | 322 | 357 | 3151 | 1052 | - | - | 6.1x faster than GNU |
| `seq 1 20000000` | 7.54 | 131 | 259 | 2289 | 3044 | 2289 | 2690 | 17x faster than GNU |
| `seq 1 3 20000000` | 13.1 | 49.4 | 89.4 | 762 | 1042 | 763 | 928 | 3.8x faster than GNU |
| `seq 9000000 -7 1` | 2.88 | 187 | 184 | 154 | 203 | 151 | 167 | 52x faster than sbase |
| `seq -w 1 2 9000000` | 8.81 | 685 | 33.2 | 652 | 680 | 526 | 592 | 3.8x faster than uutils |
| `sort t` | 175 | 321 | 216 | 998 | 1518 | 776 | 5177 | 1.23x faster than uutils |
| `sort -u t` | 126 | 409 | 229 | 1046 | 1492 | 900 | 4410 | 1.82x faster than uutils |
| `sort -rn t` | 158 | 358 | 389 | 4399 | 8243 | 10708 | 4586 | 2.3x faster than GNU |
| `sort -k2 t` | 439 | 700 | 1552 | 36539 | 37779 | 25615 | 13260 | 1.59x faster than GNU |
| `sort -t: -k2,2n t` | 190 | 417 | 372 | 2147 | 3189 | 1192 | 4590 | 1.95x faster than uutils |
| `sha1sum t` | 92.5 | 111 | 110 | 513 | 124 | 731 | - | 1.18x faster than uutils |
| `sha256sum t` | 103 | 121 | 121 | 12327 | 144 | 678 | - | 1.18x faster than GNU |
| `sha384sum t` | 179 | 201 | 250 | 8449 | 440 | 465 | - | 1.12x faster than GNU |
| `sha512sum t` | 177 | 194 | 248 | 8421 | 444 | 451 | - | 1.10x faster than GNU |
| `b2sum t` | 138 | 163 | 260 | - | - | - | - | 1.18x faster than GNU |
| `md5sum t` | 216 | 241 | 287 | 439 | 301 | 338 | - | 1.11x faster than GNU |
| `shasum t` | 93.9 | 228 | - | - | - | - | - | 2.4x faster than GNU |
| `shasum -a 256 t` | 106 | 435 | - | - | - | - | - | 4.1x faster than GNU |
| `cp t new` | 52.5 | 57.9 | 58.2 | 56.8 | 52.8 | 145 | 55.8 | tied |
| `tee new` | 56.2 | 70.2 | 60.8 | 82.7 | 212 | 179 | 67.4 | 1.08x faster than uutils |
| `\| cat t` | 45.1 | 70.4 | 23.2 | 84.3 | 47.7 | 246 | 36.1 | 1.94x slower than uutils |
| `\| tail -n +100 t` | 60.4 | 96.9 | 24.6 | 78.3 | 236 | 248 | 723 | 2.5x slower than uutils |
| `\| tr a-z A-Z` | 70.9 | 144 | 97.3 | - | 449 | 5536 | 1433 | 1.37x faster than uutils |
| `\| seq 1 3 9000000` | 14.8 | 34.6 | 34.4 | 362 | 517 | 389 | 404 | 2.3x faster than uutils |
| `> cat t` | 61.9 | 56.5 | 63.9 | 75.5 | 61.6 | 147 | 56.8 | tied |
| `> tail -n +100 t` | 55.0 | 73.8 | 59.3 | 76.8 | 141 | 146 | 695 | 1.08x faster than uutils |

## Memory

The most each process had in memory, in MB. First with the small file:

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD |
|---|--:|--:|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.3 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 1.7 |
| `head -c -5 t` | 0.3 | 2.0 | 4.7 | - | 0.6 | - | - |
| `tail -n 20 t` | 0.2 | 2.1 | 5.0 | 0.5 | 0.6 | 0.5 | 1.7 |
| `tail -n +100 t` | 0.2 | 2.1 | 5.0 | 0.5 | 0.5 | 0.5 | 1.6 |
| `cat t` | 0.3 | 2.0 | 4.3 | 0.5 | 0.6 | 0.4 | 1.9 |
| `cat -n t` | 0.4 | 2.0 | 4.5 | - | 0.6 | - | 2.1 |
| `nl -ba t` | 0.3 | 2.1 | 4.8 | 0.5 | 0.6 | 0.4 | 2.1 |
| `cut -c1-120 t` | 0.3 | 2.0 | 4.9 | 0.5 | 0.6 | 0.4 | 2.1 |
| `cut -d: -f2 t` | 0.3 | 2.0 | 4.9 | 0.5 | 0.6 | 0.4 | 2.0 |
| `wc -l t` | 0.2 | 2.6 | 4.6 | 0.5 | 0.6 | 0.5 | 2.3 |
| `wc t` | 0.2 | 2.3 | 4.6 | 0.5 | 0.6 | 0.5 | 2.3 |
| `wc -m t` | 0.2 | 2.3 | 4.8 | 0.5 | 0.6 | 0.5 | 2.2 |
| `uniq -c t` | 0.3 | 2.1 | 4.5 | 0.5 | 0.6 | 0.5 | 2.0 |
| `tr a-z A-Z` | 0.3 | 2.1 | 4.4 | - | 0.5 | 0.5 | 2.0 |
| `tr -d \n` | 0.3 | 2.1 | 4.4 | - | 0.5 | 0.5 | 2.0 |
| `base64 -w0 t` | 0.3 | 2.1 | 4.6 | 0.5 | 0.6 | - | - |
| `base64 -d b64` | 0.3 | 2.0 | 4.5 | 0.5 | 0.6 | - | - |
| `seq 1 100` | 0.3 | 2.0 | 4.8 | 0.5 | 0.6 | 0.5 | 2.2 |
| `seq 1 3 100` | 0.3 | 2.1 | 4.8 | 0.5 | 0.6 | 0.5 | 2.1 |
| `sort t` | 0.4 | 2.0 | 5.7 | 0.5 | 0.6 | 0.5 | 4.3 |
| `sort -u t` | 0.4 | 2.0 | 5.7 | 0.5 | 0.6 | 0.5 | 4.3 |
| `sort -rn t` | 0.4 | 2.0 | 5.7 | 0.5 | 0.6 | 0.5 | 4.3 |
| `sort -k2 t` | 0.4 | 2.1 | 5.8 | 0.5 | 0.6 | 0.5 | 4.3 |
| `sort -t: -k2,2n t` | 0.4 | 2.0 | 5.8 | 0.5 | 0.6 | 0.5 | 4.1 |
| `sha1sum t` | 0.3 | 4.3 | 4.4 | 0.5 | 0.6 | 0.5 | - |
| `sha256sum t` | 0.3 | 4.3 | 4.4 | 0.5 | 0.6 | 0.5 | - |
| `sha384sum t` | 0.4 | 4.3 | 4.4 | 0.5 | 0.6 | 0.5 | - |
| `sha512sum t` | 0.4 | 4.4 | 4.4 | 0.5 | 0.6 | 0.5 | - |
| `b2sum t` | 0.4 | 2.2 | 4.6 | - | - | - | - |
| `md5sum t` | 0.4 | 4.3 | 4.5 | 0.5 | 0.6 | 0.4 | - |
| `shasum t` | 0.4 | 8.3 | - | - | - | - | - |
| `shasum -a 256 t` | 0.4 | 8.2 | - | - | - | - | - |
| `date` | 0.3 | 2.1 | 5.2 | 0.5 | 0.6 | 0.4 | 1.9 |
| `date -u +%s` | 0.3 | 2.2 | 5.0 | 0.6 | 0.6 | 0.4 | 2.0 |
| `basename /a/b.c` | 0.2 | 2.0 | 4.3 | 0.5 | 0.5 | 0.4 | 2.0 |
| `dirname /a/b.c` | 0.2 | 1.9 | 4.3 | 0.5 | 0.5 | 0.4 | 1.4 |
| `readlink -f t` | 0.3 | 2.0 | 4.4 | 0.5 | 0.6 | 0.4 | - |
| `realpath t` | 0.3 | 2.0 | 4.4 | 0.5 | 0.5 | - | 1.6 |
| `true` | 0.2 | 1.4 | 3.4 | 0.5 | 0.5 | 0.5 | 1.4 |
| `expr 474 + 1` | 0.3 | 2.4 | 4.1 | - | 0.6 | 0.4 | 2.1 |
| `expr conftest.o : .*\.\(.*\)` | 0.3 | 2.2 | 5.0 | - | 0.6 | 0.4 | 2.0 |
| `env A=1 true` | 1.4 | 1.4 | 1.4 | 1.4 | 1.4 | 1.4 | 1.4 |
| `timeout 5 true` | 0.3 | 2.0 | 4.6 | 0.5 | 1.4 | - | 1.6 |
| `nice -n 5 true` | 1.4 | 1.4 | 1.4 | 0.5 | 1.4 | 1.4 | 1.4 |
| `cp k3 new` | 0.2 | 2.3 | 5.0 | 0.5 | 0.6 | 0.4 | 1.5 |
| `mv k3 k4` | 0.2 | 2.5 | 4.9 | 0.5 | 0.5 | 0.4 | 1.5 |
| `rm -f k5` | 0.3 | 1.9 | 4.6 | 0.5 | 0.5 | 0.4 | 2.0 |
| `mkdir dd` | 0.2 | 2.3 | 4.6 | 0.5 | 0.6 | 0.4 | 1.5 |
| `touch t` | 0.2 | 2.0 | 4.6 | 0.5 | 0.5 | 0.5 | 1.4 |
| `ln -s t ll` | 0.3 | 1.9 | 4.5 | 0.5 | 0.5 | 0.4 | 3.6 |
| `chmod 644 t` | 0.2 | 2.1 | 4.7 | 0.5 | 0.5 | 0.4 | 1.5 |
| `mktemp ./mXXXXXX` | 0.3 | 2.0 | 4.3 | 0.5 | 0.6 | 0.4 | 1.5 |
| `cp t new` | 0.2 | 2.4 | 5.0 | 0.5 | 0.7 | 0.4 | 1.5 |
| `tee new` | 0.2 | 2.0 | 4.5 | 0.5 | 0.6 | 0.5 | 1.4 |
| `\| cat t` | 0.3 | 1.9 | 4.3 | 0.5 | 0.6 | 0.4 | 1.9 |
| `\| tail -n +100 t` | 0.2 | 2.1 | 5.0 | 0.5 | 0.5 | 0.5 | 1.6 |
| `\| tr a-z A-Z` | 0.3 | 2.0 | 4.4 | - | 0.5 | 0.5 | 2.1 |
| `\| seq 1 3 100` | 0.3 | 2.1 | 4.8 | 0.5 | 0.6 | 0.5 | 2.1 |
| `> cat t` | 0.3 | 2.0 | 4.3 | 0.5 | 0.6 | 0.4 | 1.8 |
| `> tail -n +100 t` | 0.2 | 2.1 | 5.0 | 0.5 | 0.5 | 0.5 | 1.7 |

With the large file:

| Call | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD |
|---|--:|--:|--:|--:|--:|--:|--:|
| `head -n 50 t` | 0.3 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 1.7 |
| `head -c -5 t` | 0.4 | 2.0 | 4.7 | - | 0.6 | - | - |
| `tail -n 20 t` | 0.2 | 2.1 | 5.1 | 0.5 | 0.5 | 0.5 | 1.6 |
| `tail -n +100 t` | 0.3 | 2.1 | 5.0 | 0.5 | 0.6 | 0.5 | 1.7 |
| `cat t` | 0.4 | 2.1 | 4.3 | 0.5 | 0.6 | 0.4 | 2.0 |
| `cat -n t` | 0.5 | 2.3 | 4.5 | - | 0.6 | - | 2.0 |
| `nl -ba t` | 0.8 | 2.0 | 4.8 | 0.5 | 0.6 | 0.4 | 2.2 |
| `cut -c1-120 t` | 0.5 | 1.9 | 4.9 | 0.5 | 0.6 | 0.4 | 2.1 |
| `cut -d: -f2 t` | 0.5 | 2.0 | 4.9 | 0.5 | 0.6 | 0.4 | 2.1 |
| `wc -l t` | 0.4 | 2.6 | 4.6 | 0.5 | 0.6 | 0.5 | 2.3 |
| `wc t` | 0.4 | 2.4 | 4.6 | 0.5 | 0.6 | 0.5 | 2.3 |
| `wc -m t` | 0.4 | 2.4 | 4.8 | 0.5 | 0.6 | 0.5 | 2.3 |
| `uniq -c t` | 0.5 | 2.1 | 4.7 | 0.5 | 0.6 | 0.5 | 2.0 |
| `tr a-z A-Z` | 0.4 | 2.0 | 4.4 | - | 0.5 | 0.5 | 2.0 |
| `tr -d \n` | 0.5 | 2.0 | 4.4 | - | 0.5 | 0.5 | 1.9 |
| `base64 -w0 t` | 0.4 | 2.1 | 4.6 | 0.5 | 0.6 | - | - |
| `base64 -d b64` | 0.6 | 2.0 | 4.5 | 0.5 | 0.6 | - | - |
| `seq 1 20000000` | 0.5 | 2.0 | 4.8 | 0.5 | 0.6 | 0.5 | 2.1 |
| `seq 1 3 20000000` | 0.6 | 2.1 | 4.8 | 0.5 | 0.6 | 0.5 | 2.2 |
| `seq 9000000 -7 1` | 0.6 | 2.1 | 4.8 | 0.5 | 0.6 | 0.5 | 2.2 |
| `seq -w 1 2 9000000` | 0.5 | 2.1 | 4.8 | 0.5 | 0.6 | 0.5 | 2.1 |
| `sort t` | 302.2 | 633.0 | 279.9 | 260.6 | 259.5 | 286.9 | 965.5 |
| `sort -u t` | 302.2 | 632.9 | 279.9 | 260.6 | 259.5 | 286.9 | 965.5 |
| `sort -rn t` | 302.3 | 633.3 | 444.7 | 260.6 | 259.5 | 286.9 | 1047.4 |
| `sort -k2 t` | 412.0 | 632.8 | 335.1 | 260.6 | 259.5 | 286.9 | 1761.2 |
| `sort -t: -k2,2n t` | 302.3 | 632.9 | 390.1 | 260.6 | 259.5 | 286.9 | 1405.0 |
| `sha1sum t` | 0.8 | 4.5 | 4.4 | 0.5 | 0.6 | 0.5 | - |
| `sha256sum t` | 0.8 | 4.3 | 4.4 | 0.5 | 0.6 | 0.5 | - |
| `sha384sum t` | 0.8 | 4.5 | 4.4 | 0.5 | 0.6 | 0.5 | - |
| `sha512sum t` | 0.8 | 4.5 | 4.4 | 0.5 | 0.6 | 0.5 | - |
| `b2sum t` | 0.8 | 2.2 | 4.6 | - | - | - | - |
| `md5sum t` | 0.8 | 4.3 | 4.5 | 0.5 | 0.6 | 0.4 | - |
| `shasum t` | 0.8 | 8.2 | - | - | - | - | - |
| `shasum -a 256 t` | 0.8 | 8.3 | - | - | - | - | - |
| `cp t new` | 0.2 | 2.4 | 5.0 | 0.5 | 0.6 | 0.4 | 1.4 |
| `tee new` | 0.4 | 2.0 | 4.5 | 0.5 | 0.6 | 0.5 | 1.4 |
| `\| cat t` | 0.4 | 2.0 | 4.4 | 0.5 | 0.6 | 0.4 | 1.8 |
| `\| tail -n +100 t` | 0.3 | 2.0 | 5.0 | 0.5 | 0.5 | 0.5 | 1.6 |
| `\| tr a-z A-Z` | 0.4 | 2.0 | 4.4 | - | 0.6 | 0.5 | 2.0 |
| `\| seq 1 3 9000000` | 0.6 | 2.1 | 4.8 | 0.5 | 0.6 | 0.5 | 2.0 |
| `> cat t` | 0.4 | 2.1 | 4.4 | 0.5 | 0.6 | 0.4 | 1.9 |
| `> tail -n +100 t` | 0.3 | 2.0 | 5.0 | 0.5 | 0.5 | 0.5 | 1.6 |

## Size on disk

| | MB | |
|---|--:|---|
| sbase | 0.49 | one static file for 100 tools |
| toybox | 0.78 | one static file for 243 |
| FreeBSD | 0.78 | 29 of the 39 tools, and they need shared libraries |
| bcore | 0.81 | one static file for 39 |
| BusyBox | 1.20 | one static file for 407 |
| GNU | 2.46 | 38 of the 39 tools, and they need shared libraries |
| uutils | 13.68 | one static file for 106 |

toybox, BusyBox, sbase and uutils contain many tools that bcore doesn't have.
