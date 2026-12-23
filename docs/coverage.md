# What bcore answers itself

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

## Known difference

When the real and the effective user differ, as in a setuid program, `env`, `nice` and `timeout` can start a different program than the original: they skip a folder in `PATH` that only the effective user may search.
