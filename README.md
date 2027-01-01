<picture>
  <source media="(prefers-color-scheme: dark)" srcset="logo/wordmark-dark.svg">
  <img src="logo/wordmark-light.svg" alt="bcore" height="56">
</picture>

`cat`, `sort`, `cp` and 119 more everyday utilities, written in [Blood](https://blood-lang.org). One file answers to all the names, with the same answers as GNU coreutils 9.7, GNU diffutils 3.10 for `cmp`, GNU findutils 4.10.0 for `xargs`, and Debian 13's own `which`, `rev`, `hostname`, `column`, `xxd` and `more` but for [a few rare cases](docs/guide.md#known-differences). `less` has the everyday part of less 668.

It never starts the programs it replaces, so it also works where there are none. It is young, and it includes commands that delete and overwrite files.

## Tools in the bos image

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/agent-tools-dark.svg">
  <img src="docs/agent-tools-light.svg" alt="bcore had the lowest median on eight calls on one VM. GNU cksum was faster on large files on another. BusyBox lacked cksum." width="760">
</picture>

On this VM, `od` prints a 960-byte file in hex in 169 µs including startup. GNU took 492 µs and BusyBox took 394 µs. The new `cksum` won on this VM but trailed GNU on large files on a second one. [All eight checks and the build](docs/numbers.md#bos-tool-calls)

## Earlier comparison across 102 workloads

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/numbers-dark.svg">
  <img src="docs/numbers-light.svg" alt="Count the words in 201 MB: bcore 26 ms, GNU 239 ms, toybox 255 ms, uutils 267 ms, FreeBSD 422 ms, BusyBox 438 ms, sbase 3.9 s. Sort 201 MB: bcore 175 ms, uutils 216 ms, GNU 321 ms, sbase 776 ms, toybox 998 ms, BusyBox 1.5 s, FreeBSD 5.2 s. Sort by the second column: bcore 439 ms, GNU 700 ms, uutils 1.6 s, FreeBSD 13 s, sbase 26 s, toybox 37 s, BusyBox 38 s. Count repeated lines: bcore 89 ms, uutils 262 ms, GNU 280 ms, FreeBSD 563 ms, toybox 658 ms, sbase 720 ms, BusyBox 1.7 s. Print a small file: bcore 97 µs, BusyBox 100 µs, sbase 103 µs, toybox 133 µs, FreeBSD 311 µs, GNU 397 µs, uutils 526 µs. Pass a large file through a pipe: uutils 23 ms, FreeBSD 36 ms, bcore 45 ms, BusyBox 48 ms, GNU 70 ms, toybox 84 ms, sbase 246 ms." width="760">
</picture>

Fastest in 89 of 102 tests, tied in 9, behind in 4. It is furthest behind, up to 2.5 times, where `cat` and `tail` pass a large file on through a pipe. [All numbers](docs/numbers.md)

## Build

```sh
./build.sh ./bcore                # makes ./xz too; needs Blood 0.0.30, clang, lld and musl-dev
ln -s "$PWD/bcore" ~/bin/sort     # start it through a link with the tool's name
```

`./build.sh ./bcore x86-64` makes one for processors without AVX2.

[In detail](docs/guide.md)

## License

[MIT](LICENSE). [THIRD-PARTY.md](THIRD-PARTY.md) lists the code of others in the finished program. [ORIGINS.md](ORIGINS.md) says who wrote bcore and what they had read.
