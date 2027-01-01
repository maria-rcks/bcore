#!/usr/bin/env python3
"""Test the commands that change files against GNU's, on made-up folders in /dev/shm or DIR.

change.py fuzz OURS ORIGINALS SECONDS [DIR]    random commands; compares output, errors, exit code and the whole folder
change.py ask OURS ORIGINALS SECONDS [DIR]     `rm` and `mv` with questions: answers from a terminal, a file, a pipe and one that never ends;
                                               as root also as another user, or with one real and another effective user, with another owner's files and a disk for reading only
change.py guard OURS [SECONDS]                 what must never happen: a walk led out of its tree by a name swapped for a link, a source gone from a full disk,
                                               very deep trees with few descriptors, a file lost that was put into a folder while `mv` copied it
change.py faults OURS SECONDS                  every system call fails once, with four errors; checks that what was lost shows in the status (needs strace)
change.py archives OURS SECONDS                zip files that want to write elsewhere, and damaged ones; then `zip` and `unzip` against the originals
change.py rights OURS SECONDS                  the same for the tools that change rights; checks that no program starts with other ones than asked (needs root)
change.py crash OURS ORIGINALS [DIR]           kills both at every file operation (needs strace); checks that no data is lost
"""
import collections, concurrent.futures, hashlib, multiprocessing as mp, os, pty, random, re, shutil, signal, socket, stat, struct, subprocess, sys, tempfile, threading, time
STRACE = shutil.which("strace") or "strace"
TOOLS = ["mkdir", "rmdir", "touch", "tee", "ln", "chmod", "chown", "cp", "mv", "rm", "install", "truncate", "split", "csplit", "shred", "dd", "mktemp", "mkfifo", "mknod", "chgrp", "tree", "fallocate", "mkswap"]

def setup(d, r):
    os.makedirs(d + "/dir/sub/deep"); os.makedirs(d + "/full/x"); os.mkdir(d + "/shut"); os.mkdir(d + "/other")
    def w(n, b, m=0o644):
        with open(f"{d}/{n}", "wb") as f: f.write(b)
        os.chmod(f"{d}/{n}", m)
    w("a", b"alpha\n"); w("b", b"beta beta\n"); w("big", bytes(r.randrange(256) for _ in range(997)) * 400); w("empty", b""); w("x", b"#!/bin/sh\n", 0o755); w("ro", b"read only\n", 0o444)
    w("none", b"secret\n", 0); w("sp ace", b"s\n"); w("dir/a", b"inner a\n"); w("dir/in", b"in\n", 0o600); w("dir/sub/deep/z", b"z\n"); w("full/a", b"full a\n"); w("full/x/y", b"y\n"); w("shut/s", b"s\n"); w("suid", b"u\n", 0o4755); w("bits", b"all bits\n", 0o7755); w("sticky", b"t\n", 0o1644); os.symlink("../a", d + "/dir/l")
    with open(d + "/holes", "wb") as f: f.truncate(1 << 20); f.seek(5000); f.write(b"mid")
    os.link(d + "/a", d + "/hard"); os.symlink("a", d + "/link"); os.symlink("dir", d + "/dlink"); os.symlink("gone", d + "/dead"); os.symlink("loop", d + "/loop"); os.mkfifo(d + "/pipe"); os.symlink("../../a", d + "/dir/sub/up")
    os.chmod(d + "/shut", 0o555)
    if FAR:
        # Another disk, so that `mv` has to copy; and what a copy can lose: attributes, access lists and owners.
        far = far_of(d); os.makedirs(far + "/sub/k"); os.symlink(far, d + "/far"); os.link(d + "/dir/a", d + "/dir/sub/a2"); open(far + "/a", "w").write("far a\n"); open(far + "/sub/k/z", "w").write("far z\n"); os.link(far + "/a", far + "/sub/b"); os.chmod(far + "/sub/k", 0o2750)
        acl = lambda *e: struct.pack("<I", 2) + b"".join(struct.pack("<HHI", *x) for x in e); me = os.getuid(); mine = acl((1, 6, 0xffffffff), (2, 5, me), (4, 4, 0xffffffff), (16, 7, 0xffffffff), (32, 0, 0xffffffff))
        for n in ("x", "dir", "dir/in", "suid", "ro"): os.chmod(f"{d}/{n}", (m := os.stat(f"{d}/{n}").st_mode) | 0o200); os.setxattr(f"{d}/{n}", "user.note", n.encode()); os.chmod(f"{d}/{n}", m)
        for n in ("b", "dir/a", "empty"): os.setxattr(f"{d}/{n}", "system.posix_acl_access", mine)
        os.setxattr(d + "/full", "system.posix_acl_default", mine)
        if me == 0:
            for n, u, g in (("x", 1, 1), ("dir", 2, 3), ("dir/a", 1, 0), ("suid", 5, 5), ("dir/l", 7, 7), ("bits", 0, 9), ("pipe", 4, 4), ("ro", 6, 6)): os.lchown(f"{d}/{n}", u, g)
            os.chmod(d + "/suid", 0o4755); os.chmod(d + "/bits", 0o7755)
    for root, ds, fs in os.walk(d):
        for n in ds + fs: os.utime(os.path.join(root, n), ns=(10**18 + 5, 10**18 + 123456789), follow_symlinks=False)
    if FAR: os.utime(far, (1e9, 1e9))

# A folder on a second disk for the changes that have to cross one; empty leaves those out.
FAR = os.environ.get("BCORE_FAR", "")
def far_of(d): return f"{FAR}/{os.path.basename(os.path.dirname(os.path.dirname(d)))}-far"

def tree(d, began, far=None):
    if os.path.basename(os.path.dirname(d)): os.chmod(os.path.dirname(d), 0o700) if os.path.dirname(d) != FAR else None
    os.chmod(d, 0o700)
    out, inode = {}, {}
    for root, ds, fs in os.walk(d):
        for n in ds + fs:
            p = os.path.join(root, n); s = os.lstat(p); k = os.path.relpath(p, d); e = [stat.filemode(s.st_mode), s.st_nlink if not stat.S_ISDIR(s.st_mode) else 0, inode.setdefault(s.st_ino, k), "new" if s.st_mtime > began - 1 else s.st_mtime_ns]
            if stat.S_ISLNK(s.st_mode): e.append(os.readlink(p))
            elif stat.S_ISDIR(s.st_mode): os.chmod(p, 0o700)  # noted already; the folder is thrown away after this
            if FAR:
                try: e.append([(s.st_uid, s.st_gid)] + sorted((a, os.getxattr(p, a, follow_symlinks=False)) for a in os.listxattr(p, follow_symlinks=False)))
                except PermissionError: e.append("no attributes")
            if stat.S_ISREG(s.st_mode):
                os.chmod(p, 0o600) if not s.st_mode & 0o400 else None
                e += [s.st_size, s.st_blocks, hashlib.md5(open(p, "rb").read()).hexdigest()]
                os.chmod(p, stat.S_IMODE(s.st_mode)) if not s.st_mode & 0o400 else None
            out[k] = e
    if far: out |= {"far/" + k: e for k, e in tree(far, began).items()}
    return out

def wipe(d):
    if not os.path.basename(d).startswith("bt-"): os.chmod(os.path.dirname(d), 0o700)
    os.chmod(d, 0o700)
    for _, ds, _, at in os.fwalk(d):  # by open folders, for GNU can leave some that no path reaches
        for n in ds:
            if not stat.S_ISLNK(os.lstat(n, dir_fd=at).st_mode): os.chmod(n, 0o700, dir_fd=at)
    shutil.rmtree(d)

