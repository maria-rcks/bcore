# bcore in detail

`cat`, `sort`, `cp` and 36 more of the everyday core utilities, written in [Blood](https://blood-lang.org). One static file of 0.8 MB answers to all of the names, and gives the same answers as GNU coreutils 9.7 in everything compared so far.

## How much faster

Fastest in 89 of 102 tests, tied in 9, behind in 4. It is furthest behind, up to 2.5 times, where `cat` and `tail` pass a large file on through a pipe. uutils is faster there because it lends the file's own pages, so that a reader sees changes made after `cat` has finished. With bcore it doesn't. All files were in memory, so a disk adds its own time to every program.

[All tests](numbers.md)

## What to know first

What bcore can't answer as GNU does it doesn't try: it starts the original in `/usr/bin` with the same words. So it works beside coreutils and doesn't replace it. It is young, and it includes commands that delete and overwrite files.

[What it answers itself, and what goes to the original](coverage.md)

## Build and use

It runs on Linux on x86-64. It needs [Blood](https://blood-lang.org) 0.0.22, clang, lld and musl. The numbers above are from a build with Debian 13's clang 19:

    sudo apt install clang lld musl-dev
    ./build.sh ./bcore

Then put links to it in a folder that comes before `/usr/bin` in your `PATH`, such as `~/bin`:

    mkdir -p ~/bin && cp bcore ~/bin/
    for t in cat head sort cp; do ln -s bcore ~/bin/$t; done

Leave the programs in `/usr/bin` where they are, because bcore needs them. Where there is no original, such a call ends with a message and the status 127. With `BLOOD_TOOLS_OFF=1` in the environment, every call goes to the original.

If your coreutils isn't 9.7, a few answers can differ between what bcore does itself and what it hands over. On a processor without AVX2 the original does everything.

## Known differences

An independent check found these, and they aren't fixed yet.

- `head -n -N` can print nothing and report success when another program shortens the file in the moment before it is read. GNU prints what is left.
- Under a few narrow values of `ulimit -v`, `sort` ends with "memory exhausted" and writes nothing, where GNU sorts.
- `cat big | sort` in a container with little memory can be killed where GNU finishes, seen with 200 MB of input and limits up to 200 MB.
- Where memory is refused, `nl`, `cut` and `uniq` can stop after a part of their output, and `rm -r` before it is done. They say so.

## Tests

Random calls of every tool run beside the original, and output, messages, exit status and the place left in the input have to be equal. The commands that change files are also compared by whole folders, and killed at every system call to see that no data is lost. [CONTRIBUTING.md](../CONTRIBUTING.md) says how to run them.
