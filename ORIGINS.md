# Where bcore comes from

bcore does the work of GNU coreutils, whose source is under the GPL. bcore is under MIT. That is only right if none of GNU's code went into it, so this page says who wrote what and what they had read.

The original code was written by coding agents using Claude Opus 5.6. The statements below are their own.

## How it was done

An agent that had read GNU's source wrote an earlier program of this kind. It is not in this repository and is called **the first author** here. For bcore, the first author wrote pages that describe how the tools behave when they are run. Other agents wrote the program from those pages, the manual, POSIX, and what the original programs do, also under `strace`. They were told not to open the source of GNU coreutils, gnulib, BusyBox or any copy or port of them, nor the earlier program.

The first versions of the shared code came from the first author. All of them were thrown away and written again by agents who had seen neither GNU's source nor those versions. **Nothing the first author wrote is compiled into the program.** What remains of that author is listed below under "Not part of the program".

Four limits hold for all of it:

- **Training.** The same model may have met GNU's source in its training, and nobody can rule that out.
- **The pages.** They describe only what anyone can see by running the programs, but the first author knew some of it from the source first. They are not published here.
- **First versions.** The agents who wrote the tools could see the first author's versions of the shared code while they worked.
- **Joining.** The agent that joined the parts, called **the joiner** here, had read the first versions as well. It has read no GNU source.

## The tools

