# What bcore answers itself

| Tools | Goes to the original |
|---|---|
| `cat` `head` `tail` `nl` | `tail -f`, `nl -bpREGEX` |
| `cut` `wc` `uniq` `tr` | `wc -L`, `uniq -w` in UTF-8, some sets of `tr` such as `[=x=]` |
| `sort` | `-o`, `-g`, `-R`; `-m` on 64 MB or more, and `-f`, `-d` or `-i` on 128 MB or more; whatever would take more than 500 MB of memory, or more than three quarters of what the system, the process or its container has left. If the container's limit is the tightest, the original gets a `-S` that fits, because it doesn't look at that one itself. Of a pipe it then gets what was read already as a file, and after it the pipe with the rest. Where the system refuses memory in the middle, it goes to the original as well |
| `sha1sum` `sha256sum` `sha384sum` `sha512sum` `md5sum` `b2sum` `shasum` | `sha384sum` and `sha512sum` of files over 1 MB on a processor without AVX-512; `-c` unless every line is plain and matches |
| `basename` `dirname` `readlink` `realpath` `base64` `seq` | `realpath --relative-to`, `seq` with fractions or `-f`, and a long one onto an output that doesn't block |
| `file` | standard input, custom magic, unfamiliar formats or options, and the entire call if any operand needs the original. See below |
| `expr` | numbers past 64 bits; patterns with `\\|`, `\1`, `\w` and the like, repeated groups or `[.x.]`, and wrong ones; the order of texts in `en_US.UTF-8` |
| `date` | `-d` with anything but `@SECONDS`, setting the clock |
| `env` `timeout` `nice` `sleep` `true` `false` | `env -S`, negative levels of `nice` |
| `mkdir` `touch` `mktemp` `tee` `ln` `chmod` | most options besides `mkdir -p`, `touch -c`, `mktemp -d`, `tee -a` and `ln -sfn` |
| `cp` `mv` `rm` | copying folders (`cp -r`, `cp -a`), moves to another disk, `rm -ri` and `rm -I` |

The list isn't complete: errors in the command line and `--help` also go to the original, and so does the first file that can't be opened in most tools.

**The language matters.** In `C` and `C.UTF-8` all of the above holds. If only a part of the locale is another one, such as `LC_COLLATE`, or its characters aren't UTF-8, everything goes to the original. With `en_US.UTF-8`, which many systems set, `sort`, `uniq`, `date`, `shasum`, counting words or characters with `wc`, and `tr` with classes such as `[:upper:]` go to the original as well, because only the installed locale can say how they behave. In other languages everything does.

## Identifying files

`file` follows file 5.45 with its stock database. It handles `-b`, `-N`, `-h`, `-L`, `-i`, `-0`, their long forms, `-00`, `--mime-type` and `--mime-encoding`. A missing path normally gets a line on standard output and status 0. The original handles `-E`.

It recognizes directories, links to existing files, devices, sockets, named pipes, empty files, some short text, selected shell and Python scripts, JSON objects and arrays, tar and PNG headers, simple Unix gzip streams without timestamps or optional fields, and common stripped x86-64 Linux executables and libraries. It checks the PNG header checksum and the first tar header, without verifying the image or unpacking the archive. Text and JSON are limited to 65,535 bytes. Ambiguous text, damaged files and other versions or databases can give different answers.

For ordinary text it accepts up to 256 bytes of simple words and punctuation. It leaves some printable signatures to the original, including OpenSSL `Salted__`, Avro `Obj`, Netpbm `P1` through `P7`, ASCII cpio headers and ISO media types at byte offset four. It also checks line beginnings for signs of source code, troff, diffs and other structured text. This screening does not cover every format.

The whole call goes to the original before any output if a name contains bytes outside printable ASCII, an operand is unfamiliar, the answer exceeds 1 MiB, or a user magic database is set. Without the original those calls exit 127.

## Known differences

After bad input, `base64 -d` has read further ahead in standard input than the original. The error and the status are the same.

When standard input is a pipe that doesn't block, and it pauses, `tail` and `shasum` report an error. The originals take the pause for the end, and `shasum` then prints the checksum of only a part without a word.

The originals write whole pieces of 4096 bytes, bcore also other lengths. Nobody sees that in an ordinary pipe, nor in one that keeps packets apart from the start. But if another program turns a pipe into one of those (`O_DIRECT`) in the middle of the output, less than one packet can get lost.