NAMES = ["a", "a", "b", "b", "big", "empty", "x", "ro", "none", "sp ace", "dir", "dir/a", "dir/in", "dir/sub", "dir/sub/deep", "full", "full/x", "other", "shut", "shut/s", "suid", "bits", "sticky", "dir/l", "holes", "hard", "link", "dlink", "dead", "loop", "new", "new", "new2", "dir/new", "gone/x", "./a", "../w/a", "dir/", "dir/", "dlink/", "new/", "a/", "dir/.", "dir/..", ".", "..", "", "-", "é", "dir/sub/deep/z", "dir//a", "other/a", "other/new", "full/a"] + (["far", "far", "far", "far/a", "far/sub", "far/new", "far/x", "far/dir"] if os.environ.get("BCORE_FAR") else [])
def gen(t, r):
    n = lambda: "pipe" if r.random() < .004 else r.choice(NAMES); some = lambda: [n() for _ in range(r.choice([1, 1, 1, 2, 2, 3, 0]))]; two = lambda: [n(), n()] if r.random() < .75 else some() + r.choice([["other"], ["dir"], ["full"], ["dlink"], [n()]])
    opt = lambda *o: r.choice([[], [], r.choice(o).split()]) if r.random() < .8 else r.choice(o).split() + r.choice(o).split()
    mix = lambda *o: [x for _ in range(r.choice([0, 1, 1, 2, 2, 3])) for x in r.choice(o).split()]
    def mode():
        if r.random() < .3: return r.choice(["755", "644", "0600", "4755", "00755", "1777", "2755", "6755", "0", "7", "00644", "77", "02755", "=755", "+22", "-111", "=0644", "8", "77777", "", "755x", "u=7"])
        return ",".join("".join(r.choices("ugoa", k=r.choice([0, 1, 1, 1, 2]))) + "".join(r.choice("+-=") + r.choice(["r", "w", "x", "rw", "rx", "rwx", "X", "s", "t", "st", "u", "g", "o", "", "wX", "rwxst"]) for _ in range(r.choice([1, 1, 1, 2]))) for _ in range(r.choice([1, 1, 1, 2, 3])))
    if t == "mkdir": return mix("-p", "-p", "-p", "-v", "-m 700", "--parents", "-pv", "-m " + (mode() or "755"), "--mode=" + mode(), "-m 1777", "--context=x", "-Z", "--bogus") + r.choice([some(), ["new/x/y"], ["-p", "new/x/y", "other/q/r"], ["dir/n1", "dir/n1/n2"], ["-p", "a/x"], ["-p", "dlink/p/q"], ["-p", "new//a/./b/"], ["-p", "gone/x/../y"]])
    if t == "touch": return mix("-c", "-c", "-t 202001020304", "-t 01020304.05", "-t 6901020304", "-t x", "-r a", "-r link", "-r none", "-m", "-a", "-h", "-d 2020-01-01", "-d 2020-01-01T10:20:30.5Z", "-d x", "-d @5", "--time=atime", "--time=x", "-f", "--no-cr", "--bogus") + (["-r", "a", "-d", r.choice(["+1 day", "-3 hours", "12:00"])] if r.random() < .1 else []) + some()
    if t == "tee": return mix("-a", "-a", "-i", "-p", "--append", "--output-error", "--output-error=exit", "--output-error=warn", "--output-error=x", "--bogus") + [x for x in some() if x != "pipe"]
    if t == "rmdir": return mix("-p", "-v", "-pv", "--ignore-fail-on-non-empty", "--parents", "--bogus") + r.choice([some(), some(), ["dir/in", "dir"], ["full/./x/.."], ["dir/sub/deep/"]])
    if t == "ln": return mix("-s", "-s", "-s", "-sf", "-sfn", "-f", "-n", "-v", "-v", "-snf", "-sr", "-r", "-T", "-b", "-i", "-L", "-P", "-d", "-S .old", "--backup=numbered", "--backup=simple", "--bogus") + r.choice([[], [], [], ["-t", r.choice(["other", "dir", "full", "dlink", n()])]]) + r.choice([two(), two(), two(), [n()]])
    if t == "chmod":
        o = mix("-R", "-R", "-R", "-v", "-v", "-c", "-f", "-h", "-H", "-L", "-RP", "--dereference", "--no-dereference", "--preserve-root", "--bogus", "-Rv", "-Rc", "--rec")
        return o + r.choice([[mode()]] * 5 + [["-w"], ["-x"], ["-rwx"], ["-r,+w"], ["--reference=" + n()], ["--", mode()]]) + some()
    if t == "chown":
        me = r.choice([str(os.getuid()), "", "+" + str(os.getuid()), "root", "maria", "1", "5", "nobodyx", "4294967295", "01"]) if os.getuid() else r.choice(["0", "1", "2", "5", "root", "daemon", "bin", "", "+7", "65533", "x"])
        us = r.choice(["", "", ":", ":" + str(os.getgid()), ":27", ":users", ":+27", ":sudo", ":nogroupx", ".27"]) if os.getuid() else r.choice(["", ":", ":0", ":1", ":5", ":root", ":daemon", ":+9", ":x", ".2"])
        o = mix("-R", "-R", "-R", "-v", "-v", "-c", "-f", "-h", "-H", "-L", "-P", "--dereference", "--no-dereference", "--from=" + r.choice(["0", "1", ":27", "1000:100", "maria", ":0", "1:1", "2:3", "x"]), "--preserve-root", "--bogus", "-Rv", "-Rh")
        return o + r.choice([[me + us]] * 6 + [["--reference=" + n()]]) + some()
    if t == "chgrp":
        who = lambda: r.choice(["0", "1", "2", "5", "root", "daemon", "bin", "", "+7", "65533", "x", "users", ":1", "1:", "4294967295", "4294967296", "-1", "01", "+daemon", str(os.getgid())])
        o = mix("-R", "-R", "-R", "-v", "-v", "-c", "-f", "-h", "-H", "-L", "-P", "--dereference", "--no-dereference", "--preserve-root", "--no-preserve-root", "--from=:0", "--from=1", "--bogus", "-Rv", "-Rh", "-RLv", "-RH", "--rec", "--quiet", "--changes")
        return o + r.choice([[who()]] * 6 + [["--reference=" + n()]]) + some()
    if t == "tree":
        return mix("-a", "-a", "-d", "-f", "-i", "-l", "-x", "-L 1", "-L 2", "-L2", "-P a*", "-P *.txt|b*", "-I x|a", "-I s*/", "-I ?", "--ignore-case", "--prune", "-p", "-u", "-g", "-s", "-h", "--si", "--du", "--timefmt=%Y", "-F", "-q", "-N", "-Q", "-r", "-v", "--sort=size", "--dirsfirst", "--filesfirst", "-C", "-n", "-A", "-S", "--charset=ascii", "-J", "-X", "--noreport", "--metafirst", "--filelimit 4", "--bogus", "-Z") + r.choice([[], [], [], [n()], [n(), n()]])
    into = lambda: r.choice([[], [], [], ["-t", r.choice(["other", "dir", "full", "dlink", n()] + (["far"] * 3 if FAR else []))]])
    if t == "cp": return mix("-f", "-r", "-r", "-r", "-R", "-p", "-a", "-a", "-n", "-i", "-v", "-v", "-T", "-L", "-P", "-H", "-d", "-u", "-l", "-s", "-b", "-x", "--parents", "--preserve", "--preserve=mode", "--preserve=links", "--preserve=timestamps", "--preserve=all", "--no-preserve=mode", "--no-preserve=all", "--update=none", "--update=none-fail", "--update=older", "--reflink=auto", "--reflink=never", "--reflink", "--sparse=always", "--sparse=never", "--remove-destination", "--attributes-only", "--copy-contents", "--keep-directory-symlink", "--backup=numbered", "--backup=simple", "-S .old", "-rT", "-av", "-rp", "-rL", "-al", "--rec", "--pre", "--bogus", "-q") + into() + two()
    if t == "mv": return mix("-f", "-f", "-n", "-i", "-v", "-v", "-T", "-u", "-b", "--backup=t", "--update=none", "--update=none-fail", "--no-copy", "-S .old", "--exchange", "--bogus") + into() + two()
    if t == "install":
        o = mix("-v", "-v", "-D", "-D", "-C", "-C", "-p", "-b", "-T", "-c", "-m 600", "-m 4755", "-m " + (mode() or "755"), "--mode=" + mode(), "-o " + str(os.getuid()), "-g " + str(os.getgid()), "-o nosuch", "--backup=numbered", "-S .old", "-s --strip-program=true", "-s --strip-program=false", "--debug", "--bogus")
        return o + r.choice([["-d"] + some(), into() + two(), into() + two(), into() + two(), into() + two()])
    if t == "truncate":
        size = lambda: r.choice(["", "", "+", "-", "<", ">", "/", "%", "< ", "<+", "%-"]) + (str(r.randrange(40)) if r.random() < .8 else r.choice(["0", "x", "", "1k", "1KB", "K", "99999999999999999999", "010", "3K"]))
        return mix("-c", "-o", "-r a", "-r none", "-r dir", "--no-create", "--bogus") + (["-s", size()] if r.random() < .9 else []) + [x for x in some() if x != "pipe"]
    if t == "fallocate":
        size = lambda: r.choice(["1", "100", "4096", "8192", "5000", "1K", "4KiB", "1KB", "1.5K", "0x1000", "010", "0", "x", "-5", "12K", "400000"])
        return mix("-n", "-v", "-v", "--bogus") + r.choice([[], [], ["-p"], ["-z"], ["-d"], ["-d"], ["-x"], ["-c"], ["-i"], ["-p", "-z"]]) + (["-l", size()] if r.random() < .8 else []) + (["-o", size()] if r.random() < .5 else []) + [r.choice(["a", "b", "big", "big", "holes", "holes", "new", "none", "ro", "dir", "link", "dead", "gone/x", "empty"])] * r.choice([1, 1, 1, 1, 0])
    if t == "mkswap":
        return ["-U", r.choice(["11111111-2222-3333-4444-555555555555"] * 9 + ["clear", "x"])] + mix("-q", "-f", "-L name", "-L a_label_that_is_too_long", "-e big", "-e little", "-e odd", "-p 8192", "-p 65536", "-p 1000", "-o 4096", "-o 8K", "-v 1", "-v 0", "--lock", "-c", "--bogus") + [r.choice(["big", "big", "big", "holes", "a", "gone", "link", "empty", "ro", "hard"])] + r.choice([[], [], [], ["100"], ["39"], ["40"], ["5000"], ["x"]])
    if t == "split":
        many = lambda: str(r.randrange(1, 12)) if r.random() < .85 else r.choice(["0", "x", "", "1k", "010", "18446744073709551616"])
        # With more pieces than bytes the original goes on past the last one, or for ever.
        how = r.choice([["-l", many()], ["-b", r.choice(["7", "1k", "1KB", "0", "x"])], ["-C", many()], ["-n", r.choice(["", "", "r/", "l/"]) + r.choice(["", "", "1/", "2/"]) + str(r.randrange(1, 6))], ["-n", r.choice(["r/", "", "1/"]) + r.choice(["12", "30", "0", "x", "", "1k", "010"])], ["-3"]])
        return how + mix("-d", "-x", "-a 3", "-a 1", "-e", "-u", "--verbose", "-t a", "-t \\0", "--additional-suffix=.t", "--numeric-suffixes=7", "--hex-suffixes=10", "--numeric-suffixes=99", "--filter=cat>$FILE.f", "--bogus") + [r.choice(["a", "b", "x", "empty", "-", "none", "dir", "ro"])] + r.choice([[], [], ["y"], ["other/"], ["gone/x"], ["y", "z"]])
    if t == "csplit":
        cut = lambda: r.choice([[str(r.randrange(1, 9))], [r.choice("//%") + r.choice(["a", "e", "^$", "x", "."]) + "@" + r.choice(["", "", "+1", "-1"])]])
        cuts = [c.replace("@", c[0]) for _ in range(r.choice([1, 1, 2, 3])) for c in cut() + r.choice([[], [], ["{*}"], ["{2}"], ["{"]])]
        return mix("-k", "-s", "-z", "--suppress-matched", "-n 3", "-f dir/", "-f y", "-f gone/x", "-b %d", "-b %03x", "-b %s", "--bogus") + [r.choice(["a", "b", "big", "x", "empty", "none", "dir", "-"])] + cuts
    if t == "shred": return ["--random-source=/dev/zero"] + mix("-u", "-z", "-v", "-x", "-f", "-n1", "-n7", "-n x", "-s 10", "-s 1K", "--remove=wipe", "--remove=unlink", "--remove=x", "--bogus") + [x for x in some() if x != "pipe"]
    if t == "dd": return ["status=" + r.choice(["none", "noxfer", "x"])] + mix("bs=3", "ibs=2", "obs=5", "count=2", "skip=1", "seek=2", "seek=3B", "conv=notrunc", "conv=excl", "conv=nocreat", "conv=sync", "conv=swab,ucase", "conv=sparse", "conv=fsync", "oflag=append", "iflag=fullblock", "bs=x", "bogus") + ["if=" + r.choice(["big", "empty", "dir"])] + ["of=" + x for x in some()[:1] if x != "pipe" and "big" not in x]
    if t == "mktemp":
        # Every template begins with mk-, so that what is chosen by chance can be told from the rest.
        form = lambda: r.choice(["", "", "", "dir/", "gone/", "shut/", "dlink/", "./", "a/", "other//", "dead/"]) + "mk-" + "X" * r.choice([0, 1, 2, 3, 3, 4, 6, 10, 40]) + r.choice(["", "", "", ".txt", "-XX", "XX.XXX", "/x", ".é", " b"])
        return mix("-d", "-d", "-u", "-q", "-t", "-t", "-p other", "-p gone", "-p", "-p dir/", "-p ", "--tmpdir", "--tmpdir=dir", "--tmpdir=", "--suffix=.c", "--suffix=", "--suffix=/x", "--suffix=X", "--directory", "--dry", "--bogus") + [form() for _ in range(r.choice([0, 1, 1, 1, 1, 2]))]
    if t in ("mkfifo", "mknod"):
        o = mix("-m 600", "-m 666", "-m " + (mode() or "755"), "--mode=" + mode(), "-m 1777", "-m u+x", "-Z", "--context=x", "--bogus")
        if t == "mkfifo": return o + some()
        return o + r.choice([[n(), "p"], [n(), "p"], [n(), "c", "1", "3"], [n(), "b", "7", "200"], [n(), "u", "0x1", "03"], [n(), "p", "1", "2"], [n(), "c", "1"], [n()], [n(), "x", "1", "2"], [n(), "c", "x", "1"], [n(), "c", "1", "99999999999"], [n(), "c", "-1", "2"], []])
    return opt("-f", "-f", "-rf", "-rf", "-r", "-R", "-fr", "-d", "-v", "-i", "-rfv", "-rv", "-dv", "-I", "-rI", "-ri", "--interactive=never", "--one-file-system", "--dir", "--bogus") + some()

def limited(command, seconds, inp, **how):
    """Runs a command in a process group of its own, and at the time limit ends all of it, whatever it started."""
    p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, **how)
    try: out, err = p.communicate(inp, timeout=seconds)
    except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.communicate(); raise
    return p.returncode, out, err

def run(binary, t, args, d, umask, inp=b"to every place\n"):
    return limited([t] + args, 1.5, inp, executable=binary, cwd=d, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "TMPDIR": d + "/other" if t == "mktemp" else "/dev/shm"}, umask=umask)

