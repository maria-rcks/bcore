# What bcore answers

Every call of its 152 names, but for the few that are named below: `[` `arch` `b2sum` `base32` `base64` `basename` `basenc` `bc` `cat` `chcon` `chgrp` `chmod` `chown` `chroot` `cksum` `cmp` `column` `comm` `cp` `csplit` `cut` `date` `dd` `df` `dir` `dircolors` `dirname` `dmesg` `dnsdomainname` `domainname` `du` `echo` `env` `expand` `expr` `factor` `fallocate` `false` `file` `fmt` `fold` `funzip` `getopt` `groups` `head` `hostid` `hostname` `id` `install` `join` `less` `link` `ln` `logname` `ls` `lscpu` `lslocks` `md5sum` `mkdir` `mkfifo` `mknod` `mkswap` `mktemp` `more` `mountpoint` `mv` `namei` `nice` `nisdomainname` `nl` `nohup` `nproc` `nsenter` `numfmt` `od` `paste` `pathchk` `pinky` `pr` `printenv` `printf` `prlimit` `ptx` `pwd` `readlink` `realpath` `rev` `rm` `rmdir` `run-parts` `runcon` `script` `seq` `setpriv` `sha1sum` `sha224sum` `sha256sum` `sha384sum` `sha512sum` `shasum` `shred` `shuf` `sleep` `sort` `split` `stat` `stdbuf` `strings` `stty` `sum` `swapoff` `swapon` `sync` `sysctl` `tac` `tail` `tee` `test` `timeout` `touch` `tr` `tree` `true` `truncate` `tsort` `tty` `uname` `unexpand` `uniq` `unlink` `unshare` `unzip` `users` `vdir` `wc` `whereis` `which` `who` `whoami` `xargs` `xxd` `yes` `ypdomainname` `zcmp` `zdiff` `zegrep` `zfgrep` `zgrep` `zip` `zipinfo` `zless` `zmore`. It never starts another program in their place, whatever is or isn't in `/usr/bin`. What a tool is there to start, such as the command of `xargs`, the program of `sort --compress-program`, `strip` for `install -s` or the filter of `split`, it does start.

**Texts.** Messages are in English, in the words of GNU 9.7, and `--help` is a short text of bcore's own. Texts are in the order of their bytes in every locale, as in `C` and `C.UTF-8`. Of the locale only its character set counts: whether its name ends in `UTF-8`.

**Preloading.** bcore is a static program, so `LD_PRELOAD` has no effect on it, and neither has a tool such as `fakeroot` that depends on it.

**Processors.** The usual build needs AVX2, FMA and BMI2, which most of Intel's have since 2013 and AMD's since 2015. On an older one it says so and ends with status 126. `./build.sh ./bcore x86-64` makes one for every 64-bit processor.

**Memory.** `sort` puts pieces in order in temporary files where the text and its records would take more than 500 MB, or more than about three quarters of what the system, the process or its container has left, or more than `-S` allows. Where any tool needs memory and gets none, it says `memory exhausted` and ends with an error. All tools are one program, which takes about 4.5 MB of addresses to start; under a smaller `ulimit -v` the system can't run it, though it runs some of the originals.

## Known differences

`date --debug` and `cksum --debug` are taken, but add no notes.

`tail -F` tells a file with a link in its path apart from the one before as soon as it changes, and prints from the start of a file that turns up. GNU's looks at some of these cases only once a second, or not at all.

`split -n l/N` makes N pieces. With N larger than the file, GNU's goes on making empty ones until it runs out of names, or with `-e` never ends. `split --hex-suffixes=FROM` counts on from a letter in FROM, where GNU's leaves the hexadecimal digits.

`tac` takes lines of any length. GNU's stops with `memory exhausted` at a line of about 64 KB. `tac -r` looks at the whole text at once, GNU's at blocks of 8 KB, so a pattern that depends on what is next to it can end a line elsewhere there.

`rev` keeps the end of every line. The one in Debian joins a line of exactly 8191 letters with the next one.

`install link link`, where the link leads to a file, says that both are the same file. GNU's removes the link and then can't find it.

`who`, `users` and `pinky` read the sessions that systemd keeps, like Debian's. Where there is no such folder they read `/var/run/utmp`, where Debian's show nobody.

A blank behind a number that `numfmt` may not scale makes GNU's read on past the end of the word. bcore stops there.

`stdbuf` works through coreutils' `libstdbuf.so`, which the command loads when it starts. That takes a command that uses the C library as a shared library, and Debian's package `coreutils`, which has the file. A static program keeps its own buffering, and so do bcore's own tools. Where the library is missing, `stdbuf` says so and starts the command all the same.

`ptx` prints equal words of several files in the order of the files. In GNU's it depends on where in memory the files are.

