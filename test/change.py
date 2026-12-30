#!/usr/bin/env python3
"""Test the commands that change files against GNU's, on made-up folders in /dev/shm or DIR.

change.py fuzz OURS ORIGINALS SECONDS [DIR]    random commands; compares output, errors, exit code and the whole folder
change.py ask OURS ORIGINALS SECONDS [DIR]     `rm` and `mv` with questions: answers from a terminal, a file, a pipe and one that never ends;
                                               as root also as another user, or with one real and another effective user, with another owner's files and a disk for reading only
change.py guard OURS [SECONDS]                 what must never happen: a walk led out of its tree by a name swapped for a link, a source gone from a full disk,
                                               very deep trees with few descriptors, a file lost that was put into a folder while `mv` copied it
change.py crash OURS ORIGINALS [DIR]           kills both at every file operation (needs strace); checks that no data is lost
"""
import collections, hashlib, multiprocessing as mp, os, pty, random, re, shutil, signal, socket, stat, struct, subprocess, sys, tempfile, time
STRACE = shutil.which("strace") or "strace"
TOOLS = ["mkdir", "touch", "tee", "ln", "chmod", "chown", "cp", "mv", "rm"]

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
        for n in ("x", "dir", "dir/in", "suid"): os.setxattr(f"{d}/{n}", "user.note", n.encode())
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
    if t == "touch": return opt("-c", "-c", "-t 202001020304", "-r a", "-m", "-h", "-d 2020-01-01") + some()
    if t == "tee": return opt("-a", "-a", "-i", "--append") + [x for x in some() if x != "pipe"]
    if t == "ln": return opt("-s", "-s", "-sf", "-sfn", "-f", "-n", "-v", "-snf") + two()
    if t == "chmod":
        o = mix("-R", "-R", "-R", "-v", "-v", "-c", "-f", "-h", "-H", "-L", "-RP", "--dereference", "--no-dereference", "--preserve-root", "--bogus", "-Rv", "-Rc", "--rec")
        return o + r.choice([[mode()]] * 5 + [["-w"], ["-x"], ["-rwx"], ["-r,+w"], ["--reference=" + n()], ["--", mode()]]) + some()
    if t == "chown":
        me = r.choice([str(os.getuid()), "", "+" + str(os.getuid()), "root", "maria", "1", "5", "nobodyx", "4294967295", "01"]) if os.getuid() else r.choice(["0", "1", "2", "5", "root", "daemon", "bin", "", "+7", "65533", "x"])
        us = r.choice(["", "", ":", ":" + str(os.getgid()), ":27", ":users", ":+27", ":sudo", ":nogroupx", ".27"]) if os.getuid() else r.choice(["", ":", ":0", ":1", ":5", ":root", ":daemon", ":+9", ":x", ".2"])
        o = mix("-R", "-R", "-R", "-v", "-v", "-c", "-f", "-h", "-H", "-L", "-P", "--dereference", "--no-dereference", "--from=" + r.choice(["0", "1", ":27", "1000:100", "maria", ":0", "1:1", "2:3", "x"]), "--preserve-root", "--bogus", "-Rv", "-Rh")
        return o + r.choice([[me + us]] * 6 + [["--reference=" + n()]]) + some()
    into = lambda: r.choice([[], [], [], ["-t", r.choice(["other", "dir", "full", "dlink", n()] + (["far"] * 3 if FAR else []))]])
    if t == "cp": return mix("-f", "-r", "-r", "-r", "-R", "-p", "-a", "-a", "-n", "-i", "-v", "-v", "-T", "-L", "-P", "-H", "-d", "-u", "-l", "-s", "-b", "-x", "--parents", "--preserve", "--preserve=mode", "--preserve=links", "--preserve=timestamps", "--preserve=all", "--no-preserve=mode", "--no-preserve=all", "--update=none", "--update=none-fail", "--update=older", "--reflink=auto", "--reflink=never", "--reflink", "--sparse=always", "--sparse=never", "--remove-destination", "--attributes-only", "--copy-contents", "--keep-directory-symlink", "--backup=numbered", "--backup=simple", "-S .old", "-rT", "-av", "-rp", "-rL", "-al", "--rec", "--pre", "--bogus", "-q") + into() + two()
    if t == "mv": return mix("-f", "-f", "-n", "-i", "-v", "-v", "-T", "-u", "-b", "--backup=t", "--update=none", "--update=none-fail", "--no-copy", "-S .old", "--exchange", "--bogus") + into() + two()
    return opt("-f", "-f", "-rf", "-rf", "-r", "-R", "-fr", "-d", "-v", "-i", "-rfv", "-rv", "-dv", "-I", "-rI", "-ri", "--interactive=never", "--one-file-system", "--dir", "--bogus") + some()

