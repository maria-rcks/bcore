<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo/wordmark-dark.svg">
  <img src="logo/wordmark-light.svg" alt="bcore" height="56">
</picture>

`cat`, `sort`, `cp` and 35 more of the everyday core utilities, written in [Blood](https://blood-lang.org). One static file of 0.7 MB answers to all of the names, and gives the same answers as GNU coreutils 9.7, to the byte.

## How much faster

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/numbers-dark.svg">
  <img src="docs/numbers-light.svg" alt="Count the words in 201 MB: bcore 31 ms, GNU 210 ms, uutils 234 ms, toybox 239 ms, FreeBSD 353 ms, BusyBox 406 ms, sbase 3.3 s. Sort 201 MB: bcore 174 ms, uutils 188 ms, GNU 289 ms, sbase 625 ms, toybox 774 ms, BusyBox 1.2 s, FreeBSD 4.0 s. Sort by the second column: bcore 490 ms, GNU 783 ms, uutils 2.0 s, FreeBSD 11 s, sbase 23 s, toybox 31 s, BusyBox 31 s. Count repeated lines: bcore 77 ms, GNU 223 ms, uutils 229 ms, FreeBSD 454 ms, toybox 510 ms, sbase 564 ms, BusyBox 1.4 s. Print a small file: sbase 106 µs, BusyBox 108 µs, bcore 114 µs, toybox 130 µs, FreeBSD 281 µs, GNU 363 µs, uutils 551 µs. Pass a large file through a pipe: uutils 22 ms, FreeBSD 31 ms, BusyBox 36 ms, bcore 45 ms, GNU 56 ms, toybox 58 ms, sbase 155 ms." width="760">
</picture>

Fastest in 63 of 100 tests, tied in 21, behind in 16. It is furthest behind, up to 2.4 times in these tests and about 3 in a check on another machine, where `cat`, `head` and `tail` only pass on a large file: uutils lets the reader see changes made after `cat` has finished, and bcore doesn't. All files were in memory, so a disk adds its own time to every program.

[All tests](docs/numbers.md)

## What to know first

What bcore can't answer as GNU does it doesn't try: it starts the original in `/usr/bin` with the same words. So it works beside coreutils and doesn't replace it. It is young, and it includes commands that delete and overwrite files.

## Build and use

It runs on Linux on x86-64. It needs [Blood](https://blood-lang.org) 0.0.20, clang, lld and musl. The numbers above are from a build with Debian 13's clang 19:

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