`csplit` reads all of its input before it writes the first piece.

`column -t` agrees with Debian's on all options, but where several columns have to become narrower to fit into the line, it can share out the room a few letters differently. `xxd -e -R always` keeps its lines whole where `-c` is no multiple of `-g`; the original's run into each other there. `xxd` prints its own words for `-h` and `-v`.

Where GNU's goes wrong, it isn't copied: after a file that is missing, its `od` can add a row of zeros that is in no file, and with `-S` and `-N` together it tells wrong places, such as 1777777777777777777777, and misses the last text. Its `chgrp -RL -h` names the group of the file behind a link as the one that was changed, not that of the link. Where `cp`, `install` or a move to another disk has to take a file away first, as with `--remove-destination`, it comes back if the new one can't be made, and GNU's is gone. `mv -u a b` to another disk, where both are names of one file and a newer `a` is there, leaves each name there with its own content; GNU's makes `b` a second name of that newer `a`, and in the other case replaces a newer `b`. `du -L` goes through more than 40 links one after the other, where GNU's gives up. `sort -S` takes at least 1 MB, so `--compress-program` only runs for larger inputs. `cp -u a b DIR` without `-d` or `-a`, for two names of one file, leaves newer files in DIR alone; GNU's makes one a second name of the other, so that its content is gone. `cp --remove-destination link link` is refused before anything is removed. So is `ln -f LINK FILE` where LINK leads to FILE, unless a backup is kept. `cp -b` and `install -b` also work where the name for the backup is already another name of the same file. `uniq -w` counts letters; in UTF-8 GNU's sometimes counts bytes, and can print two lines that are the same. `ln -sf` refuses whenever the link would take the place of the file it leads to, also for `ln -sf a/`, where GNU's replaces the file `a`. Before `basenc -d` says that its input is wrong, it prints what was right in front of the mistake; for base64url and base32hex GNU's prints nothing of that block or something made from the wrong letters. `b2sum -c` takes a line with two hexadecimal digits and a NUL for a checksum of a file without a name. `column` lets bytes through that only look like UTF-8, beyond U+10FFFF, and here they are shown as `\xf7`.

`seq` counts past 64 bits exactly, where GNU's rounds: from 99999999999999999999 on its numbers repeat or skip.

In UTF-8 `numfmt` ends a field only at ASCII blanks. GNU's also takes wide ones such as U+3000 for an end, and then prints them without their first byte. `stty` takes a speed together with what `stty -g` printed, where GNU's finds fault with the speeds. As with GNU's, `--` in front of the settings makes it ignore all of them: `stty -- sane` only prints how the terminal is set. `mktemp` and `mktemp -d` make files with mode 0600 and folders with 0700 as GNU's do, and like there a umask can take away more of that, never less.

`file` knows about a hundred common kinds of data and has no list of rules to load, so `-m`, `-C`, `-c`, `-l`, `-e`, `-P`, `-z` and `--extension` aren't there. What it doesn't know is `data`, and text is called by its encoding. It gives the answer of file 5.46 for programs, libraries, pictures, sound, video, archives, databases and keys, with these exceptions: a `.avi` is told without its codecs, a `cpio` archive without its first member, and the kinds that Debian's guesses from a few bytes, such as Targa, AC-3 and DER certificates, are `data`. A programming language is named only if several signs speak for it and hardly any for another: JavaScript (with TypeScript), Python, Perl modules, Java, C, C++, Objective-C, Ruby, assembler and makefiles. Everything else, such as Go, Rust, Swift, Kotlin or a page of Markdown, is `ASCII text`. Debian's decides by single lines. Among some 19,000 source files it gave several hundred another language's name, C for Swift and for much C++, Java for squeezed JavaScript, where bcore gave about a hundred, most of them C++ files with nothing but C in them or templates. So the two differ there on purpose. Python text always has the type `text/x-script.python`, and C++ is `text/x-c++`. `-k` stops at the first answer.

`tree` draws folders as tree 2.2.1 does, and prints them as JSON and XML. HTML (`-H`), `-R`, `.info` files, links for the terminal and `--fromtabfile` aren't there. `--gitignore` follows git's rules, where tree's takes some `!` the wrong way. `-P` with `--matchdirs` shows all in a folder that fits on every level, as the manual has it. The JSON is always well-formed.

`unshare`, `nsenter` and `setpriv` start the program only once every step has worked, and say which one didn't. That is so on a kernel that lacks a part, too: bernel has no namespaces, no Landlock and no filters for system calls, so what asks for one of these ends with an error there. What the originals pass over is an error here:

