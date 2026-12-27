# bcore in detail

`cat`, `sort`, `cp` and 47 more everyday utilities, written in [Blood](https://blood-lang.org). One static file under 1 MB answers to all of the names. The tests compare it with GNU coreutils 9.7 and, for `cmp`, GNU diffutils 3.10.

## How much faster

Fastest in 89 of 102 tests, tied in 9, behind in 4. It is furthest behind, up to 2.5 times, where `cat` and `tail` pass a large file on through a pipe. uutils is faster there because it lends the file's own pages, so that a reader sees changes made after `cat` has finished. With bcore it doesn't. All files were in memory, so a disk adds its own time to every program.

[All tests](numbers.md)

## What to know first

What bcore can't answer as GNU does it doesn't try: it starts the original in `/usr/bin` with the same words. So it works beside coreutils and doesn't replace it. It is young, and it includes commands that delete and overwrite files.

[What it answers itself, and what goes to the original](coverage.md)

## Build and use

It runs on Linux on x86-64. It needs [Blood](https://blood-lang.org) 0.0.22 or 0.0.23, clang, lld and musl. The numbers above are from a build with Debian 13's clang 19:

    sudo apt install clang lld musl-dev
    ./build.sh ./bcore

The package pins Blood 0.0.22. To use a local 0.0.23 compiler, run `BLOOD_TOOLCHAIN=local ./build.sh ./bcore`.

Then put links to it in a folder that comes before `/usr/bin` in your `PATH`, such as `~/bin`:

    mkdir -p ~/bin && cp bcore ~/bin/
    for t in cat head sort cp; do ln -s bcore ~/bin/$t; done

Leave the programs in `/usr/bin` where they are, because bcore needs them. Where there is no original, such a call ends with a message and the status 127. With `BLOOD_TOOLS_OFF=1` in the environment, every call goes to the original.

If your coreutils isn't 9.7, a few answers can differ between what bcore does itself and what it hands over. On a processor without AVX2 the original does everything.

## Comparing files

`cmp FILE1 FILE2` compares bytes and reports the first difference with its byte and line numbers. When one input ends first, the diagnostic goes to standard error. Use `-` for standard input or omit the second file. Add `-b` to show the two differing bytes or `-n LIMIT` to compare at most that many bytes.

`cmp -s sample.txt sample_copy.txt` returns 0 for equal files, 1 for different files and 2 for trouble. `-s`, `--quiet` and `--silent` suppress difference reports and file opening errors. Read errors still produce a message. Check the exit status to distinguish missing files from different contents.

## Directory, system and identity

`ls` lists the current directory or the paths you give it. A pipe gets literal names, one per line. A terminal gets columns and shell quoting. Use `-1` for a single column, `-a` for hidden entries including `.` and `..`, `-A` to leave out those two, `-r` for reverse order or `-d` to list directories themselves.

`ls -la` includes modes, link counts, local owner and group names, byte sizes, modification times and symlink targets. Use `-n` for numeric IDs or `-h` for scaled sizes. A symlink operand pointing to a directory normally lists its contents. With `-l` or `-d` it lists the link itself unless a trailing slash asks for the directory. A missing operand gives status 2, and the other paths are still listed.

The external `pwd` prints the physical path by default. `pwd -L` preserves the spelling in `PWD` only if it is absolute, contains no `.` or `..` components and names the current directory. The last of `-L` and `-P` wins. Setting `POSIXLY_CORRECT` makes `-L` the default.

`uname` prints the running kernel's name. `uname -a` prints the known fields in GNU order. On Linux x86-64, `-p` and `-i` print `unknown` when selected separately, so `-a` leaves them out.

`id` reports process credentials or looks up the users named on the command line. Use `-u`, `-g` or `-G` to select the user, primary group or all groups. Add `-n` for names, `-r` for real IDs or `-z` for NUL separators. Numeric process queries work without account files. Names and user operands use local passwd and group records. A missing user sets status 1 and the command continues with the next name.

## Processors and environment

`nproc` counts CPUs in the calling process's affinity mask. As in GNU 9.7, `OMP_NUM_THREADS` can set the count and `OMP_THREAD_LIMIT` can cap it. `nproc --all` ignores both variables and affinity when the kernel lists the installed CPUs. It reads the possible CPU list in sysfs, then tries the numbered CPU lines in `/proc/stat`, then affinity. With either count, `--ignore=N` subtracts N and leaves at least one.

`printenv` prints the environment in its original order. With names, it prints only the values, in argument order. An empty value prints an empty line. A missing name prints nothing and sets the exit status to 1, even if later names are found. Put `-0` or `--null` before the first name for NUL separators.

Both tools have short `--help` text when there is no original, including in a standalone bos image.

## Numeric ownership changes

`chown UID FILE...`, `chown UID:GID FILE...` and `chown :GID FILE...` work on regular files. Use `--` before the IDs if a filename starts with a dash. A leading `+` on either ID forces decimal interpretation. For example, `chown +1000:+100 report` sets both IDs. Without `+`, GNU checks account names first. bcore hands over ambiguous decimal names and lookups that need other account services.

bcore checks the whole argument list and opens the files without following links. It uses Linux `fchownat` with `AT_EMPTY_PATH` on each checked descriptor, even when the IDs already match. That can clear set-user-ID and set-group-ID bits. A missing file or a failed ownership change produces a diagnostic and exit status 1. Other ordinary files are still processed in order.

Options beyond `--`, symbolic names, an implied login group (`UID:`), links in any path component, directories, special files and calls that run out of file descriptors go to the original before any changes. Without an original, `chown --help` gives a short usage message and unsupported calls exit 127. The comparison tests run as an ordinary user. Privileged ownership transfers and root-specific handling of special bits remain unverified.

## Known differences

An independent check found these, and they aren't fixed yet.

- `sort` from a pipe can be killed where GNU just finishes: in a container that has little more memory than GNU needs itself, with a line of several MB. Seen with a line of 12 MB and limits of 40 and 48 MB.
- Where memory is refused, `nl`, `cut` and `uniq` can stop after a part of their output, and `rm -r` before it is done. They say so.

## Tests

Random calls of every tool run beside the original, and output, messages, exit status and the place left in the input have to be equal. The commands that change files are also compared by whole folders, and killed at every system call to see that no data is lost. [CONTRIBUTING.md](../CONTRIBUTING.md) says how to run them.