def fuzz(a):
    ours, orig, secs, base, seed = a; r = random.Random(seed); end = time.time() + secs; n = collections.Counter(); bad = {}
    top = tempfile.mkdtemp(prefix="bt-change-", dir=base); up = top + "/in"; w = up + "/w"  # `..` is part of what gets compared
    while time.time() < end:
        where = lambda x: next((f for f in (f"{orig}/{x}", "/usr/sbin/" + x) if os.path.exists(f)), None); t = r.choice([x for x in TOOLS if x not in ("tree", "mkswap") or where(x)]); args = gen(t, r); say = b"to every place\n"; s = r.random()
        if t == "rm" and r.random() < .3: args = [r.choice(["-i", "-i", "-fi", "-if"])] + args; say = b"".join(r.choices([b"y\n", b"y\n", b"n\n", b"Yes\n", b"\n", b" y\n", b"1\n"], k=r.randrange(7))) + r.choice([b"", b"y"])
        um = r.choice([0o22, 0o22, 0o77, 0o2, 0o777, 0]); res = []
        for b in (where(t) or f"{orig}/{t}", ours):
            os.makedirs(w); setup(w, random.Random(s)); began = time.time()
            try: o = run(b, t, args, w, um, say)
            except subprocess.TimeoutExpired: o = ("timeout",)
            try: left = tree(up, began, far_of(w) if FAR else None)
            except OSError as e: left = {"too deep": [e.errno]}  # GNU nests `cp -rL dlink dir` until no path is long enough
            res.append((o, left)); wipe(up)
            if FAR: wipe(far_of(w))
        n[t] += 1
        # With an offset it clears the first 1024 bytes of the file as well, which aren't part of the area.
        # Fewer blocks than a page has are all there are for it, and here too few. Of several things that are wrong either can be told.
        if t == "mkswap" and ("-o" in args and res[0][0][0] == 0 or "-p" in args and args[-1] in ("39", "40") or res[0][0][0] == res[1][0][0] == 1): continue
        if t == "mkswap": res = [(tuple(re.sub(rb"\nmkswap: \w+ contains holes [^\n]*\n( {8}[^\n]*\n)+\n?", b"", x) if isinstance(x, bytes) else x for x in o), left) for o, left in res]  # it can't see holes on this disk
        # A hole that ends inside of a block takes the rest of the block with it there, whatever it holds. Here only the range counts.
        if t == "fallocate" and {"-d", "--dig-holes"} & set(args) and "-l" in args: continue
        if t == "mktemp":
            # The letters are left to chance, but how many they are and where isn't.
            last = any("XX.XXX" in x for x in args); hide = lambda x: re.sub(r"(mk-X+\.)\w{3}(?=\w*)", r"\1XXX", y) if (y := re.sub(r"(mk-|tmp\.)(\w{3,})", lambda m: m[1] + "X" * len(m[2]), x)) and last else y
            same = lambda x: hide(x) if isinstance(x, str) else hide(x.decode("latin1")).encode("latin1") if isinstance(x, bytes) else [same(y) for y in x] if isinstance(x, (list, tuple)) else x
            res = [(tuple(same(o)), {same(k): same(e) for k, e in left.items()}) for o, left in res]
        # GNU prints an owner here that nobody ever looked up.
        if t in ("chown", "chgrp"): res = [(tuple(re.sub(rb"(failed to change (?:ownership|group) of [^\n]*) from [0-9a-z:]+ to ", rb"\1 to ", x) if isinstance(x, bytes) else x for x in o), left) for o, left in res]
        # Through a tree with every link followed, and the links themselves changed, it names the group of what is behind them.
        if t in ("chown", "chgrp") and any(re.match(r"-[A-Za-z]*L", x) for x in args) and any(x == "--no-dereference" or re.match(r"-[A-Za-z]*h", x) for x in args): res = [((o[0], o[2]) if len(o) > 2 else o, left) for o, left in res]
        # What the original says in JSON and XML about a name that isn't there is neither, and commas are missing behind an empty folder.
        if t == "tree" and res[0][0][0] == 1: res = [(o[:1], left) for o, left in res]
        # With -l and -f the original names a folder it was in before by where its link leads, and with --du and --prune it goes into folders again.
        # Killed while it waited for a pipe, ours has the old file under another name, and GNU's has none.
        if t in ("cp", "install", "mv") and res[0][0] == res[1][0] == ("timeout",): continue
        # A link to another disk as the folder to begin with counts with -x as if it were on this one.
        if t == "tree" and FAR and "-x" in args: continue
        if t == "tree" and "-l" in args and {"-f", "--du", "--prune"} & set(args): continue
        if t == "tree" and len(res[0][0]) > 1 and {"-J", "-X"} & set(args): res = [((o[0],) if b"error opening" in o[1] + o[2] or b"recursive" in o[1] else (o[0], o[1].replace(b",", b"")), left) for o, left in res]
        # A target that the new file can't take the place of is gone with GNU's, and stays here.
        if t in ("cp", "mv", "install") and res[0][0] == res[1][0] and res[0][0][0] == 1: [res[1][1].pop(k) for k in list(res[1][1]) if k not in res[0][1] and "new" not in res[1][1][k]]
        # Copying a folder into itself follows the order the disk lists names in, different for every folder.
        # An empty target counts as the folder at hand for some of cp's and mv's options, and here never.
        # And where a backup makes GNU lose sight of its source, or leaves the old file under the backup's name, here nothing changes.
        if "too deep" in res[0][1] and "too deep" not in res[1][1]: continue
        # GNU looks some things up by a path that no longer leads there, or that the umask closed. Here the open file is asked.
        if t in ("cp", "mv") and re.search(b"setting attribute '|preserving permissions for|specified more than once", (res[0][0] + (b"",) * 3)[2]) and (res[0][0] + (b"",) * 3)[2] != (res[1][0] + (b"",) * 3)[2]: continue
        said = [(x[0] + (b"",) * 3)[2] for x in res]
        if t in ("cp", "mv", "install") and (b"cannot open" in said[0] and b"are the same file" in said[1] or t == "mv" and b"cannot move" in said[0] and b"are the same file" in said[1] or t == "mv" and said[0] == said[1] and (b"cannot combine --backup" in said[0] or any("~" in k or ".old" in k for k in set(res[0][1]) - set(res[1][1])))): continue
        if t in ("cp", "mv") and "" in args or "--exchange" in args and b"Unknown error -1" in res[0][0][2]: continue
        if res[0] != res[1] and not b"into itself" in (res[0][0] + (b"",) * 3)[2]:
            diff = {k: (res[0][1].get(k), res[1][1].get(k)) for k in set(res[0][1]) | set(res[1][1]) if res[0][1].get(k) != res[1][1].get(k)}
            bad.setdefault((t, tuple(x for x in args if x.startswith("-")), tuple(sorted(diff))[:2]), (t, args, oct(um), res[0][0], res[1][0], dict(list(diff.items())[:3])))
    wipe(top); return n, bad

# What may never happen: a file's old content gone while its new place doesn't have it.
CRASH = [("cp", ["big", "new"]), ("cp", ["big", "b"]), ("cp", ["a", "b", "big", "other"]), ("mv", ["big", "new"]), ("mv", ["big", "b"]), ("mv", ["a", "b", "big", "other"]), ("mv", ["big", "full"]), ("mv", ["dir", "other"]), ("rm", ["-f", "a", "big"]), ("rm", ["-rf", "dir", "b"]), ("rm", ["-rf", "dlink"]),
         ("mkdir", ["-p", "new/x/y"]), ("ln", ["-s", "a", "new"]), ("ln", ["a", "new"]), ("ln", ["-sfn", "b", "link"]), ("ln", ["-sf", "b", "link"]), ("ln", ["-sfn", "other", "dlink"]), ("touch", ["new", "a"]), ("chmod", ["755", "a", "b"]), ("tee", ["new", "b"]), ("tee", ["-a", "b"]), ("mktemp", ["./tXXXXXX"])]
if FAR: CRASH = [("mv", ["dir", "far"]), ("mv", ["big", "far"]), ("mv", ["a", "far"]), ("mv", ["a", "hard", "big", "far"]), ("mv", ["-T", "full", "far/new"]), ("cp", ["-a", "dir", "new"]), ("cp", ["-r", "dir", "full", "far"]), ("cp", ["-pf", "ro", "b"]), ("cp", ["--remove-destination", "a", "b"])]
CALLS = "mknodat,fchownat,fsetxattr,open,openat,creat,read,write,close,rename,renameat,renameat2,unlink,unlinkat,rmdir,mkdir,mkdirat,link,linkat,symlink,symlinkat,chmod,fchmodat,fchmodat2,fchmod,copy_file_range,ioctl,utimensat,ftruncate,getdents64,fchown,umask,execve"
def crash_one(a):
    both = lambda d, began: tree(d, began, far_of(d) if FAR else None)
    def gone(d):
        wipe(d)
        if FAR: wipe(far_of(d))
    ours, orig, base, t, args = a; top = tempfile.mkdtemp(prefix="bt-crash-", dir=base); os.mkdir(top + "/in"); w = top + "/in/w"; out = []; kills = {}
    before = None
    for who, b in (("gnu", f"{orig}/{t}"), ("ours", ours)):
        os.mkdir(w); setup(w, random.Random(1)); before = both(w, time.time()); log = top + "/log"
        env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        subprocess.run([STRACE, "-f", "-o", log, "-e", "trace=" + CALLS, "bash", "-c", f'exec -a {t} {b} "$@"', "_"] + args, cwd=w, env=env, input=b"to every place\n", capture_output=True); done = both(w, time.time()); gone(w)
        lines = open(log).read().split(f'execve("{b}"')[-1].count("\n"); skip = open(log).read().count("\n") - lines; states = set(); allcalls = [re.sub(r"^\d+ +", "", l).split("(")[0] for l in open(log)]
        seen = collections.Counter()
        for i, call in enumerate(allcalls):
            if not re.fullmatch(r"[a-z_0-9]+", call): continue
            seen[call] += 1
            if i < skip: continue
            for when in ("before", "after"):
                os.mkdir(w); setup(w, random.Random(1))
                inj = f"inject={call}:{'error=EINTR:' if False else ''}signal=KILL:when={seen[call]}" if when == "after" else f"inject={call}:retval=0:signal=KILL:when={seen[call]}"
                subprocess.run([STRACE, "-f", "-o", "/dev/null", "-e", "trace=" + CALLS, "-e", inj, "bash", "-c", f'exec -a {t} {b} "$@"', "_"] + args, cwd=w, env=env, input=b"to every place\n", capture_output=True); now = both(w, time.time()); gone(w)
                kills[who] = kills.get(who, 0) + 1
                full = 8 if FAR else 7; have = {e[-1] for e in now.values() if len(e) == full}
                doomed = {"cp": {args[-1]}, "rm": set(args), "tee": set(args), "mv": {args[-1]}}.get(t, set())
                for k, e in before.items():
                    if len(e) == full and e[-1] not in have and not any(k == x or k.startswith(x + "/") for x in doomed): out.append(f"{who} {t} {args}: killed {when} {call} #{seen[call]}: {k} is lost")
                extra = [k for k in now if k not in before and k not in done]
                state = tuple(sorted((k, tuple(map(str, e[:1] + e[4:]))) for k, e in now.items() if before.get(k) != e)) + tuple(sorted(k for k in before if k not in now))
                if extra and t != "mktemp": states.add(("extra",) + tuple(re.sub(r"Cu\w{6}", "Cu*", x) for x in extra))
                state = tuple((re.sub(r"Cu\w{6}", "Cu*", k[0]), k[1]) if isinstance(k, tuple) else k for k in state)
                states.add(state)
        kills[who + " states"] = states
    new = [s for s in kills["ours states"] if s not in kills["gnu states"]]
    wipe(top); return t, args, kills["gnu"], kills["ours"], out, new