| Files in `src/` | What its author read besides the pages, the manual, Blood's documentation and the running programs |
|---|---|
| `head` `tail` `cat` `nl` | nothing else. `follow` is by a Claude Opus 5.6 agent, from Linux's manual page inotify(7) and what GNU tail 9.7 printed while its files were changed in some 60 ways |
| `regex`, `big` | A Claude Opus 5.6 agent used POSIX and the answers of GNU expr 9.7 to generated patterns and numbers. The way it matches is that of the pattern code that was in `expr` before |
| `cut` `wc` `uniq` `tr` | nothing else |
| `sort` | nothing else. `sortargs` and `sortruns` are by a Claude Opus 5.6 agent, from the help and messages of GNU sort 9.7, its system calls, and its answers to tens of thousands of generated calls. That `-R` hashes with MD5 was found by trying it. Which keys `--debug` warns about was read off a table of 684 keys; the author noticed that it remembered such a rule, and wrote down the table's |
| `names` (`basename`, `dirname`, `readlink`, `realpath`), `base` (`base64`), `seq` | nothing else |
| `launch` (`env`, `timeout`, `nice`, `sleep`) | nothing else. While planning `timeout -k`, the author noticed that it was assuming how GNU's code handles it. It dropped that and took the rules from experiments |
| `od`, and the present `df`, `du`, `stat`, `cmp`, `id`, `change` and `digest` | A Claude Opus 5.6 agent extended or rewrote them until no option was missing, from the help, messages, output and system calls of the programs named below, for many generated calls. The rows below are about the first versions, of which parts remain. No GNU or BusyBox source or tests were consulted. SHA-1, SHA-2 and SM3 in `sum.c` follow FIPS 180-4 and GB/T 32905. That `shasum -U` looks whether a file is text, and how, follows Perl's manual page perlfunc and its answers |
| `df` | A GPT-6.3 Astra agent used Linux mountinfo and statx, musl's statfs declarations, bernel's file system interfaces and bcore's path and formatting routines. GNU coreutils 9.7 was observed through its help, system calls, output and exit status. No GNU or BusyBox source or tests were consulted. |
| `du` | A GPT-6.3 Astra agent used bcore's directory and file routines, its size formatting and diagnostics, and observations of GNU coreutils 9.7 through its help, output and exit status. No GNU or BusyBox source or tests were consulted. |
| `xargs` | A Claude Opus 5.6 agent rewrote it from the help, output and input position of GNU findutils 4.10.0 for many generated calls. The reading of quotes and batches began with the first version, for which a GPT-6.3 Astra agent used bcore's process launcher, musl's spawn declarations and observations of GNU findutils 4.10.0 through its help, output, exit status, input position and system calls. No reference source or tests were consulted. |
| `which` | A GPT-6.3 Astra agent used bcore's file and access checks and observed the output, status and system calls of debianutils 5.23.2 on Debian. No reference source or tests were consulted. |
| `stat` | A GPT-6.3 Astra agent used bcore's mode, date and account code, bernel's file metadata interface, and the help, output and system calls of GNU stat 9.7 on Debian. No GNU or BusyBox source or tests were consulted. |
| `cmp` | A GPT-6.3 Astra agent used bcore's file, option, byte and output routines and observed GNU diffutils 3.10 through its help, output, exit status and system calls. No GNU or BusyBox source or tests were consulted. |
| `ls` | A Claude Opus 5.6 agent rewrote it from the help and output of Debian's GNU 9.7 `ls` for many generated folders, options and terminals, and from what glibc 2.41 answers about the width of each character. The first version, of which the mode and size columns remain, is by a GPT-6.3 Astra agent. That agent used bcore’s path, account, date and shell quoting code, the bos build script, bernel’s directory and terminal interfaces, and GNU 9.7 command output, help and system calls on Debian. No GNU or BusyBox source or tests were consulted. |
| `info` (`pwd`, `uname`), `id` | A GPT-6.3 Astra agent used this repository, the bos build script, bernel's system calls and the behavior of Debian's GNU 9.7 tools, including their help and system calls. It did not consult GNU or BusyBox source or tests. |
| `rights` (`chmod`, `chown`, `mkdir`) | A Claude Opus 5.6 agent used this repository, the help, message texts and system calls of Debian's GNU 9.7 programs, and comparisons of many generated calls. What reads the account files began as a GPT-6.3 Astra agent's work for the first `chown`. It did not consult GNU or BusyBox source or tests |
| `copy` (`cp`, `mv`), `remove` (`rm`), and the option errors in `opts` | A Claude Opus 5.6 agent used this repository, the help and message texts of Debian's GNU 9.7 programs, their system calls under `strace`, and comparisons of many generated calls. The parts of `cp`, `mv` and `rm` that were there before stayed or moved here. It did not consult GNU or BusyBox source or tests |
| `nproc`, `printenv` in `launch` | A GPT-6.3 Astra agent used this repository, the bos build script, bernel’s affinity and proc interfaces, and observations of Debian’s GNU 9.7 programs, including their help and system calls. It did not consult GNU or BusyBox source or tests. |
| `say` (`echo`, `printf`), `test` (`test`, `[`), `number.c` | A Claude Opus 5.6 agent used POSIX, the help and message texts of GNU 9.7 and its answers to thousands of generated calls. Reading and showing fractions is musl's work. No GNU source or tests were consulted. That a parenthesis in `test` counts the words up to the first `)` was seen in the answers, and the author also remembered it |
| `install`, `truncate`, `split`, `paste`, `comm`, `join`, `shuf`, `tac`, `fold` and `rev`, `expand` and `unexpand` in `tabs`, `hostname` in `host`, `link`, `unlink`, `mkfifo`, `mknod`, `sync` and `pathchk` in `nodes`, `tsort`, `factor`, `basenc` (with `base32`), `numfmt`, `who`, `users`, `pinky` and `logname` in `who`, `dd`, `stty`, `xxd`, `column`, `csplit`, `fmt`, `pr`, `ptx`, `shred`, `dircolors`, `chcon` and `runcon` in `context`, and `stdbuf`, `nohup`, `chroot`, `yes`, `whoami`, `groups`, `tty`, `arch`, `hostid`, `sum`, `chgrp`, `dir` and `vdir` beside older tools | A Claude Opus 5.6 agent used this repository, the help and messages of Debian 13's programs, their system calls under `strace`, and their answers to several hundred thousand generated calls. No source or tests of GNU, util-linux, BusyBox or Debian's hostname were consulted. How `shuf` turns bytes into an order was worked out from its answers to chosen bytes; keeping what is left of a random number for the next one is a known technique, which the author knew from before and also remembered of this program. The way `tsort` walks to a loop was fitted to its answers; the author noticed that it remembered such a walk. `factor.c` uses Miller and Rabin's test, Pollard's rho in Brent's form and Montgomery's products; `basenc` follows RFC 4648 and ZeroMQ's description of Z85; the records of logins follow utmp(5). The three alphabets of `dd` were read off its answers to all 256 bytes, and the entries of `dircolors` off its `-p`, whose remarks were left out. `stty` follows termios(3) and ioctl_tty(2). The manual says that `fmt` chooses its lines like Knuth and Plass; the author remembered from before what a break costs there, and also much of how `pr` goes through a page, how `ptx` divides a line and how `shred` mixes its passes. None of that was looked up, and all of it was checked against the answers. The same goes for how `xxd -r` reads a line, how `xxd -a` leaves out zeros, and for the names of the steps in which `column` makes columns narrower; the numbers of those steps were measured. `column` also follows column(1). No source of vim or util-linux was consulted |
| `getopt`, `tree` and `file` | A Claude Opus 5.6 agent wrote them from the manual pages of util-linux 2.41, tree 2.2.1 and file 5.46, the published descriptions of the file formats, and the answers of these programs on Debian 13 to generated command lines, folders and sample files. No source of them was consulted, nor file's rules. The author knew many file formats from before, and some of the words `file` uses for them; each was checked against what the program prints. It also remembered when getopt(3) tries a word with one dash as a long name, and confirmed that by random calls |
| `unshare` and `nsenter` in `spaces`, `setpriv`, `prlimit` and `lscpu` | A Claude Opus 5.6 agent wrote them from the manual pages and help texts of util-linux 2.41, the manual pages of the system calls, the system calls of the originals under `strace`, and their answers to generated calls, also on made-up machines for `lscpu --sysroot`. No source of util-linux or BusyBox was consulted. The numbers of the kernel's interface, the names of its capabilities and the names with which hypervisors answer CPUID were known to the author from before; the first two were checked against the running kernel |
| `unzip`, `zipinfo` and `funzip` in `unzip` and `ziplist`, `zip`, and `deflate.c` | A Claude Opus 5.6 agent wrote them from the manual pages and help texts of Info-ZIP's UnZip 6.0 and Zip 3.0, RFC 1951, and the answers of both programs to generated and made-up archives. No source of Info-ZIP, zlib or BusyBox was consulted. The layout of the records, the old cipher and how deflate looks for matches with chains of hashes were known to the author from before; the results were checked against Python's `zipfile` and `zlib` and both originals |
| `xz`, and `zgrep`, `zcmp`, `zdiff`, `zless`, `zmore` in `zgrep` | Blood's own package `xz` (MIT, Anomaly) packs and unpacks LZMA2. A Claude Opus 5.6 agent wrote the rest from the published description of the .xz format, the help of XZ Utils 5.8 and gzip 1.13, and their answers to generated calls. No source of them was consulted, nor the scripts of gzip |
| `whereis`, `mountpoint` and `namei` in `places`, `script`, `dmesg`, `sysctl`, and `run-parts` in `parts` | A Claude Opus 5.6 agent wrote them from the help texts of util-linux 2.41, procps 4.0 and debianutils 5.23, the kernel's description of /dev/kmsg, system calls under `strace`, and the answers of the originals to generated calls, for `script` also on pseudo-terminals. No source was consulted |
| `strings`; `lslocks` in `locks`; `fallocate`; `mkswap`, `swapon` and `swapoff` in `swap` | A Claude Opus 5.6 agent wrote them from the manual pages and help texts of binutils 2.44 and util-linux 2.41, the manual pages of the system calls, the system calls of the originals under `strace`, and their answers to generated calls, for the swap tools also on loop devices. No source was consulted. The layout of the swap header, and where file systems and partition tables have their signatures, were known to the author from before; the header was compared byte for byte, and several signatures with what mkfs writes |
| `bc` | A Claude Opus 5.6 agent wrote it from the manual page of GNU bc 1.07.1 and from about 700 inputs that it gave to Debian's. It didn't look at GNU's source or at the library that comes with it, though the manual page prints one function of that. What it knew of how such programs work in general, such as the usual series and dividing long numbers as on paper, is from its training |
| `less`, `more` and what they share in `pager` and `pager.c` | A Claude Opus 5.6 agent wrote them from the manual pages, the help, and the screens of less 668 and util-linux's `more` 2.41 on a pseudo-terminal, after the same keys. No source of either was consulted. The author knew `less` well as a program from before, its keys and its language for prompts among them; the messages and what each key does at the edges of a text were read off the screen. The texts of `--help` are its own |
| `date` | A Claude Opus 5.6 agent rewrote it from RFC 8536, the help and messages of GNU date 9.7, and its answers to several hundred thousand generated dates, zones and formats. No GNU source or tests were consulted |
| `digest` (checksums, `shasum`), and the first `date` | RFC 8536, the help text of `shasum`, and what it knew of how musl reads `TZ`. See the accident below |
| `quote` (names in messages), `change` (`mkdir`, `touch`, `mktemp`, `tee`, `ln`, `chmod`, `cp`, `mv`, `rm`) | the first versions of the shared code. The table of printable characters was made by running `ls` on every character. This author is the joiner |

