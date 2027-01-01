#!/usr/bin/env python3
"""Test what the fuzzer can't reach, beside the originals and on made-up data only.

usage: pipes.py OURS ORIGINALS [-v]
large input standard input larger than the memory for it or than a pipe, and no room for temporary files
long lines  lines longer than the reader's buffer, in small pieces, and an input larger than its memory may be
part write  a standard output that takes only part of a write, and one that then takes no more
Needs strace, and about 300 MB in /dev/shm. Prints what differs.
"""
import concurrent.futures as cf, fcntl, hashlib, os, random, re, resource, shutil, signal, subprocess, sys, tempfile, threading, time

OURS, ORIG = os.path.abspath(sys.argv[1]), sys.argv[2]
TOP = tempfile.mkdtemp(prefix="bt-pipes-", dir="/dev/shm")
SUM = hashlib.sha256(b"made up\n").hexdigest().encode() + b"  f\n"
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}

def original(t): return f"{ORIG}/{t}" if os.path.exists(f"{ORIG}/{t}") else "/usr/bin/" + t  # `shasum` comes with Perl
def short(x): return x if len(x) < 300 else (len(x), hashlib.sha256(x).hexdigest()[:16])
def text(seed, size):
    r = random.Random(seed); w = [b"%s %d" % (bytes(r.choices(b"abcXYZ", k=r.randrange(1, 9))), r.randrange(10**6)) for _ in range(5000)]; out = []; n = 0
    while n < size: line = r.choice(w) + b" " + r.choice(w); out.append(line); n += len(line) + 1
    return b"\n".join(out) + b"\n"
def feed(fd, data, size):
    try:
        for i in range(0, len(data), size):
            k = i
            while k < min(i + size, len(data)): k += os.write(fd, data[k:i + size])
    except BrokenPipeError: pass
    finally: os.close(fd)

# Large input.

def given(who, args, data, d, file_at=None, env={}, inject=None, limit=None):
    """Runs a tool on `data` from a pipe, or from a file that was already read up to `file_at`."""
    log, box = f"{d}/log-{who}", f"{d}/tmp-{who}"; os.mkdir(box); seen = set(); done = threading.Event()
    pre = ["strace", "-f", "-qq", "--seccomp-bpf", "-e", "trace=open,execve,dup2", "-e", "signal=none", "-o", log] + (["-e", "inject=" + inject] if inject else []) if who == "ours" else []
    if pre and inject: pre.remove("--seccomp-bpf")
    call = pre + [OURS] + args if pre else args
    if file_at is None: a, b = os.pipe()
    else:
        with open(f"{d}/in-{who}", "wb") as f: f.write(data)
        a, b = os.open(f"{d}/in-{who}", os.O_RDONLY), None; os.lseek(a, file_at, 0)
    def limits():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        if limit: resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
    p = subprocess.Popen(call, executable=None if pre else original(args[0]), stdin=a, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=d, env={**ENV, "TMPDIR": box, **env}, preexec_fn=limits); os.close(a)
    def watch():
        while not done.is_set(): seen.update(os.listdir(box)); time.sleep(.001)
    ts = [threading.Thread(target=watch)] + ([threading.Thread(target=feed, args=(b, data, 1 << 20))] if b else [])
    for t in ts: t.start()
    out, err = p.communicate(timeout=100); done.set()
    for t in ts: t.join()
    trace = open(log, errors="replace").read() if pre else ""
    handed = trace.count("execve(") > 1
    return (p.returncode, short(out), short(err)), handed, trace, seen | set(os.listdir(box))

def large(name, args, data, d, **kw):
    g, o = given("gnu", args, data, d, **{k: v for k, v in kw.items() if k != "inject"}), given("ours", args, data, d, **kw); bad = []
    if g[0] != o[0]: bad.append(f"gnu  {g[0]}\n  ours {o[0]}")
    if o[1]: bad.append("the original was started")
    left = [x for x in o[3] if x.startswith("bcore")]
    # Without an unnamed file there is a name for as long as it takes to remove it.
    if left and not kw.get("inject"): bad.append(f"a name on the disk: {left}")
    if kw.get("inject") and "O_CREAT" not in o[2]: bad.append("the file with a name was never tried")
    return bad

