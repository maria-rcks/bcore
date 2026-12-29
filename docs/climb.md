# Climbing

The goal: every row won against every alternative, not only against GNU. This is a record of what was tried to get there, so that nobody tries the same thing twice. One command times every row, ours beside GNU's and another's, in turns:

    python3 test/speed.py ./bcore /usr/bin --beside uutils=/path/to/coreutils [--beside NAME=PROGRAM]... [--big] --save FILE

`--beside old=/path/to/an/older/bcore` shows what a change won. `--other` takes files of another kind, to see whether a gain holds there too.

## Where it began

2026-12-23, 8 x AMD EPYC, Linux 7.0.0-44-generic, GNU coreutils 9.7, uutils 0.13.0. All small rows were won against GNU and uutils; the other four rivals weren't measured yet. These large ones were lost, in milliseconds. After `|` the output goes into a pipe that someone reads.

| Row | bcore | GNU | uutils |
|---|--:|--:|--:|
| `\| cat t` | 43.1 | 41.5 | 11.3 |
| `\| tail -n +100 t` | 34.4 | 47.1 | 11.8 |
| `cat t` | 9.5 | 8.6 | 3.8 |
| `head -c -5 t` | 9.6 | 23.1 | 3.9 |
| `seq 1 3 20000000` | 109.2 | 44.7 | 83.3 |
| `seq -w 1 2 9000000` | 73.5 | 634.1 | 30.7 |
| `tail -n +100 t` | 9.2 | 23.5 | 3.9 |
| `\| seq 1 3 9000000` | 51.4 | 30.0 | 29.2 |
| `wc -m t` | 13.4 | 185.5 | 11.6 |
| `sort -rn t` | 333.2 | 298.1 | 306.1 |
| `cp t new` | 38.6 | 36.9 | 38.9 |

Two runs of the same build differ by 1 to 3 in 100, `tee` and `cp` by up to 20, and rows with a pipe by up to 40.

## Kept

| Row | Before | After | What |
|---|--:|--:|---|
| `seq 1 3 20000000` | 109 | 27 | adds the step to eight digits at once, as text, instead of turning each number into digits. Any step below a hundred million, also downwards, with `-w`, and with a separator of up to eight bytes |
| `cat t`, `tail -n +100 t`, into a pipe | 47, 50 | 39, 39 | reads 64 KB at a time for a pipe, which holds no more, and 256 KB for anything else. Only a file that fills the first read is asked for |
| `cat t` | 11.3 | 11.0 | the same |
| `wc -m t` | 18.2 | 14.7 | counts plain ASCII in one pass, without checking it for sound characters first |
| `sort t`, `sort -u t`, `sort -rn t` | 298, 304, 320 | 199, 230, 221 | large blocks in pages of 2 MB, and a copy of our own that starts faster than the C library's. A text goes out line by line, so it copies millions of times |
| `sort -k2 t` | 1136 | 910 | no longer handed over from 64 MB on, now that the engine is faster than GNU's threads. It also reads a byte of the next 32 lines ahead of time, so that the processor fetches them together. 413 MB instead of 633 |
| `sort -f`, `-d` on 100 MB | GNU's | 2 to 3 times faster than GNU | done here up to 128 MB instead of 32 |
| `sort -m -d`, short lines | 260 | 107 | finds and changes the keys of a line once, not in every comparison |
| `cat -n t` | 74 | 59 | keeps the last digit apart, because reading 32 bytes of which one was just written makes the processor wait, and looks at 64 bytes at a time, so that most lines take the same path |
| starting, `true` and `cat` of 200 short lines | 0.112, 0.133 | 0.101, 0.103 | three things. Small blocks come from room in the program itself: the C library's needed seven calls to the system. The runtime's memory for each thread became plain memory, as there is one thread. And the code every call runs lies together at the front, with the variables and the room on neighbouring pages, which took the page faults of `cat` from 19 to 11 |
| the same | | 0.001 less | two questions to the processor instead of four, for on a virtual machine each one goes to the host |
| `cat t`, `head -c -5 t`, `tail -n +100 t` to `/dev/null`, large | 27.4, 25.4, 26.3 | 8.2, 7.0, 7.6 | `sendfile` where the output is one of the kernel's memory devices, which are done with the bytes when the call returns |
| every small call | | 0.010 to 0.040 less | on a virtual machine a page that is touched costs about 0.0015 to 0.0028, a mapping 0.0026 and a system call 0.0003, so nearly all of it is fewer pages: 6 faults for `cat` instead of 18. The instructions of x86-64-v3 are tried, not asked for, because `cpuid` goes to the host, 0.0016 each time. A trace of small calls says which functions they run, and a search put those into as few stretches of 64 KB as it could, since the system maps that much at once. The variables are set by the start code and not loaded from the file, and the ones in use share a page with the small blocks. `cat` reads a small file into free room behind those. `tail` prints from the buffer it read into, and `md5sum` no longer maps a second one |
| `env`, `timeout` | 0.72 | 0.62 | the environment is read from memory instead of from `/proc` |
| `date` | 0.26 | 0.23 | one call to the system for the time. Finding the kernel's own code for it took three page faults |
| `sha1sum`, `sha256sum`, `b2sum`, large | 138, 142, 253 | 106, 115, 174 | a second thread reads the file into one block while the other is summed. The blocks were 2 MB at first, which took 4.5 MB of memory instead of 0.7. With 192 KB it is 0.8, for 0 to 5 in 100 of the speed. `b2sum` no longer hands large files to the original |
| `md5sum`, large | 275, the original's | 255 | the same, and a routine that adds what was worked out last at the end of each step |
| `sha384sum`, `sha512sum`, large, on a Zen 4 | 380, the original's | 351 | the same, and the schedule of the next two blocks is worked out beside the rounds of these. The half of each round that makes `a` runs in the vector units, because 22 steps are too many for four integer units |
| the same on a Zen 5 | 179, the original's | 165 | with six integer units everything is faster there. A short trial on the first block decides, as the first version of this was 40 in 100 slower than the original on a Zen 5 |
| `b2sum`, large, on a Zen 4 and a Zen 5 | 373, 156, the original's | 225, 132 | a second thread reads, and the same kind of trial chooses between Blood's routine in the vector units and one without them |
| `sort t`, `sort` of the same lines mixed, large | 102, 353 | 82, 335 | four threads read the file into new memory and count its lines, and three of them fetch the memory for the records while the first one already fills it. After a pause, 111 before and 73 now. On a machine that then has to ask its host for the memory, that part alone took 160 with one thread and 57 with four. The lines are counted before any of that memory is asked for: guessed from the first 64 KB, a text that began with empty lines took 3.6 GB instead of 0.3 |

