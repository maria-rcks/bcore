# What bcore answers itself

| Tools | Goes to the original |
|---|---|
| `cat` `head` `tail` `nl` | `tail -f`, `nl -bpREGEX` |
| `cut` `wc` `uniq` `tr` | `wc -L`, `uniq -w` in UTF-8, some sets of `tr` such as `[=x=]` |
| `sort` | `-o`, `-g`, `-R`; `-m` on 64 MB or more, and `-f`, `-d` or `-i` on 128 MB or more; whatever would take more than 500 MB of memory, or more than three quarters of what the system, the process or its container has left. If the container's limit is the tightest, the original gets a `-S` that fits, because it doesn't look at that one itself. Of a pipe it then gets what was read already as a file, and after it the pipe with the rest. Where the system refuses memory in the middle, it goes to the original as well |
| [`cmp`](guide.md#comparing-files) | `-l`, `-i`, skip operands, limits outside 0 to 2⁶³−1, invalid octal digits, signs, suffixes or prefixes other than a leading zero, unrecognized options, unknown message locales or unusual input block sizes (over 1 MiB or neither divides the other) |
| `cksum` | Options other than `-z` and `--zero` |
| `od` | Multiple format specs, `-t f` (floats), `z` suffix, `-S` (`--strings`), `--traditional` or offset operands, `-w` not a multiple of the unit size or over 4096 |
| `rmdir` | Options other than `--ignore-fail-on-non-empty` |
| `sha1sum` `sha256sum` `sha384sum` `sha512sum` `md5sum` `b2sum` `shasum` | `sha384sum` and `sha512sum` of files over 1 MB on a processor without AVX-512; `-c` unless every line is plain and matches |
| `basename` `dirname` `readlink` `base64` `seq` | `seq` with fractions or `-f`, and a long one onto an output that doesn't block |
| [`realpath`](guide.md#relative-paths) | An empty reference path. With `-L`, either relative option, or `-s` with existence checks or empty operands, bcore also hands over on resolution errors (see [quiet mode](guide.md#relative-paths) for exceptions), an unavailable working directory, output paths of 4,096 bytes or more, or over 16 MiB of buffered output |
| `expr` | numbers past 64 bits; patterns with `\\|`, `\1`, `\w` and the like, repeated groups or `[.x.]`, and wrong ones; the order of texts in `en_US.UTF-8` |
| `date` | `-d` with anything but `@SECONDS`, setting the clock |
| [`df`](guide.md#file-system-space) | Options beyond `-h`, `--human-readable`, `-k` and `--`, custom block-size variables, unknown character locales, block devices, escaped or non-ASCII mount labels, ambiguous proc mounts, unavailable mount data or unsupported space counts. With no operands, also stacked targets, conflicting sources or types for one device, over 4,096 mounts or file systems outside the [supported list](guide.md#file-system-space) |
| [`du`](guide.md#disk-usage) | Options beyond `-shk0P`, `-d N` (`--max-depth=N`), their long forms and `--`, custom block-size variables, unknown character locales, invalid depths requiring unsupported character quoting, more than 128 directory levels even with a display limit, over 262,144 tracked device and inode pairs, over 16 MiB of result text, or a traversal it cannot finish safely |
| [`stat`](guide.md#file-status) | File system and cache options, `%m`, `%C`, unlisted formats or escapes, custom quoting of `%N`, nonlocal name services for owner names, security contexts in default reports, human-readable times outside the supported year range or with `TZDIR` or an explicit `TZ` other than UTC or UTC0, kernels without `statx`, and over 16 MiB of buffered output |
| [`ls`](guide.md#directory-system-and-identity) | Options beyond `-aA1ldnrh`, their supported long forms and `--color=never` or `--color=auto` to a pipe. Custom quoting, tab stops, unknown character widths in columns or terminal widths over 1,024. Long listings with extended attributes, nonlocal account services (unless `-n`), non-ASCII owner names, custom block or time formats, or explicit time zones other than UTC or UTC0 |
| `pwd` | A working directory that the kernel cannot name, including paths over 4,096 bytes |
| `uname` | Only the general cases below |
| `id` | Lookups requiring non-file account services, unsupported account records, security contexts and process group lists over 1,024 entries |
| `nproc` | no usable kernel count or OpenMP setting |
| `printenv` | only the general cases below |
| [`which`](guide.md#finding-commands) | Only general restrictions such as an unsupported locale or a closed standard descriptor. Option errors are handled locally as in debianutils |
| [`xargs`](guide.md#batching-arguments) | Options beyond `-0rn`, `-P 1`, `-d '\0'`, their long forms and `--`, a missing process count or any value other than one, a missing delimiter or any delimiter outside the supported NUL escapes, fixed arguments filling the 128 KiB buffer, insufficient stack or environment space, or failure to prepare child file actions |
| `env` `timeout` `nice` `sleep` `true` `false` | `env -S`, negative levels of `nice` |
| `mkdir` `touch` `mktemp` `tee` `ln` `chmod` | most options besides `mkdir -p`, `touch -c`, `mktemp -d`, `tee -a` and `ln -sfn` |
| [`chown`](guide.md#numeric-ownership-changes) | Names, ambiguous numeric IDs, options beyond `--`, directories, symlinks, special files or too few descriptors for all operands |
| [`cp` `mv` `rm`](guide.md#copying-moving-and-removing) | Only the general cases below |

Command line errors, `--help` and `--version` generally go to the original. When it is absent, `chown`, `cmp`, `cp`, `df`, `du`, `id`, `ls`, `mv`, `nproc`, `printenv`, `pwd`, `rm`, `stat`, `uname` and `xargs` have built-in help. `cp`, `mv` and `rm` always answer those themselves, and `pwd`, `uname`, `id` and `printenv` also diagnose bad options. Most tools also hand over the first file they can't open.

**The language matters.** In `C` and `C.UTF-8` all of the above holds. If only a part of the locale is another one, such as `LC_COLLATE`, or its characters aren't UTF-8, everything goes to the original. With `en_US.UTF-8`, which many systems set, `sort`, `uniq`, `cmp`, `ls`, `date`, `shasum`, counting words or characters with `wc`, and `tr` with classes such as `[:upper:]` go to the original as well, because only the installed locale can say how they behave. In other languages everything does.

## Known differences

When standard input is a pipe that doesn't block, and it pauses, `tail` and `shasum` report an error. The originals take the pause for the end, and `shasum` then prints the checksum of only a part without a word.

The originals write whole pieces of 4096 bytes, bcore also other lengths. Nobody sees that in an ordinary pipe, nor in one that keeps packets apart from the start. But if another program turns a pipe into one of those (`O_DIRECT`) in the middle of the output, less than one packet can get lost.