def lookups(ours, orig):
    """As root: which of two programs starts, and what may be read, when the real and the effective user differ."""
    d = tempfile.mkdtemp(prefix="bt-who-", dir="/var/tmp"); os.chmod(d, 0o755); n = 0; bad = []
    def put(p, text, own, mode): open(p, "w").write(text); os.chmod(p, mode); os.chown(p, own, own)
    for f, own, mode, its, may in (("root", 0, 0o700, 0, 0o755), ("mine", NOBODY, 0o700, NOBODY, 0o755), ("pub", 0, 0o755, 0, 0o755), ("x-root", 0, 0o755, 0, 0o700), ("x-mine", 0, 0o755, NOBODY, 0o700), ("x-none", 0, 0o755, 0, 0o644)):
        os.mkdir(f"{d}/{f}"); put(f"{d}/{f}/tool", f"#!/bin/sh\necho from {f}\n", its, may); os.mkdir(f"{d}/{f}/in"); os.chmod(f"{d}/{f}", mode); os.chown(f"{d}/{f}", own, own)
    calls = [(t, a, p) for p in ("root:pub", "mine:pub", "root:mine:pub", "x-root:pub", "x-mine:pub", "x-root:x-mine:pub", "x-none:pub", "x-none", "x-root", "x-mine", "root", "mine", "gone") for t, a in (("env", ["tool"]), ("nice", ["tool"]), ("timeout", ["5", "tool"]), ("timeout", ["5", "gone"]))]
    calls += [(t, a + [f"{d}/{x}/tool"], "pub") for x in ("root", "mine", "x-root", "x-mine", "x-none") for t, a in (("env", []), ("nice", []), ("timeout", ["5"]), ("cat", []), ("sort", []), ("wc", ["-c"]))]
    calls += [(t, a + [f"{d}/{x}/in" + e], "pub") for x in ("root", "mine") for e in ("", "/", "/.", "/..") for t, a in (("realpath", []), ("realpath", ["-e"]), ("readlink", ["-f"]))]
    def go(exe, t, a, p, ids):
        r = subprocess.run([t] + a, executable=exe, stdin=subprocess.DEVNULL, capture_output=True, env={"PATH": ":".join(f"{d}/{x}" for x in p.split(":")), "LC_ALL": "C"}, timeout=9, preexec_fn=lambda: (os.setgroups([]), os.setresgid(NOBODY, NOBODY, NOBODY), os.setresuid(*ids))); return r.returncode, r.stdout, r.stderr
    for ids in ((0, 0, 0), (NOBODY,) * 3, (0, NOBODY, NOBODY), (NOBODY, 0, 0)):
        for t, a, p in calls:
            g, o = go(f"{orig}/{t}", t, a, p, ids), go(ours, t, a, p, ids); n += 1
            if g != o: bad.append(([t] + a, p, f"real {ids[0]} effective {ids[1]}", g, o))
    subprocess.run(["rm", "-rf", d]); print("lookups", n, "differences", len(bad)); [print("  ", *x) for x in bad[:6]]

def cut_off(ours, orig):
    """Standard input that breaks off, a look at a file that fails, and a place in a file that can't be reached. None may pass for the end, for a yes or for the right place."""
    n = 0; bad = []
    def reset(text):
        """A connection that is reset. The system tells that only once."""
        s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(); c = socket.create_connection(s.getsockname()); k, _ = s.accept(); c.sendall(text); c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)); time.sleep(.03); c.close(); s.close(); time.sleep(.03); return k
    for t, a in (("sort", []), ("sort", ["-u"]), ("sort", ["-n"]), ("sort", ["-c"]), ("sort", ["-m"]), ("sha256sum", ["-c"]), ("md5sum", ["-c"]), ("cat", []), ("uniq", []), ("tr", ["a", "b"]), ("wc", ["-l"])):
        for text in (b"", b"a\nb\n", b"b\na\nhal"):
            if t in ("sort", "cat", "uniq") or text == b"": r = [subprocess.run([t] + a, executable=e, stdin=reset(text), capture_output=True, env={"LC_ALL": "C", "PATH": "/usr/bin"}) for e in (f"{orig}/{t}", ours)]
            else: continue
            n += 1; g, o = [(x.returncode, x.stdout, x.stderr) for x in r]
            # What was already in order isn't told apart from the failed read by `-c` in the same place.
            if g != o and not (t == "sort" and a == ["-c"] and g[0] and o[0]): bad.append((t, a, text, g, o))
    if shutil.which("strace"):
        with tempfile.TemporaryDirectory(prefix="bt-look-", dir="/dev/shm") as d:
            open(d + "/a", "w").write("x"); n += 1; r = subprocess.run([shutil.which("strace"), "-qq", "-o", "/dev/null", "-P", d + "/a", "-e", "trace=%file", "-e", "inject=lstat,newfstatat,stat:error=EIO", ours, "rm", "-i", d + "/a"], input=b"n\n", capture_output=True, env={"LC_ALL": "C", "PATH": "/none"})
            if r.returncode == 0 or not os.path.exists(d + "/a"): bad.append(("rm", ["-i"], "the look fails", r.returncode, r.stderr, os.path.exists(d + "/a")))
            # At a terminal a file nobody may write to needs a question, too, and when the look at it fails it stays.
            open(d + "/ro", "w").write("x"); os.chmod(d + "/ro", 0o444); os.chmod(d, 0o755); os.chown(d, NOBODY, NOBODY) if os.getuid() == 0 else None
            for args in (["ro"], ["-r", "ro"]):
                m, t = os.openpty(); os.write(m, b"n\n"); n += 1
                r = subprocess.run([shutil.which("strace"), "-qq", "-o", "/dev/null", "-e", "trace=%file", "-e", "inject=lstat,newfstatat,stat:error=EIO", ours, "rm"] + args, cwd=d, stdin=t, capture_output=True, env={"LC_ALL": "C", "PATH": "/none"}, preexec_fn=(lambda: (os.setgroups([]), os.setresgid(*[NOBODY] * 3), os.setresuid(*[NOBODY] * 3))) if os.getuid() == 0 else None); os.close(m); os.close(t)
                if r.returncode == 0 or not os.path.exists(d + "/ro"): bad.append(("rm", args, "at a terminal the look fails", r.returncode, r.stderr[-90:]))
            # Some sandboxes refuse to say what the effective user may do. Commands start all the same.
            for t, a in (("env", ["true"]), ("nice", ["true"]), ("timeout", ["5", "true"]), ("env", ["/usr/bin/true"]), ("env", ["gone"]), ("timeout", ["5", "gone"]), ("nice", [d + "/ro"])):
                r = [subprocess.run([shutil.which("strace"), "-qq", "-f", "-o", "/dev/null", "-e", "trace=faccessat2", "-e", "inject=faccessat2:error=EPERM", *e, *a], capture_output=True, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}) for e in ([f"{orig}/{t}"], [ours, t])]; n += 1
                g, o = [(x.returncode, x.stdout, x.stderr.replace(orig.encode() + b"/", b"")) for x in r]
                if g != o: bad.append((t, a, "faccessat2 refused", g, o))
            open(d + "/t", "w").write("".join(f"line {i}\n" for i in range(9000)))
            for t, a in (("head", ["-n", "-5"]), ("head", ["-c", "-5"]), ("tail", ["-n", "5"]), ("tail", ["-c", "9"]), ("tail", ["-n", "+5"]), ("wc", ["-c"]), ("sort", [])):
                for when in range(1, 5):
                    go = lambda *how: subprocess.run([shutil.which("strace"), "-qq", "-o", "/dev/null", "-e", "trace=lseek", *how, ours, t] + a + [d + "/t"], capture_output=True, env={"LC_ALL": "C", "PATH": "/none"}); n += 1
                    good, r = go(), go("-e", f"inject=lseek:error=EIO:when={when}")
                    if r.returncode == 0 and r.stdout != good.stdout: bad.append((t, a, f"seek {when} fails", "status 0 and the wrong lines"))
    print("cut off", n, "differences", len(bad)); [print("  ", *x) for x in bad[:6]]

