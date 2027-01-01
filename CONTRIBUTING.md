# Contributing

## Don't read the source of what we replace

GNU coreutils is under the GPL, and bcore is not. If you have read the source of GNU coreutils or gnulib, BusyBox, or a copy or port of them in any language, please don't write code for the same job here. Their test files count as source too. Bug reports and test cases of your own are welcome from everyone.

Good places to look are the [manual](https://www.gnu.org/software/coreutils/manual/), POSIX, man pages, and above all the programs themselves, also under `strace`. Say in your pull request what you used. [ORIGINS.md](ORIGINS.md) says how the present code came about.

## One rule for every tool

An answer has to be the original's, byte for byte: output, messages, exit status, and what is left of standard input. **bcore never starts the program it replaces.** A call that can't be answered as the original does gets an error of its own, never silence and never a wrong answer.

| File in `src/` | What it is for |
|---|---|
| `main` | picks the tool |
| `ctx` | output, messages, opening files, what counts as lost output, and the locale. |
| `opts` | command lines: `demand` for a tool that only has to know which options there are, `demand_part` and `refuse` where values can be wrong, too |
| `quote` | names in messages |
| `reader` | whole lines from a file or pipe |
| `sort`, `sortargs`, `sortruns` | `sort` in memory, its options, and what doesn't fit into memory |
| `tail`, `follow` | the end of a file, and what is added to it later |
| `regex`, `big` | patterns for `expr`, `nl`, `csplit`, `tac` and `ptx`, and numbers of any length |
| `bc` | its numbers, its library, and its language: lines become small steps, which are run one after the other |
| `number.c` | numbers with a fraction |
| `host.c` | what `hostname` asks the C library's resolver |
| `signals.c` | how `dd` hears USR1 and an interrupt, and `csplit` what ends it |
| `factor.c`, `scale.c` | the primes of a number, and the numbers of `numfmt` |
| `pager`, `pager.c` | what `less` and `more` share: a text read as far as needed, its lines as rows, the terminal, and how signals give it back |
| `fast` | engines that work on large blocks |
| `sys` | the calls to the C library |
| `memory.c` | copying, and large blocks of memory, in place of the C library's. Blood ends a program that is refused memory, so whatever can do with less asks `sys_memory_there` first, and a large block that is refused comes out of the program's own room. `sys_memory_ahead` has large blocks filled at once, so its size has to be counted, never guessed from the beginning of the input |
| `many.c` | several threads that read a large file into new memory |
| `sum.c` | checksums: reading ahead, and the functions |
| `order.txt` | the order of functions and variables in the program: first what nearly every call runs, in 64 KB together with what it reads, then what small calls of the tools run. What isn't listed stands behind that, so new code changes nothing for the others. Only speed depends on it |
| `start.c` | runs first: sets the variables, and tries whether the processor can run the rest |

A new tool needs its name in `MAIN_NAMES` and a line of its own in `main_run`. [bos](https://github.com/maria-rcks/bos) reads those lines to make its links, so each has one name in front of ` => `. `build.sh` makes the program `xz` from the same source and puts its three names there instead.

All files share one namespace, so names of your own begin with the tool's: `head_lines`, `cut_fields`. Error texts come from `reason`, because musl's differ from glibc's.

## Testing

The tests compare with GNU coreutils **9.7**, GNU diffutils **3.10** for `cmp`, GNU findutils 4.10.0 for `xargs`, debianutils **5.23.2** for `which`, util-linux **2.41** for `rev`, `column`, `more`, `getopt`, `unshare`, `nsenter`, `setpriv`, `prlimit` and `lscpu`, `whereis`, `mountpoint`, `namei`, `script`, `dmesg`, `lslocks`, `fallocate`, `mkswap`, `swapon` and `swapoff`, binutils **2.44** for `strings`, UnZip **6.0**, Zip **3.0**, XZ Utils **5.8**, gzip **1.13**, and procps **4.0** for `sysctl`, less **668**, xxd **2024-12-07**, hostname **3.25**, tree **2.2.1** and file **5.46**. Debian 13 has those versions, so there the folder with the originals is `/usr/bin`. They need `python3`, `strace` and room in `/dev/shm`, and work only in folders they make themselves.

    ./build.sh ./bcore
    python3 test/native.py ./bcore /usr/bin                  # the calls in forms.txt: right, and answered by bcore itself
    unshare -Ur python3 test/standalone.py ./bcore          # nproc and printenv in a root with no originals
    python3 test/fuzz.py ./bcore /usr/bin --seconds 60       # random calls of the tools that read
    python3 test/df.py ./bcore                              # mount lists, duplicate devices, space counts and failures
    python3 test/du.py ./bcore                              # allocated blocks, hard links and sparse files
    python3 test/xargs.py ./bcore                           # batches, quoting, child status and stdin
    python3 test/xargs.py ./bcore /usr/bin 60               # random calls: every option, odd input, several processes
    python3 test/which.py ./bcore                           # executable lookup, option errors and no fallback
    python3 test/stat.py ./bcore                            # statx metadata, formats, links and stdin
    python3 test/cmp.py ./bcore                             # byte comparisons and stdin position
    python3 test/ls.py ./bcore                              # pipes, pseudo-terminals and directory listings without fallback
    python3 test/ls.py ./bcore /usr/bin 60                  # random calls: every option, colors, times, zones and terminals
    python3 test/info.py ./bcore                            # external pwd, uname and id with local accounts and no fallback
    python3 test/chown.py ./bcore                           # ordinary user, disposable files, ownership syscalls
    python3 test/change.py fuzz ./bcore /usr/bin 60          # random calls of the tools that change files
    python3 test/change.py archives ./bcore 60              # zip files that want to write elsewhere or are damaged; then zip and unzip against the originals
    sudo python3 test/change.py rights ./bcore 60            # every step of unshare, nsenter, setpriv, prlimit and chroot fails once; no program may start with other rights
    BCORE_FAR=/tmp python3 test/change.py fuzz ./bcore /usr/bin 60   # the same with a second disk, attributes, access lists and owners
    python3 test/change.py ask ./bcore /usr/bin 60           # rm and mv with questions; as root also other owners and a read-only disk
    python3 test/change.py crash ./bcore /usr/bin            # killed at every system call: no data may be lost
    python3 test/change.py faults ./bcore 300               # every system call fails once: what was lost must show
    python3 test/change.py guard ./bcore                     # names swapped for links, deep trees, a full disk, files added while mv works
    python3 test/live.py ./bcore /usr/bin                    # output of a slow pipe must not come later; files that change while tail follows them
    python3 test/pipes.py ./bcore /usr/bin                   # large pipes, long lines, short writes
    python3 test/limits.py ./bcore /usr/bin                  # what is said when the output takes only a part
    python3 test/engines.py ./bcore /usr/bin                 # large sorts, block edges, odd maps, names, old processors (needs qemu-user)
    python3 test/found.py ./bcore /usr/bin -v                # faults that earlier checks found, each as a small example (needs strace and four locales)
    python3 test/memory.py ./bcore /usr/bin --before OLD     # the most memory of every tool where the beginning of the input misleads. OLD is the last release
    python3 test/speed.py ./bcore /usr/bin [--big]

Run `fuzz.py` with several seeds. For a change to the commands that change files, run `change.py` as an ordinary user and as root, in a virtual machine.
