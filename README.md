<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo/wordmark-dark.svg">
  <img src="logo/wordmark-light.svg" alt="bcore" height="56">
</picture>

`cat`, `sort`, `cp` and 35 more of the everyday core utilities, written in [Blood](https://blood-lang.org). One static file of 0.7 MB answers to all of the names, and gives the same answers as GNU coreutils 9.7, to the byte.

## How much faster

| | bcore | GNU | uutils | toybox | BusyBox | sbase | FreeBSD | Against the best other |
|---|--:|--:|--:|--:|--:|--:|--:|---|
| **Large file, ms** | | | | | | | | |
| `wc` | 37.7 | 227 | 300 | 258 | 420 | 3705 | 411 | 6.0x faster than GNU |
| `sort` | 242 | 360 | 231 | 985 | 1378 | 768 | 4027 | 1.05x slower than uutils |
| `sort -k2` | 621 | 1065 | 2903 | 54319 | 54258 | 35968 | 15606 | 1.72x faster than GNU |
| `cut -d: -f2` | 91.8 | 221 | 221 | 1568 | 1735 | 1416 | 4601 | 2.4x faster than GNU |
| `cat -n` | 43.5 | 120 | 224 | - | 1753 | - | 1009 | 2.8x faster than GNU |
| `uniq -c` | 96.3 | 366 | 303 | 745 | 1783 | 749 | 646 | 3.2x faster than uutils |
| `tr a-z A-Z` | 37.0 | 95.2 | 77.3 | - | 301 | 4759 | 1313 | 2.1x faster than uutils |
| `sha256sum` | 131 | 131 | 139 | 11827 | 162 | 697 | - | level |
| `cat \| ...` | 75.5 | 94.9 | 31.4 | 106 | 48.6 | 237 | 46.4 | 2.4x slower than uutils |
| **Small file, ms** | | | | | | | | |
| `cat` | 0.14 | 0.46 | 0.71 | 0.17 | 0.15 | 0.14 | 0.36 | level |
| `sort` | 0.14 | 0.47 | 1.02 | 0.22 | 0.24 | 0.19 | 1.28 | 1.39x faster than sbase |
| `cp`, 3 KB | 0.14 | 0.58 | 0.83 | 0.17 | 0.15 | 0.14 | 0.34 | 1.04x faster than sbase |
| `rm -f`, one file | 0.12 | 0.41 | 0.63 | 0.15 | 0.13 | 0.14 | 0.38 | 1.05x faster than BusyBox |
| `true` | 0.09 | 0.26 | 0.46 | 0.12 | 0.10 | 0.10 | 0.25 | 1.08x faster than sbase |
| **Most memory, MB** | | | | | | | | |
| `cat`, small | 0.3 | 1.8 | 4.3 | 0.5 | 0.6 | 0.3 | 1.8 | level |
| `sort`, large | 304 | 633 | 280 | 261 | 260 | 287 | 965 | 1.2x more than BusyBox |
| **Size on disk, MB** | | | | | | | | |
| the tools | 0.69 | 2.40 | 13.68 | 0.78 | 1.24 | 0.49 | 0.82 | 1.4x more than sbase |

**Fastest of all in 71 of 100 rows, level in 15, behind in 14.** Each row is compared with the best of the others, and level means within 3 in 100.

Behind are five rows in which `cat`, `head` and `tail` only pass on a large file. uutils lets the kernel hand over the file's own pages there, so a reader can see changes made after `cat` has finished, and bcore won't do that. `sort` of a large file is behind by 1.05 because uutils uses every processor, and doing the same is what comes next. `timeout` and `nice` are behind toybox, which runs its own `true` where the others start a program. The other six are 1.03 to 1.08 behind, on small files because of the start, which gets shorter step by step.

Against GNU alone, calls on small files are 1.6 to 6.9 times faster, most of them about three times.

The large file has 3.6 million lines and 201 MB, the small one 200 lines and 11 KB. `-` means that a program can't do it. Measured in memory on 8 processors of an AMD EPYC with GNU coreutils 9.7, uutils 0.13.0, toybox 0.8.15, BusyBox 1.38.0, sbase of December 2026 and FreeBSD 15.1's tools. [All rows](docs/numbers.md), how they were measured, and the command that repeats it. [What was tried](docs/climb.md) to get there.

## What to know first

What bcore can't answer as GNU does it doesn't try: it starts the original in `/usr/bin` with the same words. So it works beside coreutils and doesn't replace it. It is young, and it includes commands that delete and overwrite files.

## Build and use

It runs on Linux on x86-64. It needs [Blood](https://blood-lang.org) 0.0.19, clang, lld and musl. The numbers above are from a build with Debian 13's clang 19:

    sudo apt install clang lld musl-dev
    ./build.sh ./bcore

Then put links to it in a folder that comes before `/usr/bin` in your `PATH`, such as `~/bin`:

    mkdir -p ~/bin && cp bcore ~/bin/
    for t in cat head sort cp; do ln -s bcore ~/bin/$t; done

Leave the programs in `/usr/bin` where they are, because bcore needs them. Where there is no original, such a call ends with a message and the status 127. With `BLOOD_TOOLS_OFF=1` in the environment, every call goes to the original.

If your coreutils isn't 9.7, a few answers can differ between what bcore does itself and what it hands over. On a processor without AVX2 the original does everything.

## What it answers itself

| Tools | Goes to the original |
|---|---|
| `cat` `head` `tail` `nl` | `tail -f`, `nl -bpREGEX` |
| `cut` `wc` `uniq` `tr` | `wc -L`, `uniq -w` in UTF-8, some sets of `tr` such as `[=x=]` |
| `sort` | `-o`, `-g`, `-R`; `-m` on 64 MB or more, and `-f`, `-d` or `-i` on 128 MB or more; whatever would take more than 500 MB of memory |
| `sha1sum` `sha256sum` `sha384sum` `sha512sum` `md5sum` `b2sum` `shasum` | `md5sum`, `b2sum`, `sha384sum` and `sha512sum` of large files; `-c` unless every line is plain and matches |
| `basename` `dirname` `readlink` `realpath` `base64` `seq` | `realpath --relative-to`, `seq` with fractions or `-f` |
| `date` | `-d` with anything but `@SECONDS`, setting the clock |
| `env` `timeout` `nice` `sleep` `true` `false` | `env -S`, negative levels of `nice` |
| `mkdir` `touch` `mktemp` `tee` `ln` `chmod` | most options besides `mkdir -p`, `touch -c`, `mktemp -d`, `tee -a` and `ln -sfn` |
| `cp` `mv` `rm` | copying folders (`cp -r`, `cp -a`), moves to another disk, `rm -ri` and `rm -I` |

The list isn't complete: errors in the command line and `--help` also go to the original, and so does the first file that can't be opened in most tools.

**The language matters.** In `C` and `C.UTF-8` all of the above holds. With `en_US.UTF-8`, which many systems set, `sort`, `uniq`, `date`, `shasum`, counting words or characters with `wc`, and `tr` with classes such as `[:upper:]` go to the original as well, because only the installed locale can say how they behave. In other languages everything does.

## Tests

Random calls of every tool run beside the original, and output, messages, exit status and the place left in the input have to be equal. The commands that change files are also compared by whole folders, and killed at every system call to see that no data is lost. [CONTRIBUTING.md](CONTRIBUTING.md) says how to run them.

## License

[MIT](LICENSE). [THIRD-PARTY.md](THIRD-PARTY.md) lists the code of others in the finished program. [ORIGINS.md](ORIGINS.md) says who wrote bcore and what they had read.