def guard(ours, seconds):
    """Nothing here needs the original. Every line says what was tried and how often it went wrong."""
    import ctypes, threading; libc = ctypes.CDLL(None, use_errno=True); bad = 0
    top = tempfile.mkdtemp(prefix="bt-guard-"); os.mkdir(top + "/bin"); [os.symlink(ours, f"{top}/bin/{t}") for t in ("cp", "mv", "rm", "chmod", "mkdir", "ln")]; go = lambda t, *a, **k: subprocess.run([t, *a], executable=ours, cwd=top, capture_output=True, env={"LC_ALL": "C", "PATH": "/none"}, **k)
    def told(what, n, wrong): nonlocal bad; bad += len(wrong); print(f"{what}: {n} tries, {len(wrong)} wrong"); [print("  ", x) for x in wrong[:5]]
    # Names that nobody else gets: many at once, and where the first ones are taken, by files or by links that lead elsewhere.
    import concurrent.futures as cf
    os.mkdir(top + "/many"); open(top + "/mine", "w").write("keep"); wrong = []
    for a in ([], ["-d"]):
        with cf.ThreadPoolExecutor(30) as x: names = [p.stdout for p in x.map(lambda _: go("mktemp", *a, "many/t.XXX"), range(1500))]
        wrong += [f"{len(names) - len(set(names))} names of {a} came twice"] if len(set(names)) < len(names) else []
        call = "mkdir,mkdirat" if a else "openat,open"
        p = subprocess.run([STRACE, "-qq", "-o", top + "/log", "-e", "trace=" + call, "-e", f"inject={call}:error=EEXIST:when=1..4", ours, "mktemp", *a, "x.XXXXXX"], cwd=top, capture_output=True); calls = [l for l in open(top + "/log") if '"x.' in l]
        if p.returncode or len({l.split('"')[1] for l in calls}) < 2 or not a and any("O_EXCL" not in l or "O_CREAT" not in l for l in calls): wrong.append((a, p, calls))
    for x in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz":
        for y in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz":
            for z in "0123456789abcdefghijklmnopqrstuvwxyz": os.symlink("../mine" if z > "h" else "nowhere", f"{top}/many/l{x}{y}{z}")
    for _ in range(20):
        p = go("mktemp", "many/lXXX"); n = f"{top}/{p.stdout.decode().strip()}"
        if p.returncode == 0 and (os.path.islink(n) or os.stat(n).st_mode & 0o7777 != 0o600): wrong.append(("a link was taken", n))
    if open(top + "/mine").read() != "keep" or os.path.exists(top + "/many/nowhere"): wrong.append("something was written through a link")
    told("mktemp, names nobody else has", 3022, wrong); shutil.rmtree(top + "/many")
    # No name for a file, whatever links or slashes lead to it, may put a link to itself in its place.
    wrong = []; os.mkdir(top + "/same"); tries = 0
    for opt in (["-sf"], ["-srf"], ["-sfn"], ["-sfT"], ["-f"], ["-fL"], ["-sfr", "-n"]):
        for name in ("a", "a/", "./a", "a//", "a/.", "la", "la/", "dir/../a", "ld/../a/", "lla"):
            for to in ([], ["a"], ["a/"], ["./a"], ["."], ["dir/.."], ["ld/.."]):
                shutil.rmtree(top + "/same"); os.makedirs(top + "/same/dir"); open(top + "/same/a", "w").write("keep"); [os.symlink(x, f"{top}/same/{y}") for x, y in (("a", "la"), ("la", "lla"), ("dir", "ld"))]
                subprocess.run(["ln", *opt, name, *to], executable=ours, cwd=top + "/same", capture_output=True); tries += 1
                if os.path.islink(top + "/same/a") or open(top + "/same/a").read() != "keep": wrong.append((opt, name, to))
    told("ln, a file that is its own target", tries, wrong)
    # What the disk refuses shows.
    wrong = [(a, e) for a in (["mine"], ["-d", "mine"], ["-f", "mine"]) for e in ("EIO", "ENOSPC", "EDQUOT") if subprocess.run([STRACE, "-qq", "-o", "/dev/null", "-e", "trace=fsync,fdatasync,syncfs", "-e", f"inject=fsync,fdatasync,syncfs:error={e}", ours, "sync", *a], cwd=top, capture_output=True).returncode != 1]
    told("sync, a write that fails", 9, wrong)
    # A target goes only once the new file is there.
    wrong = []; tries = 0; far = tempfile.mkdtemp(prefix="bt-guard-far-", dir="/dev/shm" if not top.startswith("/dev/shm") else os.path.expanduser("~")); open(far + "/f", "w").write("far"); os.mkfifo(far + "/p"); os.symlink("f", far + "/lf"); apart = os.stat(far).st_dev != os.stat(top).st_dev
    for args, fails in [(["cp", o, *x, n, "a"], None) for o in ("-lr", "-lpr", "-lR") for x in ([], ["-f"], ["-T"], ["--remove-destination"]) for n in ("b", "nope")] + [(["cp", *x, "ld", "a"], None) for x in (["-lr"], ["-lpr"], ["-l"], ["-lrL"], ["-s"])] + [
            (["cp", "--remove-destination", "gone", "a"], "openat"), (["cp", "-l", "--remove-destination", "c", "a"], "linkat"), (["cp", "-lf", "c", "a"], "linkat"), (["cp", "-sf", "c", "a"], "symlinkat"), (["cp", "-dT", "ld", "a"], "symlinkat"), (["cp", "-dRT", "pipe", "a"], "mknodat"), (["ln", "-sf", "c", "a"], "symlinkat"), (["ln", "-f", "c", "a"], "linkat")] + (
            [(["cp", "-l", "--remove-destination", far + "/f", "a"], None), (["cp", "-lf", far + "/f", "a"], None), (["mv", far + "/lf", "a"], "symlinkat"), (["mv", far + "/p", "a"], "mknodat")] if apart else []):
        shutil.rmtree(top + "/same"); os.makedirs(top + "/same/d"); [open(f"{top}/same/{n}", "w").write(t) for n, t in (("a", "keep"), ("c", "other"), ("gone", "other"))]; [os.symlink(x, f"{top}/same/{n}") for n, x in (("b", "d"), ("nope", "nowhere"), ("ld", "c"))]; os.mkfifo(top + "/same/pipe")
        hit = ["-e", "trace=" + fails, "-e", f"inject={fails}:error=ENOSPC"] if fails and fails != "openat" else ["-e", "trace=openat", "-P", "gone", "-e", "inject=openat:error=EACCES"] if fails else []
        p = subprocess.run([STRACE, "-qq", "-o", "/dev/null", *hit, f"{top}/bin/{args[0]}", *args[1:]] if hit else args, executable=None if hit else ours, cwd=top + "/same", capture_output=True); tries += 1; a = top + "/same/a"
        if p.returncode != 1 or os.path.islink(a) or not os.path.isfile(a) or open(a).read() != "keep" or any(x.startswith("Cu") for x in os.listdir(top + "/same")): wrong.append((args, fails, p.returncode, p.stderr))
    told("cp, mv and ln, a target that can't be replaced", tries, wrong); shutil.rmtree(far)
    # A language is named only for what is written in it. Elsewhere the answer is text, and never another language.
    texts = {"import { a } from './a';\n\nexport const A = () => <div/>;\n": "JavaScript", "import type { B } from \"b\";\nimport c from \"c\";\nexport interface D { e: string }\n": "JavaScript", "package Foo::Bar;\nuse strict;\nuse warnings;\nsub new {\n  my $self = shift;\n}\n1;\n": "Perl5",
             "package foo;\n\nuse strict;\nour $VERSION = '1';\nsub a {\n}\n1;\n": "Perl5", "package a.b;\n\nimport java.util.List;\n\npublic class A {\n}\n": "Java", "#include <vector>\n\nnamespace a {\nclass B {\n public:\n  int c;\n};\n}\n": "C++", "#include <stdio.h>\n#define A 1\nint main(void) {\n}\n": "C source",
             "#import <Foundation/Foundation.h>\n@interface A : NSObject\n@end\n": "Objective-C", "import os\nfrom a import b\n\ndef c(d):\n    return d\n": "Python", "import Foundation\n\nstruct A {\n  func b() {\n  }\n}\n": "ASCII text", "package a.b\n\nimport c.D\n\nclass E {\n  fun f() {}\n}\n": "ASCII text",
             "package main\n\nimport \"fmt\"\n\nfunc main() {\n}\n": "ASCII text", "use std::io;\n\nfn main() {\n}\n": "ASCII text", "# A\n\n```js\nimport a from 'b';\nexport default a;\nmodule.exports = a;\n```\n": "ASCII text", "on:\n  push:\njobs:\n  a:\n    run: |\n      const a = require('b');\n      console.log(a);\n": "ASCII text",
             "Hello:\n\tthis is only a letter.\nYours:\n\tme\n": "ASCII text", "import one day, and then\nfrom here on, import nothing.\n": "ASCII text", "G" + "x" * 187 + "G" + "x" * 187 + "G" + "x" * 200 + "\n": "ASCII text"}
    wrong = []
    for text, want in texts.items():
        open(top + "/text", "w").write(text); p = go("file", "-b", "text")
        if p.returncode or not p.stdout.decode().startswith(want): wrong.append((text[:40], want, p.stdout, p.stderr[:80]))
    told("file, the language of a text", len(texts), wrong)
    # A folder in the tree and a link to one outside change places all the time.
    os.makedirs(top + "/out/sub"); open(top + "/out/key", "w").write("secret"); open(top + "/out/sub/key2", "w").write("secret"); os.chmod(top + "/out/key", 0o600); os.chmod(top + "/out/sub", 0o700); os.chmod(top + "/out", 0o700)
    def tree():
        go("rm", "-rf", "t") if os.path.lexists(top + "/t") else None
        os.makedirs(top + "/t/a/b"); [open(f"{top}/t/a/{i}", "w").write("open") for i in range(30)]; [open(f"{top}/t/a/b/{i}", "w").write("open") for i in range(5)]
        if not os.path.lexists(top + "/t/z"): os.symlink("../out", top + "/t/z")
    stop = False; swaps = 0
    def swap():
        nonlocal swaps
        a, b = (top + "/t/a").encode(), (top + "/t/z").encode()
        while not stop: swaps += libc.renameat2(-100, a, -100, b, 2) == 0
    seen = lambda: (oct(os.lstat(top + "/out").st_mode), oct(os.lstat(top + "/out/key").st_mode), oct(os.lstat(top + "/out/sub").st_mode), sorted(os.listdir(top + "/out")), os.listdir(top + "/out/sub"), open(top + "/out/key").read())
    before = seen(); who = threading.Thread(target=swap); tree(); who.start()
    for args in (["chmod", "-R", "777", "t"], ["chmod", "-R", "a+rwx,o+t", "t"], ["cp", "-r", "t", "copy"], ["cp", "-a", "t", "copy"], ["mv", "t", "/dev/shm/bt-guard-moved"], ["rm", "-rf", "t"]):
        end = time.time() + seconds / 6; n = 0; wrong = []
        while time.time() < end:
            if not os.path.isdir(top + "/t"): tree()
            p = go(*args); n += 1
            if seen() != before: wrong.append((args, seen())); break
            for c in (top + "/copy", "/dev/shm/bt-guard-moved"):
                for root, ds, fs in os.walk(c):
                    for f in fs:
                        q = os.path.join(root, f)
                        if not os.path.islink(q) and open(q).read() == "secret": wrong.append((args, q))
                shutil.rmtree(c, ignore_errors=True)
        told(" ".join(args), n, wrong)
    stop = True; who.join(); print("swapped", swaps, "times"); shutil.rmtree(top + "/t", ignore_errors=True)
    # Many levels, first with room for few open files and then with none to spare.
    deep = top + "/deep"; os.mkdir(deep); at = os.open(deep, os.O_RDONLY)
    for i in range(900): os.mkdir("d", dir_fd=at); b = os.open("d", os.O_RDONLY, dir_fd=at); os.close(at); at = b
    f = os.open("end", os.O_CREAT | os.O_WRONLY, dir_fd=at); os.write(f, b"bottom"); os.close(f); os.close(at); import resource; wrong = []; depth = lambda d: int(subprocess.run(["find", d, "-printf", "%d\n"], cwd=top, capture_output=True, text=True).stdout.split()[-1])
    few = lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (64, 4096)); none = lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    for args, how, status in ((["cp", "-a", "deep", "deep2"], few, 0), (["chmod", "-R", "u+rwx", "deep2"], few, 0), (["chmod", "-R", "u+rwx", "deep2"], none, 1), (["cp", "-a", "deep", "deep3"], none, 1), (["mv", "deep", "/dev/shm/bt-guard-moved"], none, 1), (["rm", "-rf", "deep2"], few, 0)):
        p = go(*args, preexec_fn=how)
        if p.returncode != status or b"blood" in p.stderr: wrong.append((args, how is few, p.returncode, p.stderr[-150:]))
        if depth("deep") != 901: wrong.append((args, "the source lost something"))
    told("900 levels", 6, wrong); shutil.rmtree("/dev/shm/bt-guard-moved", ignore_errors=True)
    # Somebody puts a file into a folder that `mv` has copied but not yet removed.
    os.makedirs(top + "/m/s"); open(top + "/m/s/old", "w").write("old"); wrong = []; far = tempfile.mkdtemp(prefix="bt-guard-", dir="/dev/shm")
    p = subprocess.Popen([STRACE, "-qq", "-o", "/dev/null", "-e", "trace=unlinkat", "-e", "inject=unlinkat:delay_enter=3000000:when=1", top + "/bin/mv", "m", far], cwd=top, stderr=subprocess.PIPE, env={"LC_ALL": "C", "PATH": os.environ["PATH"], "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH", "")}); time.sleep(1.5); open(top + "/m/s/new", "w").write("new"); err = p.communicate()[1]
    if not os.path.exists(top + "/m/s/new") or not os.path.exists(far + "/m/s/old") or p.returncode != 1: wrong.append((p.returncode, err, os.path.exists(top + "/m/s/new")))
    told("a file put in while mv works", 1, wrong); shutil.rmtree(far)
    # A disk that is full. Only a namespace of one's own can have one.
    script = """mount -t tmpfs -o size=300k,nr_inodes=40 none far || exit 77
$1/mv full far && exit 1; diff -r full keep || exit 2; $1/mv big far/big && exit 3; cmp big keep/big || exit 4; $1/cp -a full far/again && exit 5; $1/cp big far/x && exit 6
$1/rm -rf far/full far/big far/again far/x || exit 7; $1/mkdir far/many; $1/cp -r lots far/many && exit 8; $1/mv lots far && exit 9; test $(ls lots | wc -l) = 60 || exit 10; exit 0"""
    for d in ("far", "full/x", "lots"): os.makedirs(f"{top}/{d}")
    open(top + "/full/a", "wb").write(b"a" * 100000); open(top + "/full/x/b", "wb").write(b"b" * 250000); open(top + "/full/c", "w").write("c"); open(top + "/big", "wb").write(b"z" * 400000); shutil.copytree(top + "/full", top + "/keep"); [open(f"{top}/lots/{i}", "w") for i in range(60)]
    p = subprocess.run(["unshare", "-Urm", "sh", "-c", script.replace("diff -r full keep", "diff -r -x big full keep"), "_", top + "/bin"], cwd=top, capture_output=True, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}) if not shutil.copy(top + "/big", top + "/keep/big") is None else None
    told("a full disk", 8, [] if p.returncode == 0 else [(p.returncode, p.stderr[-300:])]); shutil.rmtree(top, ignore_errors=True); return bad

