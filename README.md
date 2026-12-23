<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo/wordmark-dark.svg">
  <img src="logo/wordmark-light.svg" alt="bcore" height="56">
</picture>

`cat`, `sort`, `cp` and 35 more of the everyday core utilities, written in [Blood](https://blood-lang.org) and built to start fast. One static file of 0.7 MB answers to all of the names.

bcore gives the same answers as GNU coreutils 9.7, to the byte. What it can't answer that way it doesn't try: it starts the original in `/usr/bin` with the same words. So it works beside coreutils and doesn't replace it. It is young, and it includes commands that delete and overwrite files.

## Build and use

It runs on Linux on x86-64. It needs [Blood](https://blood-lang.org) 0.0.19, clang, lld and musl. The numbers below are from a build with Debian 13's clang 19:

    sudo apt install clang lld musl-dev
    ./build.sh ./bcore

Then put links to it in a folder that comes before `/usr/bin` in your `PATH`, such as `~/bin`:

    mkdir -p ~/bin && cp bcore ~/bin/
    for t in cat head sort cp; do ln -s bcore ~/bin/$t; done

Leave the programs in `/usr/bin` where they are, because bcore needs them. With `BLOOD_TOOLS_OFF=1` in the environment, every call goes to the original.

If your coreutils isn't 9.7, a few answers can differ between what bcore does itself and what it hands over. On a processor without AVX2 the original does everything.

## What it answers itself

| Tools | Goes to the original |
|---|---|
| `cat` `head` `tail` `nl` | `tail -f`, `nl -bpREGEX` |
| `cut` `wc` `uniq` `tr` | `wc -L`, `uniq -w` in UTF-8, some sets of `tr` such as `[=x=]` |
| `sort` | `-o`, `-g`, `-R`; text keys on 64 MB or more, with `-f`, `-d` or `-i` on 32 MB or more; whatever would take more than 500 MB of memory |
| `sha1sum` `sha256sum` `sha384sum` `sha512sum` `md5sum` `b2sum` `shasum` | `md5sum`, `b2sum`, `sha384sum` and `sha512sum` of large files; `-c` unless every line is plain and matches |
| `basename` `dirname` `readlink` `realpath` `base64` `seq` | `realpath --relative-to`, `seq` with fractions or `-f` |
| `date` | `-d` with anything but `@SECONDS`, setting the clock |
| `env` `timeout` `nice` `sleep` `true` `false` | `env -S`, negative levels of `nice` |
| `mkdir` `touch` `mktemp` `tee` `ln` `chmod` | most options besides `mkdir -p`, `touch -c`, `mktemp -d`, `tee -a` and `ln -sfn` |
| `cp` `mv` `rm` | copying folders (`cp -r`, `cp -a`), moves to another disk, questions such as `rm -i` |

The list isn't complete: errors in the command line and `--help` also go to the original, and so does the first file that can't be opened in most tools.

**The language matters.** In `C` and `C.UTF-8` all of the above holds. With `en_US.UTF-8`, which many systems set, `sort`, `uniq`, `date`, `shasum`, counting words or characters with `wc`, and `tr` with classes such as `[:upper:]` go to the original as well, because only the installed locale can say how they behave. In other languages everything does.

## Against GNU coreutils and uutils

Time for the whole process, in milliseconds:

| | bcore | GNU 9.7 | uutils 0.13 |
|---|--:|--:|--:|
| Start and print: `basename /a/b.c` | 0.58 | 1.37 | 2.11 |
| `cat`, 11 KB | 0.65 | 1.55 | 2.42 |
| `sort`, 11 KB | 0.62 | 1.47 | 4.19 |
| `cp`, 3 KB | 0.70 | 2.08 | 3.07 |
| `rm -f`, one file | 0.63 | 1.51 | 2.49 |
| `sort`, 201 MB | 321 | 639 | 391 |
| `wc`, 201 MB | 39.8 | 357 | 545 |
| `cut -d: -f2`, 201 MB | 138 | 327 | 242 |
| `seq 1 20000000` | 14.9 | 242 | 338 |

On small files bcore is 1.4 to 3.3 times faster than GNU in every row, because it starts faster. It also needs less memory for most jobs: `cat` 0.6 MB, against 2.0 for GNU.

**Where it loses**, on 201 MB:

| | bcore | GNU 9.7 | uutils 0.13 |
|---|--:|--:|--:|
| `cat` | 36.1 | 32.4 | 10.5 |
| `head -c -5` | 28.9 | 88.5 | 10.8 |
| `tail -n +100` | 28.2 | 81.7 | 11.1 |
| `seq 1 3 20000000` | 130 | 81.8 | 106 |
| `b2sum` | 342 | 320 | 243 |
| `tee FILE` | 85.2 | 144 | 74.2 |
| `wc -m` | 42.3 | 336 | 38.6 |
| `cp`, 200 MB | 73.5 | 67.3 | 68.2 |

`sort` holds large files in memory: 302 MB for this one, against 633 for GNU and 279 for uutils. Large files for `md5sum`, `b2sum`, `sha384sum`, `sha512sum` and `sort -k2` go to the original, so there the speed is GNU's.

Measured on 8 processors of an AMD EPYC, with everything in memory and the output going to `/dev/null`. [All 85 rows](docs/numbers.md), and how they were measured.

## Tests

Random calls of every tool run beside the original, and output, messages, exit status and the place left in the input have to be equal. The commands that change files are also compared by whole folders, and killed at every system call to see that no data is lost. [CONTRIBUTING.md](CONTRIBUTING.md) says how to run them.

## License

[MIT](LICENSE). [THIRD-PARTY.md](THIRD-PARTY.md) lists the code of others in the finished program. [ORIGINS.md](ORIGINS.md) says who wrote bcore and what they had read.
