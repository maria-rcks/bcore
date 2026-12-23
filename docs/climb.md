# Climbing

The goal: every row won against every alternative, not only against GNU. This is a record of what was tried to get there, so that nobody tries the same thing twice. One command times every row, ours beside GNU's and another's, in turns:

    python3 test/speed.py ./bcore /usr/bin --beside uutils=/path/to/coreutils [--big] --save FILE

`--beside old=/path/to/an/older/bcore` shows what a change won. `--other` takes files of another kind, to see whether a gain holds there too.

## Where it began

2026-12-23, 8 x AMD EPYC, Linux 7.0.0-44-generic, GNU coreutils 9.7, uutils 0.13.0. All small rows were won. These large ones were lost, in milliseconds. After `|` the output goes into a pipe that someone reads.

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
| `cat`, 200 short lines | 0.29 | 0.25 | gives out small blocks from room in the program itself. The C library's needed seven calls to the system, and giving a buffer back right before the end was the dearest |

## Tried and undone

- **`splice` for `cat`, `head` and `tail`.** uutils moves a file into a pipe this way in a third of the time. It is ruled out: `splice` hands the reader the file's own pages, so if the file is changed before the reader gets there, the reader sees the change. GNU's `cat` has copied the bytes by then, and bcore promises GNU's answer. These rows stay lost to uutils.
- **32 KB reads for `cat`, `tail` and `wc`.** `wc -l` gained a tenth in one run, the others lost a tenth.

- **Buffers on page boundaries, in pages of 2 MB, or of other sizes** for reading. From 16 KB to 1 MB all took the same time but for noise, and so did mapping the file.
- **Putting the code every call runs in one place**, so that fewer pages of the program are touched. It saved one page fault of 18 and no time that could be measured.

## What limits the rest

- **Starting.** toybox, BusyBox and sbase start 20 to 50 microseconds sooner, out of 200 to 300. About 18 of them are our own code, 5 of which go to asking the processor what it can do, since a virtual machine has to ask its host each time.
- **`tr a-z A-Z`** needs little more than the 30 ms it takes to read 201 MB.
- **`sort -V`** of large files is a little slower than GNU's.

- **`cat`, `head -c -5`, `tail -n +100` of a large file** only copy, so they are as fast as the memory.
- **`wc -m` with characters past ASCII** checks that they are sound, as GNU does. uutils is a tenth to a fifth faster there.
- **Checksums** and `b2sum` of large files go to the original.