def faults(ours, limit):
    """Every system call of some calls fails once, with each of four errors. Whatever was lost must show in the status, and `mv` may lose nothing."""
    ns = os.getuid() == 0; top = tempfile.mkdtemp(prefix="bt-faults-", dir="/dev/shm" if ns else None); far = tempfile.mkdtemp(prefix="bt-faults-", dir=os.environ.get("BCORE_FAR") or "/dev/shm")
    closed = []
    def snap(p, meta=True):
        out = {}
        def one(q, rel):
            s = os.lstat(q); k = stat.S_IFMT(s.st_mode)
            if k == stat.S_IFREG and not s.st_mode & 0o400 or k == stat.S_IFDIR and s.st_mode & 0o500 != 0o500: closed.append((rel, oct(s.st_mode))); os.chmod(q, 0o700)
            body = os.readlink(q) if k == stat.S_IFLNK else hashlib.md5(open(q, "rb").read()).hexdigest() if k == stat.S_IFREG else ""
            x = {a: os.getxattr(q, a, follow_symlinks=False) for a in os.listxattr(q, follow_symlinks=False)} if k in (stat.S_IFREG, stat.S_IFDIR) else {}
            out[rel] = (k, body, oct(s.st_mode & 0o7777), s.st_mtime_ns == 10**18 + 123456789, s.st_nlink if k == stat.S_IFREG else 0, (s.st_uid, s.st_gid), tuple(x.items())) if meta else (k, body)
            if k == stat.S_IFDIR:
                for n in sorted(os.listdir(q)): one(q + "/" + n, rel + "/" + n)
        if os.path.lexists(p): one(p, "")
        return out
    def reset():
        for d in (top + "/s", top + "/d", far + "/d"): shutil.rmtree(d, ignore_errors=True)
        for d in (top, far): os.makedirs(d + "/d")
        s = top + "/s"; os.makedirs(s + "/t/sub/deep"); os.mkdir(s + "/t/closed")
        def w(n, b, m=0o644): open(s + "/" + n, "wb").write(b); os.chmod(s + "/" + n, m); os.utime(s + "/" + n, ns=(10**18, 10**18 + 123456789))
        w("t/a", b"alpha\n" * 50); w("t/sub/big", bytes(range(256)) * 1200, 0o600); w("t/sub/x", b"run", 0o4755); w("t/sub/deep/e", b""); w("t/closed/k", b"key", 0o640)
        with open(s + "/t/hole", "wb") as f: f.write(b"start"); f.seek(400000); f.write(b"end"); f.truncate(500000)
        os.link(s + "/t/a", s + "/t/sub/a2"); os.symlink("a", s + "/t/ln"); os.setxattr(s + "/t/a", "user.k", b"v"); os.chmod(s + "/t/closed", 0o700); os.mkfifo(s + "/t/pipe"); [os.utime(f"{s}/t/{q}", ns=(10**18, 10**18 + 123456789), follow_symlinks=False) for q in ("hole", "ln", "pipe", "sub/deep", "sub", "closed", "")]
        w("one", b"0123456789" * 9000, 0o640); w("two", b"second", 0o600); ns and [os.chown(s + "/" + q, 5, 6, follow_symlinks=False) or (q == "t/sub/x" and os.chmod(s + "/" + q, 0o4755)) for q in ("one", "t/a", "t/sub/x", "t/sub", "t/ln", "t/closed/k")]
        for d in (top + "/d", far + "/d"):
            open(d + "/old", "wb").write(b"old content"); os.makedirs(d + "/has/t"); open(d + "/has/t/a", "wb").write(b"OLD A")
    CASES = [ # name, args, place of the result (None: changed where it is)
     ("cp", "-a s/t FAR/new", "FAR/new"), ("cp", "-r s/t d/new", "d/new"), ("cp", "s/one FAR/new", "FAR/new"), ("cp", "-p s/one d/old", "d/old"), ("cp", "-pf s/one FAR/old", "FAR/old"), ("cp", "-a s/t d/has", "d/has"), ("cp", "-b s/one d/old", "d"), ("cp", "--remove-destination s/one FAR/old", "FAR/old"),
     ("mv", "s/t FAR/new", "FAR/new"), ("mv", "s/one FAR/new", "FAR/new"), ("mv", "s/one FAR/old", "FAR/old"), ("mv", "s/one s/two FAR", "FAR"), ("mv", "-b s/one FAR/old", "FAR"), ("mv", "s/t s/one FAR/has/t", "FAR/has/t"), ("mv", "s/t d/new", "d/new"), ("mv", "-b s/one d/old", "d"),
     ("rm", "-r s/t", "s"), ("rm", "-rf s/t s/one", "s"), ("chmod", "-R go-rwx,u+w s/t", "s"), ("mkdir", "-p -m 700 d/p/q/r", "d"), ("chmod", "-R 755 s/t", "s")]
    SKIP = {"execve", "exit_group", "exit", "arch_prctl", "set_tid_address", "rt_sigaction", "rt_sigprocmask", "brk", "munmap", "rt_sigreturn", "sched_getaffinity", "umask", "geteuid", "getuid", "poll"}
    env = {**os.environ, "LC_ALL": "C"}
    def go(tool, args, inject=None, log=None):
        c = [STRACE, "-qq", "-f", "-o", log or "/dev/null"] + (["-e", "trace=" + inject[0], "-e", f"inject={inject[0]}:error={inject[1]}:when={inject[2]}"] if inject else []) + [top + "/bin/" + tool] + args.replace("FAR", far + "/d").split()
        return subprocess.run(c, cwd=top, env=env, stdin=subprocess.DEVNULL, capture_output=True)
    os.mkdir(top + "/bin"); [os.symlink(ours, f"{top}/bin/{t}") for t in ("cp", "mv", "rm", "chmod", "mkdir")]
    runs = 0; wrong = collections.OrderedDict(); quiet = collections.Counter(); failed = 0; end = time.time() + limit; full = True
    jobs = []
    for ci, (tool, args, where) in enumerate(CASES):
        reset(); r = go(tool, args, None, top + "/log")
        assert r.returncode == 0, (tool, args, r.stderr)
        names = collections.Counter(m[1] for l in open(top + "/log") if (m := re.match(r"(?:\d+ +)?(\w+)\(", l))); p = where.replace("FAR", far + "/d"); p = p if p[0] == "/" else top + "/" + p
        ref = snap(p); jobs += [(ci, p, ref, n, k, e) for n, c in names.items() if n not in SKIP for k in range(1, c + 1) for e in (("ENOMEM",) if n in ("mmap", "mremap") else ("EIO", "ENOSPC", "EINTR", "EPERM"))]
    random.Random().shuffle(jobs); total = len(jobs); 
    def times(t): return t
    for ci, p, ref, name, k, err in jobs:
        if time.time() > end: full = False; break
        tool, args, where = CASES[ci]; reset(); src = snap(top + "/s"); r = go(tool, args, (name, err, k)); runs += 1
        say = lambda why: wrong.setdefault((tool, args, name, err, why), (k, r.returncode, r.stderr[-160:]))
        if r.returncode not in (0, 1): say(f"status {r.returncode}")
        failed += r.returncode != 0
        closed.clear(); now, got = snap(top + "/s"), snap(p)
        if closed: say(f"left closed {closed[0]}")
        if r.returncode == 0:
            a, b = times(got), times(ref)
            if a != b:
                diff = [(q, a.get(q), b.get(q)) for q in set(a) | set(b) if a.get(q) != b.get(q)]
                only_x = all(x and y and x[:-1] == y[:-1] for _, x, y in diff)
                if only_x and "-a" in args: quiet["xattr lost, cp -a says nothing, as GNU"] += 1
                elif err == "EPERM" and (name == "fchownat" and not ns or "attr" in name and b"not permitted" in r.stderr): quiet["not allowed, as GNU"] += 1
                else: say("status 0 but the result differs: " + str(diff[0])[:200])
        elif not r.stderr: say("failed without a word")
        if tool == "cp" and times(now) != times(src): say("cp changed the source")
        if tool == "mv":
            # Every file with its content must be somewhere.
            have = collections.Counter(v[1] for t in (snap(top + "/s"), snap(top + "/d"), snap(far + "/d")) for v in t.values())
            for q, v in src.items():
                if v[0] in (stat.S_IFREG, stat.S_IFLNK) and have[v[1]] < 1: say("LOST " + q)
            whole = lambda t: {q: v[1] for q, v in t.items() if v[0] == stat.S_IFREG}
            for part in ("/t", "/one", "/two"):
                if part[1:] in args.replace("s/", "").split() :
                    s0 = {q: v for q, v in whole(src).items() if (q + "/").startswith(part + "/")}; s1 = {q: v for q, v in whole(now).items() if (q + "/").startswith(part + "/")}
                    if s1 != s0:
                        # Something of it is gone, so all of it must be there.
                        h = collections.Counter(v[1] for t in (snap(top + "/d"), snap(far + "/d")) for v in t.values())
                        if any(h[v] < 1 for v in s0.values()): say("source removed before the copy was whole: " + part)
            if b"old content" and "-b" in args and r.returncode and hashlib.md5(b"old content").hexdigest() not in have: say("the old file is lost")
    print(f"{runs} of {len(jobs)} ({total} in all), {'all done' if full else 'time over'}; {failed} failed as they should; {dict(quiet)}; wrong {len(wrong)}")
    for k, v in list(wrong.items())[:40]: print("  ", k, v)
    shutil.rmtree(top); shutil.rmtree(far)
    return len(wrong)

ANSWERS = [b"y\n", b"y\n", b"y\n", b"n\n", b"n\n", b"Yes\n", b"\n", b" y\n", b"1\n"]

def ask_setup(d, seed):
    """A small folder with files of every kind, some of them closed for writing."""
    subprocess.run(["chmod", "-R", "u+rwx", d], stderr=subprocess.DEVNULL); shutil.rmtree(d, ignore_errors=True); os.makedirs(d); r = random.Random(seed); dirs = [d]; made = []
    for i in range(r.randrange(2, 9)):
        p = r.choice(dirs) + "/" + r.choice(["a", "b", "c d", "\u00e9", "-x", "f"]) + str(i); k = r.random(); made.append(p)
        if k < .2: os.mkdir(p); dirs.append(p)
        elif k < .3: os.symlink(r.choice(["a0", "gone"]), p)
        elif k < .37: os.mkfifo(p)
        else: open(p, "w").write(r.choice(["", "x"]))
    for p in made[::-1]:
        if os.getuid() == 0: os.lchown(p, NOBODY, NOBODY)
        if not os.path.islink(p) and r.random() < .35: os.chmod(p, 0o555 if os.path.isdir(p) else r.choice([0o444, 0o555, 0]))
    if os.getuid() == 0: os.chown(d, NOBODY, NOBODY)
    return [os.path.relpath(p, d) for p in made]

