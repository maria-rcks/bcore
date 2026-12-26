#!/usr/bin/env python3
"""Time our binary beside GNU's and others, in shuffled turns, as whole processes on files in /dev/shm.

usage: speed.py OURS ORIGINALS [--big] [--other] [--beside NAME=PROGRAM]... [--only WORDS] [--runs N] [--save FILE]
Small: a file of 200 lines, all programs on one processor. Big: about 200 MB. --other takes other inputs, for a check that a gain isn't one for these
files only. --beside adds a program that answers to all names, such as an older build, or a folder of programs. --only
keeps the rows whose command begins with one of the comma-separated WORDS. --save writes every row with the build, the
machine and the date. Whatever takes longer than two seconds runs three times only, and once if it takes longer than four.
Prints the middle and the slowest run of each, how many times faster ours is, and then the most memory each one had.
There `!` marks an answer that isn't the original's, and `-` a call that failed.
"""
import argparse, ctypes, datetime, hashlib, json, os, platform, random, statistics, subprocess, sys, tempfile, threading, time, warnings
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("ours"); ap.add_argument("originals"); ap.add_argument("--big", action="store_true"); ap.add_argument("--other", action="store_true")
ap.add_argument("--beside", action="append", default=[]); ap.add_argument("--only"); ap.add_argument("--runs", type=int); ap.add_argument("--save")
a = ap.parse_args(); big = a.big; runs = a.runs or (5 if big else 200); save = a.save and os.path.abspath(a.save)
WHO = {"gnu": os.path.abspath(a.originals), "ours": os.path.abspath(a.ours), **{k: os.path.abspath(v) for k, v in (x.split("=", 1) for x in a.beside)}}
d = tempfile.mkdtemp(prefix="bt-speed-", dir="/dev/shm"); os.chdir(d)

def text():
    if not a.other:
        for i in range(3600000 if big else 200): yield "%07d the quick brown fox\tjumps:over the lazy dog %d\n" % (i, i * 7919 % 1000)
        return
    # Lines of very different lengths, some empty, some repeated, words past ASCII.
    r = random.Random(4); words = ["%s%d" % (w, i) for i in range(300) for w in ("Zeile", "été", "x", "a:b", "FOO", "-12.5 ", "\t")] + [""] * 40
    pool = [" ".join(r.choice(words) for _ in range(r.choice([0, 1, 2, 5, 9, 40]))) + ":%d\n" % r.randrange(10**r.randrange(1, 9)) for _ in range(40000 if big else 90)]
    size = 0; most = 70 << 20 if big else 5000
    while size < most: l = r.choice(pool); size += len(l); yield l

with open("t", "w") as f: f.writelines(text())
subprocess.run([a.originals + "/base64", "t"], stdout=open("b64", "w")); open("k3", "wb").write(os.urandom(3000)); size = os.path.getsize("t")
SEQ = (["seq 1 20000000", "seq 1 3 20000000", "seq 9000000 -7 1", "seq -w 1 2 9000000"] if big else ["seq 1 100", "seq 1 3 100"]) if not a.other else (["seq 5 12345678", "seq 3 11 90000000", "seq 99999990 1000003 9999999999999", "seq -s, -50000 5 8000000"] if big else ["seq 7", "seq 20 7 2000"])
READ = ["head -n 50 t", "head -c -5 t", "tail -n 20 t", "tail -n +100 t", "cat t", "cat -n t", "nl -ba t", "cut -c1-120 t", "cut -d: -f2 t", "wc -l t", "wc t", "wc -m t", "uniq -c t", "tr a-z A-Z", "tr -d \\n", "base64 -w0 t", "base64 -d b64"] + SEQ + ["sort t", "sort -u t", "sort -rn t", "sort -k2 t", "sort -t: -k2,2n t", "sha1sum t", "sha256sum t", "sha384sum t", "sha512sum t", "b2sum t", "md5sum t", "shasum t", "shasum -a 256 t"]
SMALL = ["date", "date -u +%s", "basename /a/b.c", "dirname /a/b.c", "readlink -f t", "realpath t", "true", "expr 474 + 1", "expr conftest.o : .*\\.\\(.*\\)", "env A=1 true", "nproc", "nproc --all", "printenv", "printenv PATH", "printenv -0 LC_ALL PATH", "timeout 5 true", "nice -n 5 true", "cp k3 new", "mv k3 k4", "rm -f k5", "mkdir dd", "touch t", "ln -s t ll", "chmod 644 t", "mktemp ./mXXXXXX"]
ROWS = [c.split() for c in READ + ([] if big else SMALL) + ["cp t new", "tee new"]] + [["|", "cat", "t"], ["|", "tail", "-n", "+100", "t"], ["|", "tr", "a-z", "A-Z"], ["|", "seq", "1", "3", "9000000" if big else "100"], [">", "cat", "t"], [">", "tail", "-n", "+100", "t"]]
if a.only: ROWS = [c for c in ROWS if any(" ".join(c).startswith(w) for w in a.only.split(","))]
NULL = os.open("/dev/null", os.O_RDWR)

