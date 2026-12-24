#!/usr/bin/env python3
"""The most memory every tool has at once, on inputs whose beginning misleads: what comes later isn't like it.

memory.py OURS ORIGINALS [--before BUILD] [--mb 24] [--only WORDS] [-v]
More than one and a half times what BUILD takes, an earlier bcore, is a failure, unless it is less than 0.3 MB more. Without
BUILD it is measured against the original. GNU's `sort -f` never ends on
one very long line from a pipe, so whatever computes for 20 seconds is stopped, and then only ours has to end well. Linux only.
"""
import argparse, concurrent.futures, ctypes, os, resource, shutil, signal, subprocess, sys, tempfile, time
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("ours"); ap.add_argument("originals"); ap.add_argument("--before"); ap.add_argument("--mb", type=int, default=24); ap.add_argument("--only"); ap.add_argument("-v", action="store_true"); a = ap.parse_args()
top = tempfile.mkdtemp(prefix="bt-memory-", dir="/dev/shm"); ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
SUMS = "md5sum sha1sum sha256sum sha384sum sha512sum b2sum".split(); TOOLS = SUMS + "cat head tail sort uniq cut tr nl wc base64 tee expr seq cp mv rm".split()
WHO = {"ours": a.ours, "gnu": a.originals} | ({"before": a.before} if a.before else {})
for w in ("ours", "before"):
    if w in WHO:
        os.mkdir(f"{top}/{w}")
        for t in TOOLS: os.symlink(os.path.abspath(WHO[w]), f"{top}/{w}/{t}")
        WHO[w] = f"{top}/{w}"