**The accident.** `shasum` is a Perl script that comes with Perl. While the author of `digest` watched it with `strace`, the output showed about 30 characters of the script, a piece of its warning counter. The author didn't open the script and used none of it.

## The shared code

**`ctx`, `opts`, `reader`, `write_all` in `sys`, `truth` in `main`, and `count_words`, `copy_numbered` and `put_hundreds` in `fast`** were written from a page of names, behavior and speeds, without code. Their author also read:

- Python's `os.strerror` for the texts of errors, and Apple's manual page intro(2) for those of macOS
- the tools in this repository, to see how they call the shared code

By accident it was shown the titles of two commits from the private repository where the first versions were. They say nothing about how anything works. Once it recognized a quirk of the originals, from memory and not from a test, and left it out for that reason.

**The rest of `sys`, `fast` and `main`, and all of `start.c`** were written by another agent from a page of the same kind, which the joiner wrote. That agent opened neither the source of any version of these tools nor that of glibc or musl. It read this repository, Blood's documentation and parts of Blood's standard library (MIT), and it followed:

| Piece | What it follows |
|---|---|
| The calls in `sys`, `fill`, `file_info` and the like | the page, and Blood's library for how it reads into spare room and where the fields of `struct stat` are |
| `copy_span`, `copy_plain`, `copy_columns`, `ByteMap`, `split_lines` | its own design |
| `sort_text` | Sinha, Zobel and Ring, *Cache-efficient string sorting using copying*, ACM Journal of Experimental Algorithmics 11 (2007), and Bingmann and Sanders, *Parallel String Sample Sort*, ESA 2013 |
| `sort_by_pre` | Knuth, *The Art of Computer Programming* 3, Algorithm 5.2.5R, with counted places instead of linked lists |
| `start.c` | the x86-64 psABI, and Linux's numbers for system calls |

