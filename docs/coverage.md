# What bcore answers itself

| Tools | Goes to the original |
|---|---|
| `cat` `head` `nl` `cut` `wc` `uniq` `tr` `od` `expr` | Only the general cases below |
| `tail` | `-f`, `-F` and what belongs to them |
| `sort` | `-o`, `-g`, `-R`; `-m` on 64 MB or more, and `-f`, `-d` or `-i` on 128 MB or more; whatever would take more than 500 MB of memory, or more than three quarters of what the system, the process or its container has left. If the container's limit is the tightest, the original gets a `-S` that fits, because it doesn't look at that one itself. Of a pipe it then gets what was read already as a file, and after it the pipe with the rest. Where the system refuses memory in the middle, it goes to the original as well |
| [`cmp`](guide.md#comparing-files) | `-l`, `-i`, skip operands, limits outside 0 to 2⁶³−1, invalid octal digits, signs, suffixes or prefixes other than a leading zero, unrecognized options, unknown message locales or unusual input block sizes (over 1 MiB or neither divides the other) |
| `cksum` | Options other than `-z` and `--zero` |
| `rmdir` | Options other than `--ignore-fail-on-non-empty` |
| `sha1sum` `sha256sum` `sha384sum` `sha512sum` `md5sum` `b2sum` `shasum` | `sha384sum` and `sha512sum` of files over 1 MB on a processor without AVX-512; `-c` unless every line is plain and matches |
| `basename` `dirname` `readlink` `base64` `seq` `sleep` `true` `false` | Only the general cases below |
| [`realpath`](guide.md#relative-paths) | Only the general cases below |
| [`date`](guide.md#dates) | Only the general cases below. `--debug` is taken, but adds no notes |
| [`df`](guide.md#file-system-space) | Only the general cases below |
| [`du`](guide.md#disk-usage) | Only the general cases below |
| [`stat`](guide.md#file-status) | Only the general cases below |
| [`ls`](guide.md#directory-system-and-identity) | Only the general cases below |
| `pwd` `uname` `id` `nproc` `printenv` | Only the general cases below |
| [`echo` `printf` `test` `[`](guide.md#printing-and-testing) | Only the general cases below |
| [`which`](guide.md#finding-commands) | Only the general cases below |
| [`xargs`](guide.md#batching-arguments) | Only the general cases below |
| `env` `timeout` `nice` | Only the general cases below |
| `touch` `mktemp` `tee` `ln` | most options besides `touch -c`, `mktemp -d`, `tee -a` and `ln -sfn` |
| [`chmod` `chown` `mkdir`](guide.md#modes-and-owners) | Only the general cases below |
| [`cp` `mv` `rm`](guide.md#copying-moving-and-removing) | Only the general cases below |

**Texts.** Messages are in English, in the words of GNU 9.7, and `--help` is a short text of bcore's own. Texts are in the order of their bytes in every locale, as in `C` and `C.UTF-8`. Of the locale only its character set counts: whether its name ends in `UTF-8`.

**Preloading.** bcore is a static program, so `LD_PRELOAD` has no effect on it, and neither has a tool such as `fakeroot` that depends on it.

## Known differences

When standard input is a pipe that doesn't block, and it pauses, `tail` and `shasum` report an error. The originals take the pause for the end, and `shasum` then prints the checksum of only a part without a word.

The originals write whole pieces of 4096 bytes, bcore also other lengths. Nobody sees that in an ordinary pipe, nor in one that keeps packets apart from the start. But if another program turns a pipe into one of those (`O_DIRECT`) in the middle of the output, less than one packet can get lost.