M = a.mb << 20; wide = b"x" * 99 + b"\n"; digits = b"".join(b"%d" % (i * 7919 % 99991) for i in range(200000)); mixed = b"".join(digits[i * 97 % 900000:][:99] + b"\n" for i in range(M // 100))
def write(name, *parts):
    with open(f"{top}/{name}", "wb") as f:
        for p in parts: f.write(p)
write("short", b"\n" * 65536, wide * (M // 100)); write("shortmixed", b"\n" * 65536, mixed); write("long", wide * 2000, b"x\n" * (M // 8)); write("one", b"x" * M, b"\n"); write("oneafter", b"a\n" * 40000, b"x" * M, b"\n")
write("empty", b"\n" * (M // 8)); write("even", mixed); write("fields", b"\t" * 65536 + b"\n", b"a\tb c\n" * (M // 6)); write("zeros", b"\0" * M); write("little", b"one line\n"); write("text", b"A" * 76 + b"\n", (b"QUJD" * 19 + b"\n") * (M // 77))
write("hole"); os.truncate(f"{top}/hole", M)
INPUTS = "short shortmixed long one oneafter empty even fields zeros hole".split()
CALLS = [["sort"], ["sort", "-r"], ["sort", "-u"], ["sort", "-n"], ["sort", "-k2"], ["sort", "-f"], ["sort", "-s", "-k1,1"], ["uniq"], ["uniq", "-c"], ["cut", "-c2-5"], ["cut", "-f2"], ["cut", "-d ", "-f1"], ["tr", "x", "y"], ["tr", "-d", "x"], ["nl"], ["nl", "-ba"], ["wc"], ["wc", "-l"], ["wc", "-m"], ["wc", "-L"],
         ["cat"], ["cat", "-n"], ["cat", "-A"], ["head", "-n", "-5"], ["head", "-c", "-5"], ["head", "-n", "100000"], ["tail", "-n", "5"], ["tail", "-n", "+5"], ["tail", "-c", "+5"], ["base64"], ["base64", "-w0"], ["tee", "OUT"]] + [[s] for s in SUMS]
HOW = "named stdin pipe two".split(); NOFILE = {"tr", "tee"}
def jobs():
    for c in CALLS:
        for i in INPUTS:
            for h in HOW:
                if c[0] in NOFILE and h in ("named", "two") or c[0] in ("uniq", "base64") and h == "two": continue
                yield c, i, h
    for c, i in ((["base64", "-d"], "text"), (["sort"], "/proc/kallsyms"), (["wc"], "/proc/kallsyms"), (["cat", "-n"], "/proc/kallsyms"), (["cp"], "even"), (["cp"], "hole"), (["mv"], "even"), (["seq", "3000000"], None), (["seq", "-s,", "3000000"], None), (["seq", "-w", "1", "3", "3000000"], None), (["expr", "length", "x" * 100000], None), (["expr", "x" * 100000, ":", ".*x"], None)): yield c, i, "alone"
libc = ctypes.CDLL(None, use_errno=True); P = libc.ptrace; P.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
def peak(who, job):
    """Stops the program at its very end and asks how much it had in memory at most."""
    c, i, how = job; d = tempfile.mkdtemp(dir=top); path = i and (i if i[0] == "/" else f"{top}/{i}"); words = [w.replace("OUT", f"{d}/out") for w in c]
    if c[0] == "mv": shutil.copy(path, f"{d}/from"); path = f"{d}/from"
    if how == "named" or how == "alone" and path: words.append(path)
    if how == "two": words += [path, f"{top}/little"]
    if c[0] in ("cp", "mv"): words.append(f"{d}/to")
    feed = subprocess.Popen(["/usr/bin/cat", path], stdout=subprocess.PIPE) if how == "pipe" else None; began = time.time(); pid = os.fork()
    if not pid:
        os.dup2(feed.stdout.fileno() if feed else os.open(path if how == "stdin" else "/dev/null", os.O_RDONLY), 0); nul = os.open("/dev/null", os.O_WRONLY); os.dup2(nul, 1); os.dup2(nul, 2); resource.setrlimit(resource.RLIMIT_CPU, (20, 21)); P(0, 0, None, None)
        try: os.execve(f"{WHO[who]}/{words[0]}", words, ENV)
        finally: os._exit(127)
    if feed: feed.stdout.close()
    top_kb = 0; _, st = os.waitpid(pid, 0)
    if os.WIFSTOPPED(st): P(0x4200, pid, None, 0x40); P(7, pid, None, None)
    while not (os.WIFEXITED(st) or os.WIFSIGNALED(st)):
        _, st = os.waitpid(pid, 0)
        if os.WIFSTOPPED(st):
            if st >> 16 == 6: top_kb = next(int(l.split()[1]) for l in open(f"/proc/{pid}/status") if l.startswith("VmHWM"))
            P(7, pid, None, None if st >> 16 or os.WSTOPSIG(st) == 5 else os.WSTOPSIG(st))
    if feed: feed.wait()
    shutil.rmtree(d); return top_kb / 1024, time.time() - began, os.waitstatus_to_exitcode(st)
def one(job): return job, {w: peak(w, job) for w in WHO}
todo = [j for j in jobs() if not a.only or any(o in " ".join(j[0])[:30] for o in a.only.split(","))]; bad = 0; began = time.time(); against = "before" if a.before else "gnu"
with concurrent.futures.ProcessPoolExecutor(max(1, os.cpu_count() // 2)) as x:
    for (c, i, how), got in x.map(one, todo):
        much = got["ours"][0] > 1.5 * got[against][0] and got["ours"][0] - got[against][0] > .3; other = got["ours"][2] != got["gnu"][2] != -signal.SIGXCPU; bad += much or other
        if much or other or a.v: print(f"{'MORE' if much else 'STATUS' if other else 'ok':7}{' '.join(c)[:24]:25}{str(i):15}{how:7}" + "  ".join(f"{w} {m:7.1f} MB {s:6.2f} s" + (f" status {r}" if r else "") for w, (m, s, r) in got.items()), flush=True)
print(f"{len(todo)} calls, {bad} take too much memory or end otherwise, {time.time() - began:.0f} seconds"); shutil.rmtree(top); sys.exit(bad > 0)