def path(who, tool):
    if not os.path.isdir(WHO[who]): return WHO[who]
    p = f"{WHO[who]}/{tool}"; return p if os.path.exists(p) or who != "gnu" else "/usr/bin/" + tool  # `shasum` comes with Perl

def before():
    for n in ("new", "k4", "dd", "ll"):
        if os.path.isdir(n) and not os.path.islink(n): os.rmdir(n)
        elif os.path.lexists(n): os.rename(n, "k3") if n == "k4" else os.unlink(n)
    open("k5", "w").close()

def once(who, c):
    """One run in seconds. After `|` the output goes into a pipe that is read to its end, after `>` into a new file."""
    before(); piped = c[0] == "|"; filed = c[0] == ">"; c = c[1:] if piped or filed else c; src = os.open("t" if c[0] in ("tr", "tee") else "/dev/null", os.O_RDONLY); out = NULL
    if piped: r, out = os.pipe()
    if filed: out = os.open("new", os.O_WRONLY | os.O_CREAT, 0o644)
    t = time.perf_counter(); p = os.posix_spawn(path(who, c[0]), c, {"PATH": "/usr/bin", "LC_ALL": "C.UTF-8"}, file_actions=[(os.POSIX_SPAWN_DUP2, out, 1), (os.POSIX_SPAWN_DUP2, src, 0)] + ([(os.POSIX_SPAWN_CLOSE, r)] if piped else []))
    if piped:
        os.close(out)
        while os.readv(r, [SINK]): pass
        os.close(r)
    _, st = os.waitpid(p, 0); t = time.perf_counter() - t; os.close(src)
    if filed: os.close(out)
    return t if st == 0 else None

def look(who, c):
    """The most memory in MB, and what tells the answer: the output and what became of the files. None if it failed."""
    c = c[1:] if c[0] in "|>" else c; before(); r, w = os.pipe(); pid = os.fork()
    if pid == 0:
        try:
            os.dup2(os.open("t" if c[0] in ("tr", "tee") else "/dev/null", os.O_RDONLY), 0); os.dup2(w, 1); os.dup2(NULL, 2); os.closerange(3, 99)
            PTRACE(0, 0, 0, 0); os.execve(path(who, c[0]), c, {"PATH": "/usr/bin", "LC_ALL": "C.UTF-8"})
        finally: os._exit(127)
    os.close(w); sum = hashlib.md5(); peak = 0
    # Stopped once at its start, it asks to be stopped again just before it ends, when its memory can still be read.
    _, st = os.waitpid(pid, 0)
    if os.WIFSTOPPED(st): PTRACE(0x4200, pid, 0, 0x40); PTRACE(7, pid, 0, 0)
    reader = threading.Thread(target=lambda: [sum.update(b) for b in iter(lambda: os.read(r, 1 << 20), b"")]); reader.start()
    while not (os.WIFEXITED(st) or os.WIFSIGNALED(st)):
        _, st = os.waitpid(pid, 0)
        if os.WIFSTOPPED(st):
            if st >> 16 == 6: peak = next(int(l.split()[1]) for l in open(f"/proc/{pid}/status") if l.startswith("VmHWM")) / 1024
            PTRACE(7, pid, 0, 0 if st >> 16 or os.WSTOPSIG(st) == 5 else os.WSTOPSIG(st))
    reader.join(); os.close(r); made = sorted((n, os.path.getsize(n)) for n in os.listdir(".") if n[0] != "m")
    for n in os.listdir("."):
        if n[0] == "m": os.unlink(n)
    return (round(peak, 1), sum.hexdigest() + str(made)) if st == 0 else None

