#!/usr/bin/env python3
"""Compare what is said when standard output takes only part of what is printed.

usage: limits.py OURS ORIGINALS [--seconds 60] [--seed N] [--show N]
The output is a file that may not grow past a limit, or /dev/full. Sizes and limits sit on and beside the blocks in
which the original prints, because those decide how it words the failure. Output, messages and status have to be equal.
"""
import argparse, collections, fcntl, multiprocessing as mp, os, random, resource, shutil, signal, subprocess, sys, tempfile, time

LINE = b"%06d the quick brown fox jumps\n"
EDGE = [0, 1, 100, 4095, 4096, 4097, 8191, 8192, 8193, 12288, 16384, 20000, 61440, 65535, 65536, 65537, 69632, 98304, 99000, 100000, 150000, 299999]
SIZES = [1, 16, 80, 2048, 4080, 4095, 4096, 4097, 8176, 8192, 8193, 12288]
READERS = ["cat", "cat -n", "cat -s", "head -n 99999", "head -n 120", "head -c 5000", "head -n -3", "head -c -100", "tail -n +5", "tail -n 99999", "tail -c 7000", "sort", "sort -r", "sort -u", "sort -n", "sort -k2",
           "nl", "cut -c1-20", "uniq", "uniq -c", "base64", "wc", "sha256sum", "shasum", "tee", "seq 3000", "seq 40000", "tr 0 1"]
ONE = ("sort", "base64", "uniq", "tr", "tee", "seq")

def original(folder, t): p = f"{folder}/{t}"; return p if os.path.exists(p) else "/usr/bin/" + t  # `shasum` comes with Perl

def text(r, size): return (b"".join(LINE % r.randrange(10**6) for _ in range(size // 33 + 1)))[:size - 1] + b"\n"

def go(path, args, limit, given):
    """`given` is a file's name or the bytes that wait in a pipe. Without a limit the output is /dev/full."""
    def pre():
        if limit is not None: signal.signal(signal.SIGXFSZ, signal.SIG_IGN); resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
    if isinstance(given, bytes): a, b = os.pipe(); fcntl.fcntl(b, 1031, 1 << 20); os.write(b, given); os.close(b)
    else: a = os.open(given, os.O_RDONLY)
    with open("/dev/full" if limit is None else "out", "wb") as o:
        p = subprocess.run(args, executable=path, stdout=o, stderr=subprocess.PIPE, stdin=a, env={"LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"}, preexec_fn=pre, timeout=20)
    os.close(a); return p.returncode, p.stderr, b"" if limit is None else open("out", "rb").read()

def any_tool(r):
    a = r.choice(READERS).split(); f = [r.choice("setumbv") for _ in range(r.choice([1, 1, 1, 2, 3]))]; given = "t"
    if a[0] in ONE: f = f[:1]
    elif r.random() < .2: f.insert(r.randrange(len(f) + 1), "gone")
    if a[0] == "seq": f = []
    if a[0] in ("tr", "tee") or (r.random() < .15 and f): given = f[0] if f[0] != "gone" else "t"; f = f[1:]
    return a + f, r.choice(EDGE + [r.randrange(1, 310000)]), given

def exact(r):
    """`head` and `tail` of files whose sizes add up to whole blocks, with a missing one here and there."""
    t = r.choice(["head", "tail"]); f = [r.choice([f"x{n}" for n in SIZES] + ["gone", "gone"]) for _ in range(r.randrange(1, 5))]
    return [t, r.choice(["-q", "-q", "-v"]), "-c", "99999" if t == "head" else "+1"] + f, r.choice([None, None] + EDGE[1:11]), "/dev/null"

def pipe(r):
    n = max(1, r.choice([4096, 8192, 12288, 16384, 20480, 5000, 9000, 13000, r.randrange(1, 60000)]) + r.choice([0, 0, 0, -1, 1, 16])); k = r.choice([4096, 4096, 8192, 12288, 4095, 4097, 5000, r.randrange(1, 20000)])
    a = r.choice([f"tail -c {k}", f"tail -c {k}", f"tail -n {k // 16}", f"tail -n {k // 16 + 1}", f"head -c {k}", f"head -n {k // 16}", f"head -c -{k}", f"head -n -{k // 16}", f"tail -c +{k + 1}", f"tail -n +{k // 16 + 1}"])
    return a.split(), r.choice([None, None, 0, 1, 4095, 4096, 4097, 8192]), (b"abcdefghijklmno\n" * (n // 16 + 1))[:n]

def lines(r): f = [r.choice(["one", "one", "gone"]) for _ in range(r.randrange(1, 6))]; return ["shasum"] + f, r.randrange(46 * len(f)), "/dev/null"

def work(a):
    ours, orig, seconds, seed = a; r = random.Random(seed); d = tempfile.mkdtemp(prefix="bt-limits-", dir="/dev/shm"); os.chdir(d); n = collections.Counter(); bad = []
    try:
        for k, z in zip("setumbv", (3000, 4096, 7759, 8192, 20001, 100000, 300000)): open(k, "wb").write(text(r, z))
        for z in SIZES: open(f"x{z}", "wb").write((b"abcdefghijklmno\n" * (z // 16) + b"x" * (z % 16)))
        open("one", "w").write("x\n"); end = time.time() + seconds
        while time.time() < end:
            kind = r.choice([any_tool, any_tool, exact, exact, pipe, pipe, lines]); args, limit, given = kind(r); n[kind.__name__] += 1
            g, o = go(original(orig, args[0]), args, limit, given), go(ours, args, limit, given)
            if g != o: bad.append((args, len(given) if isinstance(given, bytes) else given, limit, (g[0], g[1][:200], len(g[2])), (o[0], o[1][:200], len(o[2]))))
    finally: os.chdir("/"); shutil.rmtree(d)
    return n, bad

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("ours"); ap.add_argument("originals"); ap.add_argument("--seconds", type=float, default=60); ap.add_argument("--seed", type=int, default=int(time.time())); ap.add_argument("--show", type=int, default=12)
    a = ap.parse_args(); jobs = max(1, (os.cpu_count() or 2) - 2); print("seed", a.seed); n = collections.Counter(); bad = []
    with mp.Pool(jobs) as p:
        for c, b in p.map(work, [(os.path.abspath(a.ours), a.originals, a.seconds, a.seed * 1000 + i) for i in range(jobs)]): n += c; bad += b
    print("cases", dict(n), "differences", len(bad))
    for x in bad[:a.show]: print(f"\n{x[0]} input {x[1]} limit {x[2]}\n  gnu  {x[3]}\n  ours {x[4]}")
    sys.exit(1 if bad else 0)
