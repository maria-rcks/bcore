<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo/wordmark-dark.svg">
  <img src="logo/wordmark-light.svg" alt="bcore" height="56">
</picture>

`cat`, `sort`, `cp` and 35 more of the everyday core utilities, written in [Blood](https://blood-lang.org). One file of 0.7 MB answers to all the names, with the same answers as GNU coreutils 9.7 in everything compared so far.

It is young, and it includes commands that delete and overwrite files. What it can't answer as GNU does, it leaves to the original.

## How much faster

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/numbers-dark.svg">
  <img src="docs/numbers-light.svg" alt="Count the words in 201 MB: bcore 31 ms, GNU 210 ms, uutils 234 ms, toybox 239 ms, FreeBSD 353 ms, BusyBox 406 ms, sbase 3.3 s. Sort 201 MB: bcore 174 ms, uutils 188 ms, GNU 289 ms, sbase 625 ms, toybox 774 ms, BusyBox 1.2 s, FreeBSD 4.0 s. Sort by the second column: bcore 490 ms, GNU 783 ms, uutils 2.0 s, FreeBSD 11 s, sbase 23 s, toybox 31 s, BusyBox 31 s. Count repeated lines: bcore 77 ms, GNU 223 ms, uutils 229 ms, FreeBSD 454 ms, toybox 510 ms, sbase 564 ms, BusyBox 1.4 s. Print a small file: sbase 106 µs, BusyBox 108 µs, bcore 114 µs, toybox 130 µs, FreeBSD 281 µs, GNU 363 µs, uutils 551 µs. Pass a large file through a pipe: uutils 22 ms, FreeBSD 31 ms, BusyBox 36 ms, bcore 45 ms, GNU 56 ms, toybox 58 ms, sbase 155 ms." width="760">
</picture>

Fastest in 63 of 100 tests, tied in 21, behind in 16. It is furthest behind, up to 2.4 times, where `cat`, `head` and `tail` only pass on a large file. [All numbers](docs/numbers.md)

## Build

```sh
./build.sh ./bcore                # needs Blood 0.0.22, clang, lld and musl-dev
ln -s "$PWD/bcore" ~/bin/sort     # start it through a link with the tool's name
```

Leave the programs in `/usr/bin` where they are.

[In detail](docs/guide.md)

## License

[MIT](LICENSE). [THIRD-PARTY.md](THIRD-PARTY.md) lists the code of others in the finished program. [ORIGINS.md](ORIGINS.md) says who wrote bcore and what they had read.