def no_room(name, args, data, d, status):
    """What doesn't fit into memory can't be kept: a message, the status, and no output."""
    r, handed, _, seen = given("ours", args, data, d, limit=1 << 20)
    want = (status, b"", f"{args[0]}: write failed: temporary file: File too large\n".encode())
    return ([f"want {want}\n  got  {r}"] if r != want else []) + (["the original was started"] if handed else []) + ([f"left behind: {seen}"] if seen else [])

# Another reader inherits the same stdin after base64 exits.

def decode_stdin(name, args, data, d, pipe):
    results = []
    for path in (original("base64"), OURS):
        if pipe:
            r, w = os.pipe()
            source = os.fdopen(r, "rb", buffering=0)
            with os.fdopen(w, "wb") as writer:
                if fcntl.fcntl(w, fcntl.F_GETPIPE_SZ) < len(data):
                    fcntl.fcntl(w, fcntl.F_SETPIPE_SZ, len(data))
                writer.write(data)
        else:
            source = tempfile.TemporaryFile(dir=d, buffering=0)
            source.write(b"skip" + data)
            source.seek(4)
        with source:
            p = subprocess.run(args, executable=path, stdin=source, capture_output=True, env=ENV, timeout=5)
            results.append((p.returncode, p.stdout, p.stderr, source.read()))
    if results[0] == results[1]: return []
    return [f"{who} status {rc}, stdout {short(out)}, stderr {err}, left {short(rest)}"
            for who, (rc, out, err, rest) in zip(("gnu", "ours"), results)]

def decode_cases():
    for mode, data in [("-d", b"QUJD!AAA" + b"TWFu" * 3000),
                       ("-d", b"TWFu" * 1024 + b"!AAA" + b"TWFu" * 2000),
                       ("-d", b"\n" + b"A" * 4094 + b"!" + b"TWFu" * 2000),
                       ("-di", b"=AAA" + b"TWFu" * 3000),
                       ("-di", b"!!=AAA" + b"TWFu" * 3000),
                       ("-di", b"TWFu" * 1024 + b"=A !AA" + b"TWFu" * 2000),
                       ("-d", b"TWFu\n" * 2000 + b"QQ==\n"),
                       ("-di", b"T!W F\tu" * 1500 + b"QQ==\n")]:
        for pipe in (False, True):
            kind = "pipe" if pipe else "file"
            yield f"base64 {mode}, {kind}, {len(data)} bytes", decode_stdin, (["base64", mode], data), {"pipe": pipe}

# Long lines.

def packets(path, args, data, seed):
    """Every read brings just one small piece."""
    r = random.Random(seed); a, b = os.pipe2(os.O_DIRECT); p = subprocess.Popen(args, executable=path, stdin=a, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV); os.close(a)
    def go():
        k = 0
        try:
            while k < len(data): n = r.choice([1, 2, 7, 100, 900, 4096]); os.write(b, data[k:k + n]); k += n
        except BrokenPipeError: pass
        finally: os.close(b)
    t = threading.Thread(target=go); t.start(); out, err = p.communicate(timeout=100); t.join()
    return p.returncode, short(out), short(err)

def long_lines(name, args, data, d):
    g, o = (packets(x, args, data, 5) for x in (original(args[0]), OURS))
    return [f"gnu  {g}\n  ours {o}"] if g != o else []

def memory(name, args, block, times, d):
    a, b = os.pipe(); null = os.open("/dev/null", os.O_WRONLY)
    p = subprocess.Popen(args, executable=OURS, stdin=a, stdout=null, env=ENV); os.close(a); os.close(null)
    try:
        for _ in range(times): feed(os.dup(b), block, len(block))
        used = int(re.search(r"VmHWM:\s+(\d+)", open(f"/proc/{p.pid}/status").read())[1])
    finally: os.close(b)
    return ([f"status {p.returncode}"] if p.wait() else []) + ([f"{used} KB in memory for {len(block) * times >> 20} MB"] if used > 4096 else [])