warnings.filterwarnings("ignore", category=DeprecationWarning)  # of a fork beside a thread that has ended
ORDER = random.Random(1)
PTRACE = ctypes.CDLL(None, use_errno=True).ptrace; PTRACE.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
if not big: os.sched_setaffinity(0, {max(os.sched_getaffinity(0))})  # moving between processors costs more than some of these calls
SINK = bytearray(1 << 16); k = 1e3; rows = []; once("gnu", ["cat", "t"])
print(f"{'milliseconds, ' + str(runs) + ' runs':34}" + "".join(f"{w:>9}{'max':>9}" for w in WHO) + "   ours is faster than " + ", ".join(w for w in WHO if w != "ours"))
for c in ROWS:
    seen = {w: look(w, c) for w in WHO}; again = look("gnu", c)
    same = {w: v[1] == again[1] if seen["gnu"][1] == again[1] else None for w, v in seen.items() if v}; mb = {w: v[0] for w, v in seen.items() if v}
    got = {w: [] for w in WHO if seen[w]}
    for i in range(runs * 20 if big and once("gnu", c) < 0.01 else runs):
        # Shuffled, because what ran before leaves the caches warm or cold: after a large program a small one takes a third longer.
        for w in ORDER.sample(list(got), len(got)):
            if not got[w] or None in got[w] or got[w][0] < 2 or got[w][0] < 4 and len(got[w]) < 3: got[w].append(once(w, c))
    mid = {w: statistics.median(v) * k if None not in v else None for w, v in got.items()}; rows.append({"row": " ".join(c), "ms": mid, "mb": mb, "same": same, "all": {w: [x and round(x * k, 4) for x in v] for w, v in got.items()}})
    print(f"{' '.join(c)[:33]:34}" + "".join(f"{mid[w]:9.{2 if big else 3}f}{max(got[w]) * k:9.2f}" if mid.get(w) else f"{'-':>9}{'-':>9}" for w in WHO) + "   " + "".join(f"{mid[w] / mid['ours']:7.2f}" if mid.get(w) and mid["ours"] else f"{'-':>7}" for w in WHO if w != "ours"), flush=True)
print(f"\n{'MB at most':34}" + "".join(f"{w:>9}" for w in WHO))
for r in rows: print(f"{r['row'][:33]:34}" + "".join(f"{r['mb'][w]:8.1f}{'!' if r['same'][w] is False else ' '}" if w in r["mb"] else f"{'-':>8} " for w in WHO))
if save:
    cpu = next((l.split(":")[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), platform.machine())
    json.dump({"date": datetime.datetime.now().isoformat(timespec="seconds"), "machine": f"{os.cpu_count()} x {cpu}, Linux {platform.release()}", "builds": {w: hashlib.sha256(open(p, "rb").read()).hexdigest() for w, p in WHO.items() if not os.path.isdir(p)}, "bytes": size, "other": a.other, "runs": runs, "rows": rows}, open(save, "w"), indent=1)
os.chdir("/"); subprocess.run(["rm", "-rf", d])