It knew the papers, Knuth, the psABI and the processor manuals from before and didn't open them for this.

**What the joiner added or changed** after reading all of the above: how `ctx` words lost output, `write_on` in `sys`, the checks of the language and the lookup of names in `main`, the mark by which it knows itself in `start.c`, after reading how bproc (MIT, by the same owner) does it in its `start.c` and `main`, the copy from file to file in `cat`, the inner loop of `copy_numbered` in `fast`, reading plain text in `wc`, steps in `seq`, the reason `nl` gives for lost output, how `sort` finds its keys when it merges and which files it keeps, and small changes elsewhere. All of `memory.c` is its own as well: copying in overlapping blocks is a common technique, and it follows no particular source.

**`pass.c`, `sum.c`, `many.c`, the present start in `start.c`, and the other changes for speed of 24 December 2026** are by one more agent, whose job was speed. It read this repository and none of the other programs' source. It ran them and watched them with `strace`.

| Piece | What it follows |
|---|---|
| `pass.c`, `many.c`, and reading ahead in `sum.c` | Linux's manual pages and its documentation of control groups, and measurements |
| MD5 in `sum.c` | RFC 1321. That the two halves of its second function can be added one after the other is a known trick, which it knew from before |
| SHA-512 in `sum.c` | FIPS 180-4. The constants were computed and compared. Working out the schedules of two blocks side by side is a published technique, which it knew from before. Dividing a round between integer and vector units came out of measurements |
| trying instructions in `start.c`, `order.txt` | measurements, and traces of the program itself |

**`expr`** is by the same agent. It worked out every rule by running Debian's `expr`, and read the manual besides. It looked at none of the other programs' source, nor at the pattern code of this owner's other projects. That the longest match can be found with a table of steps and places is common knowledge.

BLAKE2b in `sum.c` follows RFC 7693 and is by the same agent.

The POSIX `cksum` code in `sum.c` uses carry-less multiplication. Its constants came from polynomial division using the generator already in `digest.blood`. Results were checked against the GNU executable.

## Not part of the program

None of these files puts code of its own into the program.

| File | Written by | Does anything of the program come from it? |
|---|---|---|
| `build.sh` | the first author, after reading GNU's source for some tools; extended later | It shapes the program without adding to it: it takes the crash reporter out of Blood's runtime and sets one of that runtime's starting values, which was learned from the runtime's source (MIT) |
| `package.blood` | the first author; extended later | No code. It names the C functions the program may call |
| `test/fuzz.py` | the first author, while reading GNU's source and at least one of GNU's own tests; extended later | No. The code follows nothing, but that reading helped choose some of the options and values it tries. The tools were corrected until it found no difference |
| `test/change.py` | the first author, after reading GNU's source for `tee`; extended later | No |
| `test/live.py`, `test/speed.py`, `test/native.py` | the first author, after reading GNU's source; extended later | No |
| `test/forms.txt` | the first author, from what the earlier program could answer | No. It decided which calls had to be ours |
| `test/pipes.py` | the author of `ctx` | No |
| `test/engines.py` | the author of `start.c` | No |
| `test/limits.py` | the joiner | No |
| `test/found.py`, `test/memory.py` | the author of `expr`, from faults found by running the program beside GNU's | No |

GNU's own test suite is not here. It was run on a build from just before the first commit. Four differences in error messages turned up in that round of testing. They reached the author of the corrections as descriptions of what was seen, not as tests.

Other people's code in the finished program is listed in [THIRD-PARTY.md](THIRD-PARTY.md).