# Part of a write.

MISSED = "no write was cut short, so this tests nothing"

def stopped(name, args, d):
    """A slow reader, and a writer that is stopped again and again, which cuts its writes short. That takes luck, so it tries again."""
    for _ in range(30):
        bad = stop_once(args, d)
        if bad != [MISSED]: break
    return bad

def stop_once(args, d):
    want = subprocess.run(args, executable=original(args[0]), stdout=subprocess.PIPE, cwd=TOP, env=ENV).stdout; log = f"{d}/log"
    r, w = os.pipe(); fcntl.fcntl(w, 1031, 4096)
    p = subprocess.Popen(["strace", "-qq", "-e", "trace=write", "-e", "signal=none", "-o", log, "bash", "-c", 'exec -a "$0" "$@"', args[0], OURS] + args[1:], stdout=w, stderr=subprocess.PIPE, cwd=TOP, env=ENV); os.close(w)
    while not (kids := open(f"/proc/{p.pid}/task/{p.pid}/children").read().split()): time.sleep(.005)
    pid = int(kids[0])
    got = []; k = 0
    while b := os.read(r, 3000):
        got.append(b); k += 1
        if k < 60:
            time.sleep(.002)
            try: os.kill(pid, signal.SIGSTOP); os.kill(pid, signal.SIGCONT)
            except ProcessLookupError: pass
    os.close(r); err = p.communicate()[1]; got = b"".join(got)
    cut = [m for m in re.findall(r'^write\(1, .*, (\d+)\) += (\d+)', open(log, errors="replace").read(), re.M) if int(m[1]) < int(m[0])]
    return ([f"want {short(want)}\n  got  {short(got)}"] if got != want else []) + ([f"status {p.returncode} {err}"] if p.returncode or err else []) + ([] if cut else [MISSED])

def filling(name, args, d, limit):
    """A file that takes `limit` bytes and then no more."""
    res = []
    for path in (original(args[0]), OURS):
        def pre(): signal.signal(signal.SIGXFSZ, signal.SIG_IGN); resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
        with open(d + "/out", "wb") as f: p = subprocess.run(args, executable=path, stdout=f, stderr=subprocess.PIPE, cwd=TOP, env=ENV, preexec_fn=pre)
        res.append((p.returncode, p.stderr, short(open(d + "/out", "rb").read())))
    return [f"gnu  {res[0]}\n  ours {res[1]}"] if res[0] != res[1] else []

def together(name, args, each, d):
    """Four at once write into one pipe. No line may be torn."""
    want = sorted(b"".join(subprocess.run(args + e, executable=OURS, capture_output=True, env=ENV).stdout for e in each).splitlines())
    for _ in range(5):
        a, b = os.pipe(); ps = [subprocess.Popen(args + e, executable=OURS, stdout=b, env=ENV) for e in each]; os.close(b)
        with open(a, "rb") as f: got = f.read()
        [p.wait() for p in ps]
        if sorted(got.splitlines()) != want: return ["torn lines"]
    return []

