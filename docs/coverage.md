# What bcore answers

Every call of its 60 tools: `basename` `base64` `b2sum` `cat` `chmod` `chown` `cksum` `cmp` `cp` `cut` `date` `df` `dirname` `du` `echo` `env` `expr` `false` `head` `id` `ln` `ls` `md5sum` `mkdir` `mktemp` `mv` `nice` `nl` `nproc` `od` `printenv` `printf` `pwd` `readlink` `realpath` `rm` `rmdir` `seq` `sha1sum` `sha224sum` `sha256sum` `sha384sum` `sha512sum` `shasum` `sleep` `sort` `stat` `tail` `tee` `test` `timeout` `touch` `tr` `true` `uname` `uniq` `wc` `which` `xargs` and `[`. It never starts another program in their place, whatever is or isn't in `/usr/bin`. What a tool is there to start, such as the command of `xargs` or the program of `sort --compress-program`, it does start.

**Texts.** Messages are in English, in the words of GNU 9.7, and `--help` is a short text of bcore's own. Texts are in the order of their bytes in every locale, as in `C` and `C.UTF-8`. Of the locale only its character set counts: whether its name ends in `UTF-8`.

**Preloading.** bcore is a static program, so `LD_PRELOAD` has no effect on it, and neither has a tool such as `fakeroot` that depends on it.

**Processors.** The usual build needs AVX2, FMA and BMI2, which most of Intel's have since 2013 and AMD's since 2015. On an older one it says so and ends with status 126. `./build.sh ./bcore x86-64` makes one for every 64-bit processor.

**Memory.** `sort` puts pieces in order in temporary files where the text and its records would take more than 500 MB, or more than about three quarters of what the system, the process or its container has left, or more than `-S` allows. Where any tool needs memory and gets none, it says `memory exhausted` and ends with an error.

## Known differences

`date --debug` and `cksum --debug` are taken, but add no notes.

`tail -F` tells a file with a link in its path apart from the one before as soon as it changes, and prints from the start of a file that turns up. GNU's looks at some of these cases only once a second, or not at all.

`cp`, `mv`, `rm`, `chmod` and `chown` go about 17,000 folders deep and report what lies below that as an error.

When standard input is a pipe that doesn't block, and it pauses, `tail` and `shasum` report an error. The originals take the pause for the end, and `shasum` then prints the checksum of only a part without a word.

The originals write whole pieces of 4096 bytes, bcore also other lengths. Nobody sees that in an ordinary pipe, nor in one that keeps packets apart from the start. But if another program turns a pipe into one of those (`O_DIRECT`) in the middle of the output, less than one packet can get lost.