def limited(command, seconds, inp, **how):
    """Runs a command in a process group of its own, and at the time limit ends all of it, whatever it started."""
    p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, **how)
    try: out, err = p.communicate(inp, timeout=seconds)
    except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.communicate(); raise
    return p.returncode, out, err

def run(binary, t, args, d, umask, inp=b"to every place\n"):
    return limited([t] + args, 1.5, inp, executable=binary, cwd=d, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "TMPDIR": "/dev/shm"}, umask=umask)

def fuzz(a):
    ours, orig, secs, base, seed = a; r = random.Random(seed); end = time.time() + secs; n = collections.Counter(); bad = {}
    top = tempfile.mkdtemp(prefix="bt-change-", dir=base); up = top + "/in"; w = up + "/w"  # `..` is part of what gets compared
    while time.time() < end:
        t = r.choice(TOOLS); args = gen(t, r); say = b"to every place\n"; s = r.random()
        if t == "rm" and r.random() < .3: args = [r.choice(["-i", "-i", "-fi", "-if"])] + args; say = b"".join(r.choices([b"y\n", b"y\n", b"n\n", b"Yes\n", b"\n", b" y\n", b"1\n"], k=r.randrange(7))) + r.choice([b"", b"y"])
        um = r.choice([0o22, 0o22, 0o77, 0o2, 0o777, 0]); res = []
        for b in (f"{orig}/{t}", ours):
            os.makedirs(w); setup(w, random.Random(s)); began = time.time()
            try: o = run(b, t, args, w, um, say)
            except subprocess.TimeoutExpired: o = ("timeout",)
            try: left = tree(up, began, far_of(w) if FAR else None)
            except OSError as e: left = {"too deep": [e.errno]}  # GNU nests `cp -rL dlink dir` until no path is long enough
            res.append((o, left)); wipe(up)
            if FAR: wipe(far_of(w))
        n[t] += 1
        if "--bogus" in args and any(x.startswith(("--from", "--context")) for x in args): continue  # which is told first
        # GNU prints an owner here that nobody ever looked up.
        if t == "chown": res = [(tuple(re.sub(rb"(failed to change ownership of [^\n]*) from [0-9a-z:]+ to ", rb"\1 to ", x) if isinstance(x, bytes) else x for x in o), left) for o, left in res]
        # Copying a folder into itself follows the order the disk lists names in, different for every folder.
        # An empty target counts as the folder at hand for some of cp's and mv's options, and here never.
        # And where a backup makes GNU lose sight of its source, or leaves the old file under the backup's name, here nothing changes.
        if "too deep" in res[0][1] and "too deep" not in res[1][1]: continue
        # GNU looks some things up by a path that no longer leads there, or that the umask closed. Here the open file is asked.
        if t in ("cp", "mv") and re.search(b"setting attribute '|preserving permissions for|specified more than once", (res[0][0] + (b"",) * 3)[2]) and (res[0][0] + (b"",) * 3)[2] != (res[1][0] + (b"",) * 3)[2]: continue
        said = [(x[0] + (b"",) * 3)[2] for x in res]
        if t in ("cp", "mv") and (b"cannot open" in said[0] and b"are the same file" in said[1] or t == "mv" and b"cannot move" in said[0] and b"are the same file" in said[1] or t == "mv" and said[0] == said[1] and (b"cannot combine --backup" in said[0] or any("~" in k or ".old" in k for k in set(res[0][1]) - set(res[1][1])))): continue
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
    top = tempfile.mkdtemp(prefix="bt-guard-"); os.mkdir(top + "/bin"); [os.symlink(ours, f"{top}/bin/{t}") for t in ("cp", "mv", "rm", "chmod", "mkdir")]; go = lambda t, *a, **k: subprocess.run([t, *a], executable=ours, cwd=top, capture_output=True, env={"LC_ALL": "C", "PATH": "/none"}, **k)
    def told(what, n, wrong): nonlocal bad; bad += len(wrong); print(f"{what}: {n} tries, {len(wrong)} wrong"); [print("  ", x) for x in wrong[:5]]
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
    elif mode == "guard": sys.exit(1 if guard(ours, float(orig)) else 0)
    else:
        base = sys.argv[4] if len(sys.argv) > 4 else "/dev/shm"; lost = 0
        with mp.Pool(len(os.sched_getaffinity(0))) as p:
            for t, args, g, o, out, new in p.imap(crash_one, [(ours, orig, base, t, a) for t, a in CRASH]):
                print(f"{t} {' '.join(args)}: killed gnu {g} times, ours {o}; states only ours leaves: {len(new)}"); lost += len(out)
                for l in out[:4]: print("   ", l)
                for s in new[:3]: print("    ours only:", str(s)[:300])
        print("lost files:", lost)