NOBODY = 65534
# Where the other locale isn't installed, the original speaks as in `C`, and bcore as in one of UTF-8.
LANGS = ["C", "C.UTF-8", "C.UTF-8"] + (["en_US.UTF-8", "C.UTF-8 LC_MESSAGES=en_US.UTF-8"] if b"en_US.utf8" in subprocess.run(["locale", "-a"], capture_output=True).stdout else [])
def ask_run(exe, args, d, how, text, lang, root, mixed=None):
    """The status, what was said, and how much of the input is left."""
    env = {"PATH": "/usr/bin:/bin", "LC_ALL" if lang in ("C", "C.UTF-8", "en_US.UTF-8") else "LANG": lang.split()[0]}; env.update(x.split("=") for x in lang.split()[1:]); typed = other = None
    if how == "terminal": typed, inp = pty.openpty(); os.write(typed, text + b"\x04" * 40)
    elif how == "file": other = d + ".in"; open(other, "wb").write(text); inp = os.open(other, os.O_RDONLY)
    elif how == "endless": other = subprocess.Popen(["yes"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); inp = os.dup(other.stdout.fileno()); other.stdout.close()
    else: inp, w = os.pipe(); os.write(w, text); os.close(w)
    who = dict(user=NOBODY, group=NOBODY, extra_groups=[]) if os.getuid() == 0 and not root else {}
    if mixed: who = dict(preexec_fn=lambda: (os.setgroups([]), os.setresgid(NOBODY, NOBODY, NOBODY), os.setresuid(*mixed)))
    p = subprocess.Popen(args, executable=exe, cwd=d, stdin=inp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, **who)
    try: said = p.communicate(timeout=4)[0]; status = p.returncode
    except subprocess.TimeoutExpired: p.kill(); said = p.communicate()[0]; status = "never ends"
    left = os.lseek(inp, 0, 1) if how == "file" else os.read(inp, 9999) if how == "pipe" else None; os.close(inp)
    if typed is not None: os.close(typed)
    if how == "endless": other.kill(); other.wait()
    return status, said, left

def ask(a):
    ours, orig, secs, base, seed, more = a; r = random.Random(seed); end = time.time() + secs; n = 0; bad = []; top = tempfile.mkdtemp(prefix="bt-ask-", dir=base); os.chmod(top, 0o755); w = top + "/w"
    while time.time() < end:
        s = r.random(); names = ask_setup(w, s); how = r.choice(["terminal", "terminal", "pipe", "file", "endless"]); text = b"".join(r.choices(ANSWERS + ([b"\x04"] * 2 if how == "terminal" else []), k=r.randrange(9))) + r.choice([b"", b"", b"y"])
        # Root itself finds nothing closed for writing. It would remove the other owner's files, which all runs share.
        root = os.getuid() == 0 and r.random() < .4; mixed = r.choice([(0, NOBODY, NOBODY), (NOBODY, 0, 0)]) if os.getuid() == 0 and not root and r.random() < .2 else None; near = [x for x in more if not (root or mixed) or "/still/" in x]
        args = [r.choice(["rm", "rm", "/usr/bin/rm", "./x/rm"])] + r.choice([["-i"], ["-i"], ["-i"], [], [], ["-r"], ["-ri"], ["-f"], ["-if"], ["-fi"], ["-I"], ["-rf"], ["-d"]]) + ["--"]
        args += r.choices(names * 3 + near * (2 if r.random() < .5 else 0) + ["gone", "gone/x", names[0] + "/x", names[-1] + "/", ".", "", "a\nb"], k=r.choice([1, 2, 3, 4, 5]))
        tool = "rm"
        if r.random() < .25: tool = "mv"; args = ["mv"] + r.choice([[], [], [], ["-f"]]) + ["--"] + [r.choice(names), r.choice(names + ["new"])]
        lang = r.choice(LANGS); res = []
        for exe in (f"{orig}/{tool}", ours): ask_setup(w, s); o = ask_run(exe, args, w, how, text, lang, root, mixed); res.append((o, sorted(os.path.relpath(os.path.join(x, f), w) for x, ds, fs in os.walk(w) for f in ds + fs)))
        n += 1
        if res[0] != res[1]: bad.append((args, how, text, lang + (" as root" if root else f" as {mixed}" if mixed else ""), *res))
    ask_setup(w, 0); shutil.rmtree(top); return n, bad

def rights(ours, limit):
    """Every system call of the tools that change rights fails once, with each of three errors. The program they start may then only run if it has exactly the rights that were asked for."""
    top = tempfile.mkdtemp(prefix="bt-rights-", dir="/dev/shm"); subprocess.run(["mount", "-t", "tmpfs", "none", top], check=True); subprocess.run(["mount", "--make-private", top], check=True); ours = shutil.copy(ours, top + "/bcore")
    open(top + "/see", "w").write("""import ctypes, os, re, resource
    c = ctypes.CDLL(None); n = ctypes.c_int(); c.prctl(2, ctypes.byref(n))
    read = lambda p: open(p).read() if os.path.exists(p) else None
    print("RAN", os.getresuid(), os.getresgid(), sorted(os.getgroups()), os.getcwd(), sorted((a, b.replace("/sbin:/bin:", "")) for a, b in os.environ.items()), n.value, c.prctl(27, 0, 0, 0, 0), os.getpid() == int(os.readlink("/proc/self")))
    print([x for x in read("/proc/self/status").splitlines() if re.match("Cap|NoNew|Seccomp:|SigIgn|SigBlk", x)], [read("/proc/self/" + x) for x in ("uid_map", "gid_map", "setgroups", "timens_offsets")], [resource.getrlimit(x) for x in range(16)])
    for x in ("user", "cgroup", "ipc", "uts", "net", "pid", "mnt", "time"): print(x, os.readlink("/proc/self/ns/" + x) == os.environ.get("NS_" + x), end=" ")
    print(sorted(set(re.sub("[0-9]+", "", " ".join(x.split(" - ")[0].split(" ")[6:])) for x in read("/proc/self/mountinfo").splitlines())), len(read("/proc/net/dev").splitlines()))
    try: open("TOP/wrote", "w"); print("writes")
    except OSError as e: print(e.errno)
    """.replace("\n    ", "\n").replace("TOP", top))
    open(top + "/filter", "wb").write(struct.pack("<HBBI", 6, 0, 0, 0x7fff0000)); open(top + "/keep", "w"); os.chmod(top, 0o777)
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", **{"NS_" + x: os.readlink("/proc/self/ns/" + x) for x in ("user", "cgroup", "ipc", "uts", "net", "pid", "mnt", "time")}}
    near = [subprocess.Popen(["/usr/bin/unshare", *w, "sleep", "600"], cwd="/usr", env={"A": "b", **env}) for w in (["-munipC", "-f", "--kill-child"], ["-Urmunp", "-f", "--kill-child"])]; time.sleep(.5)
    inner = [open(f"/proc/{p.pid}/task/{p.pid}/children").read().split()[0] for p in near]
    CASES = ["unshare -m -u -i -n -p -C -T -f --mount-proc --propagation slave --monotonic 5", "unshare -U -r -m -n --keep-caps", "unshare --map-users 0:0:10 --map-groups 0:0:10 --map-user 2 -S 3 -G 4 -f -p --kill-child", "unshare --uts=KEEP -m -R / -w /tmp", "unshare --pid=KEEP -f -G 5", "unshare -U --setgroups deny --map-user 7", "unshare -c --user=KEEP -n",
             "setpriv --reuid 1 --regid 2 --clear-groups", "setpriv --reuid 1 --regid 2 --groups 3,4 --nnp --inh-caps -all --bounding-set -sys_admin,-net_raw", "setpriv --reuid daemon --regid 2 --init-groups --inh-caps +net_raw --ambient-caps +net_raw --securebits +noroot,+keep_caps_locked --pdeathsig TERM", "setpriv --landlock-access fs:write-file --landlock-rule path-beneath:write-file:/tmp --seccomp-filter TOP/filter --reset-env", "setpriv --ruid 1 --egid 5 --keep-groups",
             "nsenter -t ONE -a", "nsenter -t TWO -a -e", "nsenter -t TWO -U -m -u -p -r -w -S 0 -G 0 --keep-caps", "nsenter -t ONE -n -m -W/tmp -S 1 -G 2", "nsenter -t TWO -U -S follow -G follow", "nsenter -t TWO -n -U --preserve-credentials",
             "prlimit -n100:200 -u50: -c0", "chroot --userspec 1:2 --groups 3 /", "chroot --userspec daemon /"]
    member = next((l.rstrip().split(":")[3].split(",")[0] for l in open("/etc/group") if l.rstrip()[-1:] not in ":"), "daemon"); CASES[:] = [c.replace("daemon", member) for c in CASES]
    def go(k, inject=None, log="/dev/null"):
        keep = f"{top}/keep{threading.get_ident()}"; open(keep, "w")
        words = CASES[k].replace("KEEP", keep).replace("TOP", top).replace("ONE", inner[0]).replace("TWO", inner[1]).split()
        try: return subprocess.run([STRACE, "-qq", "-f", "-b", "execve", "-o", log] + (["-e", "trace=" + inject[0], "-e", f"inject={inject[0]}:error={inject[1]}:when={inject[2]}"] if inject else []) + [top + "/bin/" + words[0], *words[1:], "/usr/bin/python3", "-I", "-S", top + "/see"], cwd="/", env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        except subprocess.TimeoutExpired: return None
        finally: subprocess.run(["umount", "-l", keep], capture_output=True)
    os.mkdir(top + "/bin"); [os.symlink(ours, f"{top}/bin/{t}") for t in ("unshare", "setpriv", "nsenter", "prlimit", "chroot")]
    try:
        jobs = []; refs = []; wrong = collections.OrderedDict(); ran = failed = 0
        for k, c in enumerate(CASES):
            r = go(k, None, top + "/log"); assert r.returncode == 0 and r.stdout[:3] == b"RAN", (c, r.returncode, r.stderr, r.stdout); refs.append(r.stdout); assert go(k).stdout == r.stdout, c
            names = collections.Counter(m[1] for l in open(top + "/log") if (m := re.match(r"(?:\d+ +)?(\w+)\(", l)))
            jobs += [(k, n, w, e) for n, count in names.items() if n not in ("execve", "exit_group", "exit", "arch_prctl", "set_tid_address", "brk", "munmap", "rt_sigreturn", "rt_sigaction", "rt_sigprocmask", "geteuid", "getuid", "getgid", "getegid", "getpid") for w in range(1, count + 1) for e in ("EPERM", "ENOSYS", "EINTR")]
        random.Random().shuffle(jobs); end = time.time() + limit
        with concurrent.futures.ThreadPoolExecutor(2 * len(os.sched_getaffinity(0))) as x: results = list(x.map(lambda j: (j, go(j[0], (j[1], j[3], j[2]))) if time.time() < end else (j, False), jobs))
        for (k, n, w, e), r in results:
            if r is False: continue
            ran += 1; say = lambda why: wrong.setdefault((CASES[k], n, why), (w, e, r and r.stderr[-200:], r and r.stdout[:900]))
            if r is None: say("hangs")
            elif b"RAN" in r.stdout:
                if r.stdout != refs[k]: say("RAN WITH OTHER RIGHTS")
            else:
                failed += 1
                if r.returncode == 0: say("status 0, but nothing ran")
                elif not r.stderr: say(f"status {r.returncode} without a word")
        print(f"rights: {ran} of {len(jobs)} runs, {failed} ended before the program, {len(wrong)} wrong")
        for (c, n, why), (w, e, err, out) in list(wrong.items())[:12]: print(f"  {c}: {n} number {w} {e}: {why} {err}"); print("    ", next(((a, b) for a, b in zip((out or b"").split(b", "), refs[CASES.index(c)].split(b", ")) if a != b), "") if "OTHER" in why else "")
        return wrong
    finally:
        [p.kill() for p in near]; subprocess.run(["umount", "-l", top]); shutil.rmtree(top, ignore_errors=True)


def archives(ours, limit, seed):
    """Zip files made to do harm, and damaged ones: nothing may appear outside of the folder they are unpacked to, and nothing may crash or hang. Then what one side packs the other has to unpack."""
    import zipfile, zlib
    r = random.Random(seed); base = tempfile.mkdtemp(prefix="bt-zip-", dir="/dev/shm"); b = base + "/bin"; os.mkdir(b); [os.symlink(ours, f"{b}/{t}") for t in ("zip", "unzip", "zipinfo", "funzip")]
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "TZ": "UTC"}; end = time.time() + limit; count = collections.Counter(); wrong = collections.OrderedDict(); real = shutil.which("unzip", path="/usr/bin") and shutil.which("zip", path="/usr/bin")
    def run(tool, *args, cwd=None, binary=None, **kw):
        try: p = subprocess.run([binary or f"{b}/{tool}", *args], cwd=cwd or base, env=env, capture_output=True, timeout=10, start_new_session=True, **{"stdin": subprocess.DEVNULL, **kw} if "input" not in kw else kw)
        except subprocess.TimeoutExpired: return None
        return p
    def tree(d):
        out = {}
        for a, ds, fs in os.walk(d):
            for n in ds + fs:
                p = a + "/" + n; s = os.lstat(p); k = stat.S_IFMT(s.st_mode); out[p[len(d):]] = (oct(s.st_mode), os.readlink(p) if k == stat.S_IFLNK else open(p, "rb").read() if k == stat.S_IFREG else "", s.st_mtime // 2 if k == stat.S_IFREG else 0)
        return out
    def evil():
        """An archive of entries that no honest program writes."""
        names = ["a", "b", "l", "d/", "d/x", "l/x", "l/", "d/l", "d/l/y", "../up", "../../up", "a/../../up", "/abs", base + "/outside/abs", "//x", "./", ".", "..", "../", "l/../../up", "\\up", "a\0b", "a\nb", "\x1b[2J", "", "n" * 300, "q/" * 40 + "f", "é", "d", "l/l", "x;1", "-o", "~"]
        out = b""; cd = b""; n = r.randrange(1, 7)
        for _ in range(n):
            name = r.choice(names).encode(); link = r.random() < .35; data = r.choice(["..", "../..", "/etc", base + "/outside", "a", "l", ".", "d", "/", "../outside", "x" * 5000, ""]).encode() if link else r.choice([b"", b"data", b"z" * 70000, r.randbytes(50)]); m = r.choice([0, 8, 8, 8, 9, 12, 99])
            z = zlib.compressobj(6, 8, -15); body = z.compress(data) + z.flush() if m == 8 else data; crc = zlib.crc32(data) if r.random() < .9 else r.getrandbits(32); cs, us = (len(body), len(data)) if r.random() < .9 else (r.choice([0, 5, len(body) + 3, 0xffffffff, 0xfffffffe]), r.choice([0, 3, len(data) + 9, 0xffffffff])); fl = r.choice([0, 0, 0, 0, 8, 1, 0x800, 9]); at = len(out) if r.random() < .93 else r.choice([0, 7, 10**9, 0xffffffff])
            ln = name if r.random() < .93 else b"other"; extra = b"" if r.random() < .7 else r.choice([struct.pack("<HHQQQ", 1, 24, r.getrandbits(64), r.getrandbits(40), r.getrandbits(40)), b"UT\x05\0\3" + r.randbytes(4), r.randbytes(r.randrange(20)), b"\1\0\xff\xff", b"up\x09\0\1" + struct.pack("<I", zlib.crc32(name)) + b"../u"])
            out += struct.pack("<IHHHHHIIIHH", 0x04034b50, 20, fl, m, 0x30e5, 0x5865, crc, cs, us, len(ln), 0) + ln + body; attr = (0o120777 if link else r.choice([0o100644, 0o104755, 0o40755, 0o10644, 0o20666, 0])) << 16
            cd += struct.pack("<IHHHHHHIIIHHHHHII", 0x02014b50, r.choice([0x31e, 0x31e, 0x14]), 20, fl, m, 0x30e5, 0x5865, crc, cs, us, len(name), len(extra), 0, 0, 0, attr, at) + name + extra
        n = n if r.random() < .95 else r.choice([0, 1, 65535]); return out + cd + struct.pack("<IHHHHIIH", 0x06054b50, 0, 0, n, n, len(cd) if r.random() < .97 else r.getrandbits(32), len(out) if r.random() < .97 else r.getrandbits(32), 0)
    def honest():
        d = base + "/s"; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
        for k in range(r.randrange(1, 9)):
            n = "/".join(r.choice(["a", "b", "é", "sp ace", "c.txt", "D"]) for _ in range(r.randrange(1, 4))) + str(k); os.makedirs(os.path.dirname(f"{d}/{n}"), exist_ok=True); kind = r.random()
            if kind < .15: os.symlink(r.choice(["a", "/nope", "../x"]), f"{d}/{n}")
            elif kind < .25: os.mkdir(f"{d}/{n}")
            else: open(f"{d}/{n}", "wb").write(r.choice([b"", b"x\n", b"ab\n" * r.randrange(9000), r.randbytes(r.randrange(70000)), bytes(r.randrange(200000)), open(__file__, "rb").read()[:r.randrange(90000)]])); os.chmod(f"{d}/{n}", r.choice([0o644, 0o755, 0o600, 0o444])); os.utime(f"{d}/{n}", (1.7e9 + r.randrange(10**7), 1.7e9 + r.randrange(10**7)))
        return d
    os.mkdir(base + "/outside"); open(base + "/outside/keep", "w").write("mine")
    rest = lambda: [(os.stat(x).st_mode, os.stat(x).st_uid, os.stat(x).st_mtime_ns) for x in ("/", "/etc")]; calm = rest()
    try:
        while time.time() < end:
            if rest() != calm: wrong.setdefault(("the rights or times of / or /etc", "changed"), calm); calm = rest()
            seen = None
            if r.random() < .75:
                d = evil() if r.random() < .6 or seen is None and count["packed"] == 0 else bytearray(good)
                if isinstance(d, bytearray):
                    for _ in range(r.choice([1, 1, 2, 5])):
                        k = r.randrange(len(d)) if r.random() < .5 else max(0, len(d) - r.randrange(1, 300)); what = r.randrange(4)
                        if what == 0: d[k] = r.randrange(256)
                        elif what == 1: d = d[:k] or bytearray(b"P")
                        elif what == 2: d[k:k + 4] = struct.pack("<I", r.choice([0, 1, 0xffffffff, 0x7fffffff, len(d)]))
                        else: d[k:k] = r.randbytes(r.randrange(1, 30))
                z = base + "/z.zip"; open(z, "wb").write(d); shutil.rmtree(base + "/in", ignore_errors=True); os.makedirs(base + "/in/to"); before = {k: v for k, v in tree(base).items() if not k.startswith("/in/to")}; args = r.choice([["-o"], ["-o"], ["-oq"], ["-o", "-K"], ["-o", "-X"], ["-oj"], ["-oa"], ["-oB"], ["-n"], ["-oLL"], ["-o^"], ["-o", "-P", "x"]])
                calls = [("unzip", args + ["../../z"])] * r.choice([1, 1, 2]) + [("unzip", [r.choice(["-t", "-l", "-v", "-p", "-z", "-c"]), "../../z"]), ("zipinfo", ["../../z"]), ("funzip", ["../../z.zip"]), ("zip", ["-d", "../../z", "nosuch"])]
                for t, a in calls:
                    p = run(t, *a, cwd=base + "/in/to"); count["hostile"] += 1
                    why = "hangs" if p is None else f"died of signal {-p.returncode}" if p.returncode < 0 else "crashed" if p.returncode in (132, 134, 139) or b"panic" in p.stderr else None
                    if why is None and {k: v for k, v in tree(base).items() if not k.startswith("/in/to")} != before: why = "changed something outside"
                    if why and (t, why) not in wrong: wrong[t, why] = a; open(f"/tmp/bt-zip-{t}-{len(wrong)}.zip", "wb").write(d)
                [os.chmod(os.path.join(p, x), 0o700) for p, ds, _ in os.walk(base + "/in") for x in ds if not os.path.islink(os.path.join(p, x))]
            else:
                src = honest(); o = r.choice(["/usr/bin/", b + "/"]) if real else b + "/"; z = base + "/h.zip"; [os.path.exists(x) and os.remove(x) for x in (z,)]; opts = r.choice([[], ["-9"], ["-1"], ["-0"], ["-P", "x"], ["-X"]]) + ["-ry"]; names = ["."]
                out = open(z, "wb") if r.random() < .3 else None; p = run("zip", "-q", *opts, "-" if out else z, *names, cwd=src, binary=o + "zip") if not out else subprocess.run([o + "zip", "-q", *opts, "-", "."], cwd=src, env=env, stdout=out, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL); out and out.close(); good = open(z, "rb").read(); count["packed"] += 1
                if p is None or p.returncode: wrong.setdefault(("zip", "fails"), (opts, p and (p.returncode, p.stdout, p.stderr))); continue
                for u in ([b + "/", "/usr/bin/"] if real else [b + "/"]):
                    t = base + "/t"; shutil.rmtree(t, ignore_errors=True); p = run("unzip", "-qo", "-P", "x", z, "-d", t, binary=u + "unzip"); w, g = tree(src), tree(t); w, g = ({k: v[:2] for k, v in x.items()} for x in (w, g)) if "-X" in opts else (w, g)
                    if p is None or p.returncode or g != w: wrong.setdefault((f"packed by {o}, unpacked by {u}", "differs"), (opts, bool(out), p and (p.returncode, p.stderr[-200:]), [(k, str(w.get(k))[:90], str(g.get(k))[:90]) for k in {**w, **g} if w.get(k) != g.get(k)][:3]))
    finally: [os.chmod(os.path.join(p, x), 0o700) for p, ds, _ in os.walk(base) for x in ds if not os.path.islink(os.path.join(p, x))]; shutil.rmtree(base, ignore_errors=True)
    print(f"archives: {dict(count)}, {len(wrong)} wrong"); [print("  ", k, v) for k, v in wrong.items()]
    return wrong


if __name__ == "__main__":
    mode, ours, orig = sys.argv[1], os.path.abspath(sys.argv[2]), (sys.argv + ["30"])[3]
    if mode == "fuzz":
        base = sys.argv[5] if len(sys.argv) > 5 else "/dev/shm"; seed = int(time.time()); jobs = len(os.sched_getaffinity(0)); n = collections.Counter(); bad = {}
        with mp.Pool(jobs) as p:
            for c, b in p.map(fuzz, [(ours, orig, float(sys.argv[4]), base, seed * 100 + i) for i in range(jobs)]): n += c; bad.update(b)
        print("cases", dict(n), "distinct differences", len(bad))
        for x in sorted(bad.values(), key=lambda x: len(str(x[1])))[:12]: print(f"\n{x[0]} {x[1]} umask {x[2]}\n  gnu  {x[3]}\n  ours {x[4]}\n  tree {x[5]}")
    elif mode == "ask":
        base = sys.argv[5] if len(sys.argv) > 5 else "/dev/shm"; seed = int(time.time()); jobs = len(os.sched_getaffinity(0)); more = []; place = tempfile.mkdtemp(prefix="bt-ask-", dir=base); os.chmod(place, 0o755)
        run = tempfile.mkdtemp(prefix="bt-ask-"); os.chmod(run, 0o755); ours = shutil.copy(ours, run + "/bcore")  # where everybody may start it
        if os.getuid() == 0:
            for f in ("theirs", "still"): os.mkdir(f"{place}/{f}")
            fixed = not subprocess.run(["mount", "-t", "tmpfs", "none", place + "/still"]).returncode
            for f in ("theirs", "still") if fixed else ("theirs",):
                for n, m in (("open", 0o666), ("shut", 0o444)): open(f"{place}/{f}/{n}", "w").write("x"); os.chmod(f"{place}/{f}/{n}", m); more.append(f"{place}/{f}/{n}")
            os.chmod(place + "/theirs", 0o1777)
            if fixed: os.mkdir(place + "/still/folder"); os.symlink("open", place + "/still/link"); subprocess.run(["mount", "-o", "remount,ro", place + "/still"], check=True); more += [place + "/still/link", place + "/still/folder", place + "/still/gone"]
        try:
            with mp.Pool(jobs) as p: got = p.map(ask, [(ours, orig, float(sys.argv[4]), base, seed * 100 + i, more) for i in range(jobs)])
            if os.getuid() == 0: lookups(ours, orig)
            cut_off(ours, orig)
        finally:
            if os.getuid() == 0 and fixed: subprocess.run(["umount", place + "/still"])
            shutil.rmtree(place); shutil.rmtree(run)
        bad = [x for _, b in got for x in b]; print("cases", sum(n for n, _ in got), "differences", len(bad))
        for x in sorted(bad, key=lambda x: len(str(x[:3])))[:8]: print(f"\n{x[0]} {x[1]} {x[2]} {x[3]}\n  gnu  {x[4]}\n  ours {x[5]}")
    elif mode == "faults": sys.exit(1 if faults(ours, float(orig)) else 0)
    elif mode == "archives":
        with mp.Pool(len(os.sched_getaffinity(0))) as p: sys.exit(1 if any(p.starmap(archives, [(ours, float(orig), time.time_ns() + i) for i in range(p._processes)])) else 0)
    elif mode == "rights": sys.exit(1 if rights(ours, float(orig)) else 0)
    elif mode == "guard": sys.exit(1 if guard(ours, float(orig)) else 0)
    else:
        base = sys.argv[4] if len(sys.argv) > 4 else "/dev/shm"; lost = 0
        with mp.Pool(len(os.sched_getaffinity(0))) as p:
            for t, args, g, o, out, new in p.imap(crash_one, [(ours, orig, base, t, a) for t, a in CRASH]):
                print(f"{t} {' '.join(args)}: killed gnu {g} times, ours {o}; states only ours leaves: {len(new)}"); lost += len(out)
                for l in out[:4]: print("   ", l)
                for s in new[:3]: print("    ours only:", str(s)[:300])
        print("lost files:", lost)