def cases():
    yield "factor, four into one pipe", together, (["factor"], [[str(n) for n in range(k * 20000, k * 20000 + 20000)] for k in range(1, 5)]), {}
    yield "du -a, four into one pipe", together, (["du", "-a"], [["/usr/share"]] * 4), {}
    yield from decode_cases()
    big, huge = text(1, 130 << 20), text(2, 250 << 20); many = SUM * 5000; r = random.Random(3)
    yield "sort -f, 130 MB from a pipe", large, (["sort", "-f"], big), {}
    yield "sort -k2, 250 MB from a pipe", large, (["sort", "-k2"], huge), {}
    yield "sort -S 20M, 130 MB from a pipe", large, (["sort", "-S", "20M"], big), {}
    yield "sort -S 20M, no file without a name", large, (["sort", "-S", "20M"], big), {"inject": "open:error=EOPNOTSUPP:when=1+2"}
    yield "sha256sum -c, TMPDIR is empty", large, (["sha256sum", "-c"], many + b"bad\n"), {"env": {"TMPDIR": ""}}
    yield "sha256sum -c, a pipe, bad line last", large, (["sha256sum", "-c"], many + b"bad\n"), {}
    yield "sha256sum -c, a pipe, bad line first", large, (["sha256sum", "-c", "-"], b"bad\n" + many), {}
    yield "sha256sum -c, TMPDIR is gone", large, (["sha256sum", "-c"], many + b"bad\n"), {"env": {"TMPDIR": "/gone"}}
    yield "sha256sum -c, a file from its middle", large, (["sha256sum", "-c"], b"skipped\n" + many + b"bad\n"), {"file_at": 8}
    yield "shasum -c, a pipe", large, (["shasum", "-c"], many + b"bad\n"), {}
    yield "sort, no room", no_room, (["sort", "-S", "20M"], big), {"status": 2}
    a, b = bytes(r.choices(b"ab \xc3\xa9\0", k=70001)), b"x" * 150000
    lines = b"\n".join([b"one", a, a, a + b"!", b"", b, b.upper(), b"x", b"x", a]); order = b"\n".join([b"a" * 70000, b"a" * 70001, b"b" * 140000, b"b" * 140000, b"c"])
    for o in ([], ["-c"], ["-d"], ["-D"], ["-u"], ["-ci"], ["--group=both"], ["-s3"], ["-z"]): yield f"uniq {' '.join(o)}, long lines", long_lines, (["uniq"] + o, lines), {}
    yield "uniq -c, long lines with their ends", long_lines, (["uniq", "-c"], lines + b"\n"), {}
    yield "sort -c, long lines", long_lines, (["sort", "-c", "-"], order), {}
    yield "sort -c, long lines out of order", long_lines, (["sort", "-c"], order + b"\n" + b"b" * 99999 + b"\nz\n"), {}
    yield "sort -cu, long lines", long_lines, (["sort", "-cu"], order), {}
    yield "uniq, 300 MB", memory, (["uniq", "-c"], text(4, 1 << 20), 300), {}
    yield "sort -c, 300 MB", memory, (["sort", "-c"], b"the same line\n" * 74900, 300), {}
    for c in ("cat t", "cat -n t", "head -n 9999 t", "head -c 600000 t", "tail -n +2 t", "cut -c1-9 t", "nl t", "sort t", "uniq t", "base64 t", "seq 1 90000", "seq 1 3 200000"):
        yield c + ", stopped while it writes", stopped, (c.split(),), {}
        # Plain `cat` lets the kernel copy from file to file, and words a failure of that in its own way.
        for n in (5000, 100001) if c != "cat t" else (): yield f"{c}, room for {n}", filling, (c.split(),), {"limit": n}

if __name__ == "__main__":
    with open(TOP + "/t", "wb") as f: f.write(text(5, 700000))
    began = time.time(); bad = n = 0
    def one(c):
        name, f, a, kw = c; d = tempfile.mkdtemp(dir=TOP)
        with open(d + "/f", "w") as h: h.write("made up\n")
        t = time.time()
        try: return name, f(name, *a, d, **kw), time.time() - t
        except Exception as e: return name, [f"{type(e).__name__}: {e}"], time.time() - t
        finally: shutil.rmtree(d)
    try:
        with cf.ThreadPoolExecutor(max(2, (os.cpu_count() or 2) - 2)) as ex:
            for name, res, t in ex.map(one, list(cases())):
                n += 1; bad += bool(res)
                if "-v" in sys.argv: print(f"{t:6.1f}s {'BAD' if res else 'ok '} {name}")
                for x in res: print(f"{name}\n  {x}")
    finally: shutil.rmtree(TOP)
    print(f"{n} cases, {bad} differ, {time.time() - began:.0f} seconds"); sys.exit(1 if bad else 0)
