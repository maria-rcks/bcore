# bcore in detail

`cat`, `sort`, `cp` and 114 more everyday utilities, written in [Blood](https://blood-lang.org). One static file answers to all of the names. The tests compare it with GNU coreutils 9.7, GNU diffutils 3.10 for `cmp`, GNU findutils 4.10.0 for `xargs`, and Debian 13's own `which`, `rev` and `hostname`.

## How much faster

Fastest in 89 of 102 tests, tied in 9, behind in 4. It is furthest behind, up to 2.5 times, where `cat` and `tail` pass a large file on through a pipe. uutils is faster there because it lends the file's own pages, so that a reader sees changes made after `cat` has finished. With bcore it doesn't. All files were in memory, so a disk adds its own time to every program.

[All tests](numbers.md)

## What to know first

bcore replaces the programs it is named after and never starts them. It works where there are none. It is young, and it includes commands that delete and overwrite files.

[What it answers, and where it differs](coverage.md)

## Build and use

It runs on Linux on x86-64. It needs [Blood](https://blood-lang.org) 0.0.30, clang, lld and musl. The numbers above are from a build with Debian 13's clang 19:

    sudo apt install clang lld musl-dev
    ./build.sh ./bcore

Then put links to it in a folder that comes before `/usr/bin` in your `PATH`, such as `~/bin`:

    mkdir -p ~/bin && cp bcore ~/bin/
    for t in cat head sort cp; do ln -s bcore ~/bin/$t; done

The programs in `/usr/bin` can stay or go. bcore doesn't use them.

This build needs a processor with AVX2. `./build.sh ./bcore x86-64` makes one for every 64-bit processor. It gives the same answers, and is slower on large inputs.

## Relative paths

`realpath --relative-to=src src tests/file` prints `.` and `../tests/file` when `src` and `tests` are sibling directories. The default physical mode (`-P`) follows symbolic links in both the base and the operands before comparing path components. The last of `-L`, `-s` and `-P` selects the mode, so both `-LP` and `-sP` restore physical resolution. Use `-z` to separate names with NUL bytes.

`realpath --relative-base=src src src/file src-old` prints `.`, `file` and the absolute path to the sibling directory `src-old`. With both options, `--relative-to` sets the starting directory. Only paths inside `--relative-base` get relative names. If the starting directory resolves outside the base, every result is absolute.

By default, the final component may be missing. With `-e`, both reference paths must be existing directories and each operand must exist. With `-q` (`--quiet`), bcore skips empty operands and those that fail because of missing required components, a file used as a directory or a symbolic link loop. It prints the remaining paths in order and exits with status 1 if it skipped any. For example, if `src/file` is a regular file, `realpath -q --relative-to=. src/file/child src/new` prints `src/new` even if `new` is missing. An invalid reference path still produces a diagnostic.

Use `-m` (`--canonicalize-missing`) for paths that a build will create. For example, `realpath -m --relative-to=build/obj build/gen/../bin/app` prints `../bin/app` even before `build` exists. This also works with `--relative-base`. Existing symbolic links are still followed.

Use `realpath -L` (`--logical`) to simplify `..` in the input before following symbolic links. If `src/link` points to an existing directory `../other/lib`, `realpath -L --relative-to=. src/link/../new src/link/new` prints `src/new` and `other/lib/new` even when both final names are missing. This order also applies to the reference paths. Use `-mL` to allow missing parents too.

Use `realpath -Le` to require every component to exist, including directories removed by `..`. In the same example, `realpath -Le --relative-to=. src/link/..` prints `src` if the link points to an existing directory. A missing directory in `missing/../src` is an error.

Use `realpath -s` (`--no-symlinks` or `--strip`) to keep symbolic links in the path. If `src/link` points to a directory, `realpath -s src/link/../new` prints the absolute path to `src/new`, even if `new` does not exist. A trailing slash on an existing regular file is an error.

With `-s`, a missing parent can be part of the result. For example, `realpath -s --relative-to=. missing/dir/` prints `missing/dir` even if `missing` does not exist. A final `.` or a `..` step requires the preceding directory to exist, so `missing/dir/.` and `missing/dir/..` fail in this example. These checks also apply to reference paths.

Use `realpath -se` to require every component to exist while keeping link names. A final link must have an existing target. With `--relative-to` or `--relative-base`, each reference must point to a directory. For example, `realpath -se --relative-to=src src/link` prints `link` if its target exists.

Use `realpath -ms` (`--canonicalize-missing --no-symlinks`) to simplify paths without following links. For example, `realpath -ms src/link/../file` prints the absolute path to `src/file` even if `src/link` points outside `src`. The same rule applies to both reference paths, so `realpath -ms --relative-base=src --relative-to=src/link src/file` prints `../file`.

## File system space

`df` lists mounted file systems in KiB. Use `df -h` for human-readable sizes. Separate tmpfs devices get separate rows even if their labels match. When several paths share the same device, source and file system type, the shortest path represents the device. Ties go to the first path in mount order. The list skips virtual control file systems and mounts with no capacity.

`df .` shows the file system containing the working directory. `df -h . /tmp` shows human-readable sizes for both paths. Use `-k` for the default KiB units. Each explicit path gets a row, even when two paths share a mount. A missing path sets status 1 and leaves the other rows in the report.

The device label and mount point come from `/proc/self/mountinfo`. Where the kernel supplies no mount ID, bcore uses the longest enclosing mount point on the same device after resolving symbolic links. Used space excludes all free blocks. Available space also excludes blocks reserved for privileged users. The percentage is used space divided by used plus available space, rounded up.

Native listings cover ext2, ext3, ext4, xfs, overlay, tmpfs and devtmpfs. They also recognize common kernel mounts such as proc, sysfs, devpts and cgroups. An explicit path can still work on another file system.

## Disk usage

`du -s tree` reports the space allocated to `tree` and its contents in KiB. `du -sh tree` uses human-readable units. By default, each subdirectory gets a line before its parent. With no operands, `du` starts at `.`. Use `-k` for KiB and `-0` (`--null`) to end records with NUL.

`du -hd1 tree` lists the immediate subdirectories in human-readable units, then the total for `tree`. Use `-d 1` or `--max-depth=1` for the same list in KiB. Depth starts at zero for each operand. Deeper files still count toward every parent, and read errors still appear. If you give several depths, the last one sets the limit.

`-d0` gives the same totals as `-s` (`--summarize`). Combining them produces a warning. Combining `-s` with a nonzero depth or giving an invalid depth exits with status 1.

The totals include directories themselves. Each file's allocated blocks count once across hard links and overlapping operands. Holes in sparse files use no blocks. The walk counts symbolic links themselves and does not descend through them. As with other Linux paths, a trailing slash on an operand asks the kernel to resolve a directory. A missing path sets status 1 and later operands are still checked.

## File status

`stat sample.txt` shows the file's metadata. Use `stat -c '%s' sample.txt` for its size in bytes or `stat -c '%A %U:%G %n' FILE...` for permissions, owner, group and name. A link reports its own metadata unless you use `-L` or `--dereference`. The operand `-` inspects standard input without reading it. A failed lookup sets exit status 1 and the remaining operands are still processed.

`-t` or `--terse` prints one compact report. `-c` or `--format` appends a newline for each file and leaves backslashes alone. `--printf` omits the automatic newline and recognizes `\n`, `\r`, `\t`, `\\` and a single `\0`.

| Fields | Meaning |
|---|---|
| `%n` `%N` `%F` | Name, shell-quoted name with link target, file type |
| `%s` `%b` `%B` `%o` | Size, allocated blocks, bytes per block, preferred I/O size |
| `%a` `%A` `%f` `%h` `%i` | Octal permissions, symbolic mode, raw hexadecimal mode, link count, inode |
| `%u` `%U` `%g` `%G` | User ID, local user name, group ID, local group name |
| `%d` `%D` `%Hd` `%Ld` | Device number in decimal and hex, then decimal major and minor |
| `%r` `%R` `%Hr` `%Lr` `%t` `%T` | Special device number in decimal and hex, its decimal major and minor, then hexadecimal major and minor |
| `%w` `%x` `%y` `%z` | Birth, access, modification and status change times. Uppercase gives whole seconds since the epoch |
| `%%` | Literal percent sign |

Widths up to 256 and left alignment with `-` work except on `%N` and times. Numeric fields also accept zero padding, as in `%04a`. Use `%#a` for an octal prefix.

## Comparing files

`cmp FILE1 FILE2` compares bytes and reports the first difference with its byte and line numbers. When one input ends first, the diagnostic goes to standard error. Use `-` for standard input or omit the second file. Add `-b` to show the two differing bytes or `-n LIMIT` to compare at most that many bytes. A leading zero selects octal, so `-n 010` compares at most eight bytes. If you give several limits, the smallest applies.

`cmp -s sample.txt sample_copy.txt` returns 0 for equal files, 1 for different files and 2 for trouble. `-s`, `--quiet` and `--silent` suppress difference reports and file opening errors. Read errors still produce a message. Check the exit status to distinguish missing files from different contents.

## Directory, system and identity

`ls` has all options of GNU 9.7. It sorts by name, time (`-t`), size (`-S`), extension (`-X`), version (`-v`) or name width, forwards and backwards, lists trees with `-R`, and follows links with `-L` and `-H`. A plain listing to a pipe looks at no file at all.

Long listings show modes with a `+` for access lists, owners from the local account files, sizes in the units you choose, and times in the zone that `TZ` or `/etc/localtime` names. `--time-style` and `TIME_STYLE` take formats as in `date`. Colors follow `LS_COLORS`, or the built-in set on a terminal that knows them. Names are quoted as GNU does it on a terminal, or as `-Q`, `-b`, `-N`, `--quoting-style` or `QUOTING_STYLE` say. A missing operand gives status 2, an entry that can't be looked at status 1, and the rest is still listed.

`-Z` prints `?`, as GNU does on a kernel without SELinux.

The external `pwd` prints the physical path by default. `pwd -L` preserves the spelling in `PWD` only if it is absolute, contains no `.` or `..` components and names the current directory. The last of `-L` and `-P` wins. Setting `POSIXLY_CORRECT` makes `-L` the default.

`uname` prints the running kernel's name. `uname -a` prints the known fields in GNU order. On Linux x86-64, `-p` and `-i` print `unknown` when selected separately, so `-a` leaves them out.

`id` reports process credentials or looks up the users named on the command line. Use `-u`, `-g` or `-G` to select the user, primary group or all groups. Add `-n` for names, `-r` for real IDs or `-z` for NUL separators. Numeric process queries work without account files. Names and user operands use local passwd and group records. A missing user sets status 1 and the command continues with the next name.

## Finding commands

`which sh git` prints the first executable regular file found on `PATH` for each name. It follows symlinks and prints the path as found. A name containing a slash is checked directly. Use `-a` to print every match in search order, including repeated directories, `-s` to check silently, or `--` before a name starting with a dash.

The exit status is 0 when every name was found and 1 when any name was missing or none were supplied. Missing names produce no diagnostic. Like Debian's `which`, bcore reports invalid options including `--help` and `--version` with status 2. It does not look up aliases, shell functions or builtins.

An unset `PATH` uses `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`. An empty string searches no directories. Empty entries within a path stand for `.` and a single trailing colon adds `.` too.

## Batching arguments

`printf 'one\ntwo\n' | xargs -n 1 echo item` runs `echo item one` followed by `echo item two`. The default command is `echo`, found on `PATH`. The commands get `/dev/null` as standard input, or the terminal with `-o`. Quotes group words, and a backslash outside quotes protects the next byte.

`xargs` has all options of GNU findutils 4.10. Use `find . -type f -print0 | xargs -0r COMMAND` for file names: with `-0` only NUL separates items, and `-d` takes any other byte, as a character or as an escape such as `'\n'`, `'\054'` or `'\x2c'`. `-I {}` puts each input line in the place of every `{}`. `-n`, `-L` and `-s` limit a batch by items, by lines and by bytes; without them a command takes up to 128 KiB.

`-P 4` runs four commands at a time and `-P 0` as many as there are batches. `--process-slot-var` tells each its place. The number can't be changed by signals while it runs.

An input error such as an unmatched quote can leave complete arguments to run. A command that exits 1 through 254 sets the final status to 123 and later batches still run. Exit 255 stops the run with 124, a signal with 125, a command that cannot start with 126 and a missing command with 127.

When reading from a regular file, `xargs` can read ahead of the current argument. If a malformed or oversized argument ends the run with status 123, those buffered bytes stay consumed. If every child succeeded, the file position returns to the first unread byte after the error.

## Processors and environment

`nproc` counts CPUs in the calling process's affinity mask. As in GNU 9.7, `OMP_NUM_THREADS` can set the count and `OMP_THREAD_LIMIT` can cap it. `nproc --all` ignores both variables and affinity when the kernel lists the installed CPUs. It reads the possible CPU list in sysfs, then tries the numbered CPU lines in `/proc/stat`, then affinity. With either count, `--ignore=N` subtracts N and leaves at least one.

`printenv` prints the environment in its original order. With names, it prints only the values, in argument order. An empty value prints an empty line. A missing name prints nothing and sets the exit status to 1, even if later names are found. Put `-0` or `--null` before the first name for NUL separators. An invalid option exits with status 2. After `--` or the first name, even a word starting with `-` is a name.

Both tools have a short `--help` text.

## Modes and owners

`chmod`, `chown` and `mkdir` have all options of GNU 9.7. `chmod` takes numbers and letters, `-w` and the like in place of a mode, `--reference`, and `-R` with `-H`, `-L` or `-P`. `chown` takes names and numbers, `OWNER:` for the login group and `--from`. Names come from `/etc/passwd` and `/etc/group`; accounts that only another service knows have to be given as numbers.

A walk with `-R` goes through open folders. It never follows a link that it wasn't told to follow, even if somebody swaps a folder for a link while it runs, and a folder that two paths lead to isn't walked in a circle.

`mkdir -m` never gives a folder more rights than asked for, not even for a moment.

## Printing and testing

`echo`, `printf`, `test` and `[` are here for programs that start them by name, such as `xargs echo` or `find -exec test`. A shell uses its own.

`echo` takes `-n`, `-e` and `-E`. `printf` has all conversions of GNU 9.7, with `%b`, `%q`, `%2$s`, `*` and `'A`, and calculates fractions with 80 bits. `test` has all its operators, whole numbers of any length and `-l TEXT` for a length. `test --help` is just a word that isn't empty, as POSIX has it; `[ --help` explains.

## Dates

`date` has all options of GNU 9.7. `-d` reads dates in words and digits, alone or together: `2024-02-29 12:30`, `29 feb 2024 1:30pm`, `2024-02-29T12:30:00+02:00`, `@1700000000.5`, `next friday`, `3 days ago`, `tomorrow 9:00 UTC`, `TZ="Asia/Tokyo" 9:00`. `-f` reads one from each line of a file. `-s`, or a plain `MMDDhhmm[[CC]YY][.ss]`, sets the clock, which takes the right to.

Zones come from the files in `/usr/share/zoneinfo`, or `TZDIR`, or are spelled out in `TZ` as in `EST5EDT,M3.2.0,M11.1.0`. Without such files only the spelled out ones and `/etc/localtime` work, and other names count as UTC.

bcore and GNU disagree about the hour in a few cases: where a relative date lands in the hour that clocks skip in spring, and in years past 5,000,000.

## Copying, moving and removing

`cp`, `mv` and `rm` have all options of GNU 9.7. `cp -a`, `cp -r` and moves to another disk keep hard links between the files they copy, holes in sparse files, times to the nanosecond, owners, extended attributes and access lists, as far as the options ask for them and the disk can hold them.

Both sides of a copy are walked through open folders, so a name that somebody swaps for a link meanwhile leads nowhere else. A file that was replaced between being looked at and being opened is reported and skipped. New files and folders are closed to others until they have their owner. `mv` removes a source from another disk only once all of the operand has been copied, and then only the files that it copied itself: what somebody put beside them in the meantime stays, and `mv` says that the folder isn't empty.

Trees may be about 17,000 levels deep. Deeper folders are reported and left alone, with status 1.

In a few places bcore is more careful than GNU 9.7, and so differs:

| Call | GNU | bcore |
|---|---|---|
| `cp -rL link folder`, where `link` leads to `folder` | nests copies until no path is long enough | stops at the first one and says so |
| `cp -r folder ''`, and some other options with an empty target | copies into the current folder | an error |
| `cp --remove-destination a link/a`, where both are the same file | removes it and can't find it any more | says that both are the same file |
| `mv -b --update=none a new` | moves the file, then complains about the options | only complains |
| `cp -b file link`, where the link leads to the file | renames the file and can't find it any more | says that both are the same file |
| `mv` to a disk that can't take an extended attribute, for want of room or after an error | leaves it out, says so and removes the source | keeps the source |
| `mv -b` when the move fails after the backup | can leave the old file under the backup's name | puts it back |

`--context` and `-Z` need a kernel with SELinux and are ignored like in GNU without one.

## Installing files

`install` has all options of GNU 9.7. `install -m 644 file dir` copies a file and sets its mode, whatever the umask. `-D` makes the folders above the target, `-d` makes folders, `-t` names the folder first, and `-C` leaves a file alone that already has the same content, mode and owner. `-o` and `-g` take names from the local account files, or numbers.

A copy is readable for its owner alone until it has its mode. If it can't be finished, `install` says so and ends with status 1. `-s` runs `strip`, or what `--strip-program` names, and removes the copy if that fails.

## Sizes and pieces

`truncate -s 10M file` sets a size. `+N` and `-N` change it, `<N` and `>N` limit it, and `/N` and `%N` round it down and up. `-r other` takes the size of another file.

`split` cuts by lines (`-l`), bytes (`-b`), bytes without cutting lines (`-C`) or into a number of pieces (`-n 4`, `-n l/4`, `-n r/4`). `--filter` hands each piece to a shell command. A piece that can't be written ends the call with an error that names it.

## Lines side by side and in another order

`paste`, `comm` and `join` put files next to each other. `tac` prints the last line first, `rev` turns every line around, and `shuf` mixes lines. `shuf --random-source=FILE` gives the same order as GNU's for the same bytes. `fold`, `expand` and `unexpand` take care of widths and tabs.

## The machine's name

`hostname` prints or sets the name, and `-f`, `-d`, `-a`, `-i`, `-I` and `-A` tell the full name, the domain, other names and addresses. It answers to `domainname`, `nisdomainname`, `ypdomainname` and `dnsdomainname` as well. Names are looked up in `/etc/hosts` and then by DNS. Where no name server can be reached at all, it says so at once.

## Blocks, terminals and colors

`dd` has all operands of GNU 9.7, `status=progress` and the report on USR1 among them. `stty` shows and sets how a terminal behaves, and `dircolors` prints the command that sets `LS_COLORS`. `chcon` and `runcon` need a kernel with SELinux and say so without one. `stdbuf` changes how a command buffers its output, but only for programs that aren't static: see [what bcore answers](coverage.md).

## Pages, paragraphs and an index

`csplit` cuts a file at lines that a pattern finds, `fmt` fills the lines of paragraphs, `pr` makes pages with headers or columns, and `ptx` an index of all words in their context. Each has every option of GNU 9.7.

`shred` writes over a file with the same passes as GNU's, and with `-u` gives it shorter and shorter names before it removes it. That only helps on disks and file systems that write new data in the place of the old.

## Bytes and tables

`xxd` prints a file as numbers and letters, in the forms of the `xxd` that comes with vim, and `xxd -r` turns that back into bytes. `column` puts lines side by side, and `column -t` makes a table of them; it can name, hide, order, cut and wrap columns, draw a tree and print JSON.

## Folders at a glance, and what a file is

`tree` draws what is in a folder and below it. `-L 2` stops after two levels, `-a` shows hidden files, `-I 'node_modules|dist'` leaves names out, `--gitignore` leaves out what git ignores, and `-J` prints JSON. `file` tells what kind of data is in a file, whatever its name says; `-b` leaves the name out and `--mime-type` gives the type as browsers want it. See [what bcore answers](coverage.md) for the kinds it knows.

## Zip archives

`zip -r site.zip site` packs a folder, `zip -u` adds what is new or newer, `-d` takes files out, `-x '*.log'` leaves some out, and `zip -qr - site` writes to a pipe. `unzip site.zip -d there` unpacks, `-l` lists, `-t` checks, `-p` prints a file, and `-o` or `-n` says what happens to files that exist. Give each archive you don't trust a new folder: a link that an earlier one left is followed. `zipinfo` lists like `ls -l`, and `funzip` unpacks the first file of a pipe. Passwords use the old cipher of zip, which is easy to break.

## Packed files

`xz FILE` packs a file into `FILE.xz` and takes it away, `xz -d` or `unxz` brings it back, `-k` keeps both, `xzcat` prints it, and `xz -l` lists the sizes. It is a program of its own: `build.sh` makes it beside `bcore`, and `unxz` and `xzcat` are links to it. `zgrep`, `zcmp`, `zdiff`, `zless` and `zmore` work on files that gzip packed as if they weren't.

## The system

`dmesg -T` shows the messages of the kernel with the time of day, `-l err,warn` only the bad ones, `-w` waits for more. `sysctl kernel.hostname` shows a setting, `sysctl -w NAME=VALUE` changes it, `-p FILE` takes them from a file. `mountpoint DIR` tells whether something is mounted there, `namei -l PATH` shows who may pass on the way to a file, `whereis NAME` finds a program and its manual, `run-parts DIR` runs all programs in a folder, and `script` keeps what happens on a terminal.

`lslocks` shows who holds a lock on which file, and with `-o +BLOCKER` who keeps others waiting. `fallocate -l 1G FILE` gives a file its room at once, `-d` turns its zeros into holes. `mkswap -F -s 2G FILE` makes a swap file, `swapon FILE` uses it, `swapon` alone shows what is in use, and `swapoff FILE` ends that.

`strings FILE` shows the texts in a program or any other file, `-n 8` only longer ones, and `-t x` where they are.

## Calculating

`echo 'scale=20; 1/7' | bc` calculates with as many digits as you like. `bc -l` also has sines, logarithms and so on: `4*a(1)` is pi, `e(1)` is e. `obase=16; 255` prints in another base, `ibase=16; FF` reads one. `define f(n) { if (n < 2) return 1; return n * f(n-1) }` makes a function.

## Options for shell scripts

`getopt` takes the options of a script apart and quotes them for the shell, with all options of util-linux's.

## Other rights, other namespaces, other limits

`unshare` runs a program in new namespaces: `unshare -rn CMD` without a network, `unshare -rpf --mount-proc CMD` where it sees only its own processes. `nsenter -t PID -a CMD` goes into those of a process that is there already. `setpriv` takes rights away: `setpriv --reuid=www --regid=www --init-groups --no-new-privs CMD`. If one of their steps fails, the program doesn't start.

`prlimit` shows how much a process may use, and changes it: `prlimit -n` for this shell's files, `prlimit --pid PID --nofile=1024:4096`, or `prlimit --cpu=10 CMD`. `lscpu` tells what the processors are; `-e` has a line for each, `-C` lists the caches and `-J` prints JSON.

## One screen at a time

`less` shows a text forwards and backwards, and `more` forwards. `less -S` cuts long lines, `-N` numbers them, `-R` lets colors through, `-F` just prints what fits on one screen, and `-i` finds small and large letters. `/` and `?` search, `&` shows only the lines with a match, `F` waits for what is added to the file, and `h` lists all keys. Options you always want go into the variable `LESS`, or `MORE`.

They take keys from the terminal while the text comes from a pipe, and give the terminal back as it was even when they are killed. They start no other program, see [what bcore answers](coverage.md).

## Known differences

An independent check found these, and they aren't fixed yet.

- `sort` from a pipe can be killed where GNU just finishes: in a container that has little more memory than GNU needs itself, with a line of several MB. Seen with a line of 12 MB and limits of 40 and 48 MB.
- Where memory is refused, `nl`, `cut` and `uniq` can stop after a part of their output, and `rm -r` before it is done. They say so.

## Tests

Random calls of every tool run beside the original, and output, messages, exit status and the place left in the input have to be equal. The commands that change files are also compared by whole folders, and killed at every system call to see that no data is lost. [CONTRIBUTING.md](../CONTRIBUTING.md) says how to run them.
