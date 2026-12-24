<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo/wordmark-dark.svg">
  <img src="logo/wordmark-light.svg" alt="bcore" height="56">
</picture>

`cat`, `sort`, `cp` and 35 more of the everyday core utilities, written in [Blood](https://blood-lang.org). One file of 0.7 MB answers to all the names, with the same answers as GNU coreutils 9.7 in everything compared so far.

It is young, and it includes commands that delete and overwrite files. What it can't answer as GNU does, it leaves to the original.

## How much faster

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/numbers-dark.svg">
  <img src="docs/numbers-light.svg" alt="Count the words in 201 MB: bcore 59 ms, GNU 480 ms, uutils 646 ms, toybox 668 ms, FreeBSD 826 ms, BusyBox 826 ms, sbase 5.7 s. Sort 201 MB: uutils 436 ms, bcore 502 ms, GNU 672 ms, sbase 1.5 s, BusyBox 2.6 s, toybox 3.1 s, FreeBSD 8.9 s. Sort by the second column: bcore 1.1 s, GNU 2.1 s, uutils 2.2 s, FreeBSD 17 s, sbase 38 s, toybox 60 s, BusyBox 67 s. Count repeated lines: bcore 190 ms, uutils 424 ms, GNU 609 ms, toybox 909 ms, sbase 1.1 s, FreeBSD 1.1 s, BusyBox 2.7 s. Print a small file: bcore 250 µs, sbase 277 µs, BusyBox 290 µs, toybox 354 µs, FreeBSD 747 µs, GNU 1.0 ms, uutils 1.6 ms. Pass a large file through a pipe: uutils 50 ms, FreeBSD 67 ms, BusyBox 73 ms, bcore 106 ms, GNU 145 ms, toybox 236 ms, sbase 531 ms." width="760">
</picture>

Fastest in 89 of 100 tests, tied in 6, behind in 5. It is furthest behind, up to 2.1 times, where `cat` and `tail` pass a large file on through a pipe. [All numbers](docs/numbers.md)

## Build

```sh
./build.sh ./bcore                # needs Blood 0.0.22, clang, lld and musl-dev
ln -s "$PWD/bcore" ~/bin/sort     # start it through a link with the tool's name
```

Leave the programs in `/usr/bin` where they are.

[In detail](docs/guide.md)

## License

[MIT](LICENSE). [THIRD-PARTY.md](THIRD-PARTY.md) lists the code of others in the finished program. [ORIGINS.md](ORIGINS.md) says who wrote bcore and what they had read.