## Measuring

Under a thousandth of a second, what the machine does beside it hides everything. Gains of 10 microseconds in 100 only showed once all programs ran on one processor in turns. Before that, putting the code in order looked useless.

What ran before counts as well. A program of 13 MB leaves the caches cold, and `cat` of a small file takes 40 microseconds longer after it than after a small one. In a fixed order the same program always has the same neighbour, so the order is shuffled.

How a program's file was written counts, too. Fresh from the linker, `true` takes 2 microseconds longer than a copy of the same file, so all programs are measured as copies.

## Tried and undone

- **`splice` for `cat`, `head` and `tail`.** uutils moves a file into a pipe this way in a third of the time. It is ruled out: `splice` hands the reader the file's own pages, so if the file is changed before the reader gets there, the reader sees the change. GNU's `cat` has copied the bytes by then, and bcore promises GNU's answer. These rows stay lost to uutils.
- **Other ways into a pipe.** New pages of 2 MB that `vmsplice` hands over, each used once, took 41 ms where reading and writing takes 49, and 35 with the pipe raised to 1 MB. It was in for a while and went out again. In a pipe that keeps packets apart (`O_DIRECT`) such pages aren't packets, and a read across the border to the next write lost bytes without a word. A raised pipe lets a writer finish that should have been stopped, stays large for whoever writes next, and counts against what a user may have in all pipes. Slower than reading and writing were small blocks read ahead by a second thread, a file in memory in between, and writing from a mapping of the file. So was a mapping in windows of 64 KB to 200 MB that are filled in advance, although it copies once instead of twice: 41 to 70 against 38 to 44. The time goes into the pages of the pipe, which the kernel takes and fills for every writer. FreeBSD's `cat` with 23 to 36 uses `sendfile`, and that lends the file's pages like `splice`.
- **MD5 and all of SHA-512 in the vector units.** A sixth slower than in the integer units, on a Zen 4.
- **Measuring on one kind of processor.** What gained 25 in 100 on a Zen 4 lost 40 on a Zen 5. Two kinds are the least.
- **32 KB reads for `cat`, `tail` and `wc`.** `wc -l` gained a tenth in one run, the others lost a tenth. A [later trial limited to line counting](numbers.md#counting-lines) took longer on both large files.

- **Buffers on page boundaries, in pages of 2 MB, or of other sizes** for reading. From 16 KB to 1 MB all took the same time but for noise, and so did mapping the file.

## What comes next

The rows that aren't won are in [all numbers](numbers.md). Four reasons are left:

- **`cat` and `tail` of a large file into a pipe** stay behind uutils, see `splice` above. Three threads that prepare large pages come closest without it, and would only catch up with a reader that is itself the limit.
- **`timeout true` and `nice true`** stay behind toybox, which starts no program.
- **`sort`** keeps a copy of the text and [24 bytes per line](numbers.md#sort-memory). Radix passes use up to 24 more bytes per line. Keeping the copy lets `sort f | (sleep 1; cat > f)` finish printing even if the reader truncates the file.
- **A new large file** from `cp`, `tee` or `>` takes the kernel the same time for everyone.

## What limits the rest

- **Starting.** Of the 0.125 milliseconds that `true` takes, about 0.1 are the kernel starting any program at all. What is left is six to eight page faults and seven calls to the system.
- **`tr a-z A-Z`** needs little more than the time it takes to read the file.
- **`sort -V`** used to trail GNU on large files. The [single-core comparison](numbers.md#version-sorting) did not reproduce that loss. Skipping redundant comparisons helped most on repeated lines.
- **`wc -m` with characters past ASCII** checks that they are sound, as GNU does. uutils is a tenth to a fifth faster there.
- **Checksums from a pipe** aren't read ahead.
