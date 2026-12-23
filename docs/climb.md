# Climbing

A record of what was tried to make bcore faster, so that nobody tries the same thing twice. One command times every row, ours beside GNU's and another's, in turns:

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

## Tried and undone

- **`splice` for `cat`, `head` and `tail`.** uutils moves a file into a pipe this way in a third of the time. Not done, on purpose: the pipe then refers to the file's own pages, so if the file is changed before the reader gets there, the reader sees the change. GNU's `cat` has copied the bytes by then.
- **32 KB reads for `cat`, `tail` and `wc`.** `wc -l` gained a tenth in one run, the others lost a tenth.

## What limits the rest

- **`cat`, `head -c -5`, `tail -n +100` of a large file** only copy, so they are as fast as the memory. Only `splice` would beat that, see above.
- **`wc -m` with characters past ASCII** checks that they are sound, as GNU does. uutils is a tenth to a fifth faster there.
- **Checksums** and `b2sum` of large files go to the original.
- **`sort -rn`** and `sort -k2` wait for the new sort engine.