- User and group numbers of 4294967295 and more. In `setpriv --reuid` the original takes them for no change, so the program stays root, and `unshare -S 4294967296` is root as well.
- `setpriv --landlock-access` with a kind other than `fs`, a `--landlock-rule` without an access, an ambient capability that the kernel refuses, and adding to the bounding set what is no longer in it.
- `unshare --map-auto` for a user without a line in `/etc/subuid`, root among them. The original gives root the numbers of somebody else.
- `/etc/passwd` or `/etc/group` that can't be read, where a user or groups are looked up.

Some calls work only here: `unshare --user=FILE`, `--setgroups=deny` together with `-r` or `--map-groups`, and `-S` with `--keep-caps`. `nsenter -r` and `unshare -R` begin in the new root folder, where the originals can stay in a folder outside of it. `setpriv --reset-env` for a number without an account sets `HOME=/` and the number as the name, where the original takes those of root. Accounts come from the local files.

`prlimit` shows its table in full on a narrow terminal, where the original cuts descriptions off, and doesn't show it if the program can't be started.

`lscpu` describes x86-64 processors. Without `/sys`, as on bernel, it uses `/proc/cpuinfo` alone, and leaves out caches and nodes. It doesn't read what the firmware calls the processor ("BIOS Model name"). Its JSON is always well-formed.

`bc` has all of GNU bc 1.07.1's language. Different on purpose:

- The functions of `-l` are right up to the last digit, where GNU's is sometimes one off. `c(0)` is 1 also with `scale=1`.
- An index such as `x[.5]` is 0, as the manual says, and 0 is never printed as `-0`.
- After a mistake it goes on with the next line, tells it once, and doesn't say at which address of its own code it happened.
- A last line without an end counts. A number may go on in the next line behind a `\`. `read()` takes what comes next from standard input, also if the program itself comes from there, and is 0 at its end, where GNU's waits for ever.
- `-c`, which shows GNU's own code, and its `random()` aren't there, and no line can be edited while it is typed.

`unzip` and `zip` know stored and deflated files, the old password cipher, and archives of any size. What is packed in another way, as with bzip2, is skipped with an error. A single archive can't write outside of the folder it is unpacked to: `/` and `..` in front are left out as in the original, and links are made only when everything else is in place. A link that was in that folder before is followed, as there, for people do unpack through links of their own. So two archives can do together what one can't: if `one.zip` holds a link `docs` to `../outside` and `two.zip` a file `docs/note`, then unpacking both into one folder writes `outside/note`. Unpack archives you don't trust into a new folder each. U+0080 to U+009F in names are spelled out like other control codes. Stricter than the original:

- More data than the archive says ends with an error, and no more than that is written. The original writes all of it and is content.
- A link that can't be made, and an entry that can't be read with `-p`, count as errors.
- Comments are shown without what could steer the terminal. DOS names become UTF-8. A folder stored without any rights gets the usual ones.

Several archives by a pattern come in the order of their names. `unzip` has no `-M`, and `zipinfo` no `-v` and `-M`. `zip` has no split archives, no repair (`-F`, `-FF`), no `-c`, `-A`, `-U`, `-TT`, no log files and no dots, and says so. `-T` reads the new archive itself, without another program. `-m` deletes a file only if it hasn't changed since it was read. In a pipe, files up to 16 MB keep their sizes in front, so that programs which read the archive from start to end can unpack them. The packed bytes aren't those of Info-ZIP, but take about as much room at the same level, or less.

`xz`, with `unxz` and `xzcat`, is a program of its own that `build.sh` puts beside `bcore`. It makes and reads `.xz` files. The older `.lzma`, `.lz` and raw streams, filter chains of one's own, and SHA-256 for new files aren't there. One thread does all the work. Files are made of blocks, like those of the original with several threads, and need as much memory as a block: three times the dictionary, 96 MB at most. Unpacking takes up to two dictionaries and 12 MB, which is what `--memlimit` counts here, and a file that asks for a dictionary of more than 1.5 GB is refused.

`zgrep`, `zcmp`, `zdiff`, `zless` and `zmore` read files packed by gzip, and others as they are; what `compress` packed isn't read. `zgrep` runs the `grep` in PATH and `zdiff` the `diff` there. Messages name the files where the originals say `/dev/fd/5`. `zless` shows several files one after the other.

`strings -d` shows the sections of an ELF file that are loaded; other formats are searched as a whole, and `-T` changes nothing. `-U locale`, `hex` and `escape` show each letter of UTF-8 as a whole, and places behind one are right, where GNU's loses bytes or counts wrong. `lslocks -i` leaves out each lock whose file can't be told.

`fallocate -d` with `-l` makes holes only inside the range. The original can take the rest of the last block along, whatever it holds.

`mkswap` writes nothing before all its checks are over, and refuses what is mounted or used for swapping, also a file that is the disk of a loop device. What only has a file system on it is wiped after a warning, and a partition table keeps its first 1024 bytes without `-f`, both as in the original. It wipes the signatures of ext2 to ext4, XFS, Btrfs, FAT, exFAT, NTFS, LUKS, LVM, RAID, F2FS, EROFS, SquashFS, JFS, ReiserFS, ISO 9660, UDF, bcachefs, NILFS2 and swap; those of ZFS and rarer ones stay. With `-o` the bytes in front of the offset stay as they are. `swapon -e` and `-o nofail` pass over areas on the command line that aren't there as well, and `swapoff -a` says what it couldn't stop.

`script` starts no shell if it can't open its files, and gives the terminal back also when it is ended by a signal. Then its status is 1, and the log says why it ended, where the original has a status of 0 in both. `scriptreplay` isn't there. `dmesg -H` doesn't start a pager. `sysctl` ends with 1 if a setting couldn't be changed, where the original can end with 0, and takes `*` in names. `run-parts` says so if a folder can't be read. `namei -Z` isn't there. `whereis -u` shows all names that don't have exactly one of each kind, as its manual says.

`xargs` passes on every argument as it got it, and splits long lists as GNU's does. Where the system refuses a list that `-s` allowed, both try again with fewer, and a batch can then have one argument more or less than with GNU's. Different on purpose: `-t` shows each command as it is run, where GNU's shows the whole list at every try. An item for `-I` that is too long for the system ends it, where GNU's first runs the command without the item. `-I ''` is an error, where GNU's can go on for ever. With `-I` and a tiny `-s`, "argument list too long" can stand for "command too long".

`less` and `more` show text on a terminal as less 668 and Debian's `more` do, checked by the screen after each key. What is different on purpose:

- `less` starts no other program: no `!`, `|`, `v` or `s`, no tags, no `LESSOPEN`, no log file and no lesskey file. Asked for one, it says so. `-r` does the same as `-R`: colors go through, everything else that could steer the terminal is shown as text or left out.
- Of a pipe the last 64 MB are kept, and of a file 4 MB at a time, so neither a long file nor an endless pipe fills the memory. In a line of more than 1 MB a match over the edge of two pieces of 1 MB isn't found.
- `--incsearch`, `--use-color`, `--mouse`, `--save-marks`, `--follow-name`, `--redraw-on-quit` and other options that only change how `less` looks or is used are taken and do nothing. `--wordwrap`, `--no-search-header-columns`, the lesskey options and a search for a part of a pattern (`^S`) aren't there, and it says so. With `-u`, backspaces and returns are shown in a way that can't steer the terminal.
- In names of files and in what is typed, everything that could steer a terminal is spelled out. `more` does that too on a terminal, where Debian's prints it as it is.
- Options also count behind the names of files. A file that can't be opened makes `less` end with 1 if its output isn't a terminal, and the message goes to standard error.
- After `-S`, `-N`, an arrow to the side, the rows are cut anew, and where lines are cut the first row begins with a line. less 668 keeps the old rows until they leave the screen, so letters are missing or stand there twice.
- Colors go on behind a match that is turned round. less 668 remembers only the last three color codes there and loses the ones before.
- With `-s`, `G` goes to the very end. less 668 stops a line before it if the text ends with an empty one.
- Some messages differ where nothing can be found: after `Esc U`, `Esc u` shows the marks again where less 668 says there was no search, and on a short text with `-a` it is "Nothing to search". `N` after `&` alone needs a search of its own. Keys behind `+` aren't printed on the screen while they are done.
- `more` goes to the places that `'`, `:n` and `:p` name, and shows the lines around a match, where Debian's shows others. `b` goes back by rows of the screen, not by lines, and stays in the file, where Debian's goes too far if lines are long and leaves a short file for the next one.
- `more` counts only what can be seen towards the width of a row. Debian's counts the letters of color sequences too and leaves empty rows behind colored lines. It also leaves pieces of a long prompt with `-d` on the screen, and here they are wiped off.
- Without a terminal `more` prints only the files, not standard input before them.

`dircolors -p` prints the same entries as GNU's with other remarks.

`cp`, `mv`, `rm`, `chmod` and `chown` go about 17,000 folders deep and report what lies below that as an error.

When standard input is a pipe that doesn't block, and it pauses, `tail` and `shasum` report an error. The originals take the pause for the end, and `shasum` then prints the checksum of only a part without a word.

The originals write whole pieces of 4096 bytes, bcore also other lengths. Nobody sees that in an ordinary pipe, nor in one that keeps packets apart from the start. But if another program turns a pipe into one of those (`O_DIRECT`) in the middle of the output, less than one packet can get lost.
