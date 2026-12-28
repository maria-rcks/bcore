#!/usr/bin/env python3
"""Test the engines, the choice of the tool and the check of the processor where the fuzzer doesn't reach, beside the originals.

usage: engines.py OURS ORIGINALS [--mb 20] [--only sorts,merges,edges,maps,rules,processors] [-v]
sorts        large inputs of every awkward kind, compared by checksum
merges       `sort -m` and `-c` with odd keys on short lines, and `sort` into a full disk around the size of a block
edges        files of every size around a block, and every byte value at every place in one
maps         `tr` with maps that aren't ranges
rules        names, variables, closed descriptors, long and odd words, and an original that isn't there
processors   ones that lack something, played by qemu-x86_64 (Debian's `qemu-user`)
Needs strace, and about 1 GB in /dev/shm for --mb 60. All data is made up here. Prints what differs.
"""
import argparse, atexit, concurrent.futures as cf, hashlib, os, random, shlex, shutil, subprocess, sys, tempfile, time

ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "TMPDIR": "/dev/shm"}
def short(x): return x if len(x) < 200 else (len(x), hashlib.sha256(x).hexdigest()[:16])

# Sorts.

def texts(size):
    r = random.Random(1); words = [bytes(r.choices(b"abcdefghijklmnopqrstuvwxyzABCXYZ", k=r.randrange(1, 9))) for _ in range(3000)]
    def fill(line):
        out, n = [], 0
        while n < size: x = line(len(out)); out.append(x); n += len(x) + 1
        return out
    mixed = fill(lambda i: b"%s %s %d" % (r.choice(words), r.choice(words), r.randrange(-10**6, 10**6))); start = r.randbytes(1 << 20).replace(b"\n", b" ")
    yield "words", mixed
    yield "in order", sorted(mixed)
    yield "backwards", sorted(mixed, reverse=True)
    yield "all the same", fill(lambda i: b"one and the same line 42")
    yield "numbers", fill(lambda i: b"%d %d" % (r.randrange(10**9), r.randrange(100)))
    yield "alike for a megabyte", fill(lambda i: start + b" %d" % r.randrange(50))
    yield "NULs", fill(lambda i: b"\0" * r.randrange(40) + r.choice([b"", b"\1", b" \0\0", b"x"]))
    yield "any bytes", fill(lambda i: r.randbytes(r.randrange(60)).replace(b"\n", b""))
    yield "a long line among short ones", (lambda x: x[:len(x) // 2] + [b"m" * (size // 4)] + x[len(x) // 2:])(fill(lambda i: b"%c%d" % (r.choice(b"lmn"), r.randrange(10**5))))
    yield "each a bit longer", [b"x" * (i * 7919 % 6000) for i in range(size // 3000)]
    yield "empty", fill(lambda i: b"" if i % 9 else b"\t")

def total(command, env=ENV):
    h = hashlib.sha256(); t = time.perf_counter(); p = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    while b := p.stdout.read(1 << 20): h.update(b)
    return (p.wait(), h.hexdigest()), time.perf_counter() - t

def sorts(d):
    for i, (kind, lines) in enumerate(texts(MB << 20)):
        path = f"{d}/s{i}"
        with open(path, "wb") as f: f.write(b"\n".join(lines) + b"\n")
        for o in ([], ["-f"], ["-n"], ["-s", "-k2"], ["-u"], ["-r"], ["-rn"]): yield f"sort {' '.join(o)}, {kind}", one_sort, (o, path, f"{d}/log-{i}{''.join(o)}")

def one_sort(options, path, log):
    g, tg = total([f"{ORIG}/sort"] + options + [path])
    o, to = total(["strace", "-f", "-qq", "--seccomp-bpf", "-e", "trace=execve", "-o", log, f"{LINKS}/sort"] + options + [path])
    # Past these sizes `sort` leaves the work to the original on purpose.
    size = os.path.getsize(path); most = 128 if "-f" in options else 240
    bad = [f"gnu  {g}\n  ours {o}"] if g != o else []
    if size < most << 20 and handed(log, "sort") and not size + 64 * open(path, "rb").read().count(b"\n") > 500 << 20 and "-f" not in options: bad.append("handed over, so this tests nothing")
    if to > 4 * tg + 1: bad.append(f"slow: {to:.1f} s against {tg:.1f} s")
    return bad

# Merging and checking, and output that nobody takes.

PIECES = [b"", b" ", b"\t", b"\1", b"a", b"B b", b",,", b"10", b"-3 x", b"a:b:c", b"\x7f\1", b"  Zz 9", "é".encode(), b"x" * 40 + b"\1," * 30, b"\0"]
HOW = ["-m", "-m", "-c", "-C", "-mu", "-cu", "-ms", "-mr"]; KEYS = ["-f", "-d", "-i", "-k1f", "-k2d", "-k2,2i", "-k1,1n", "-k2nr", "-k1.2,1.3fd", "-t:", "-k3V", "-b", "-k2bf", "-k1,1M", "-s"]

def merges(d):
    for seed in range(400): yield f"merging, seed {seed}", merge_some, (d, seed)

def merge_some(d, seed):
    r = random.Random(seed); d = f"{d}/m{seed}"; os.mkdir(d); bad = []
    for _ in range(25):
        for f in "abc":
            with open(f"{d}/{f}", "wb") as o: o.write(b"\n".join(b"".join(r.choices(PIECES, k=r.randrange(4))) for _ in range(r.randrange(9))) + r.choice([b"", b"\n", b"\n", b"\n"]))
        how = r.choice(HOW); a = ["sort", how] + r.choices(KEYS, k=r.randrange(4)) + (r.sample("abc", r.randrange(1, 4)) if "m" in how else ["a"])
        bad += beside(d, a, subprocess.PIPE)
    for _ in range(5):
        sizes = [r.choice([0, 1, 10, 60, 300, 1000, 4095, 4096, 5000]) for _ in range(r.choice([1, 2, 5, 40]))]; left = r.choice([4096, 8192, 12288]) + r.choice([-1, 0, 1]) - sum(sizes) - len(sizes) - 1
        with open(f"{d}/a", "wb") as o: o.writelines((b"%04d" % i + b"x" * n)[:n] + b"\n" for i, n in enumerate(sizes + [left] * (left >= 0)))
        bad += beside(d, ["sort"] + r.choice([[], ["-u"], ["-n"], ["-s", "-k2"], ["-r"], ["-m"], ["-mu"]]) + ["a"], None)
    return bad

def beside(d, a, out):
    got = []
    for folder in (ORIG, LINKS):
        with open("/dev/full", "w") as full: p = subprocess.run([f"{folder}/sort"] + a[1:], cwd=d, stdout=out or full, stderr=subprocess.PIPE, env=ENV)
        got.append((p.returncode, p.stdout, p.stderr.replace(folder.encode() + b"/", b"")))
    return [] if got[0] == got[1] else [f"{' '.join(a)}\n  gnu  {got[0]}\n  ours {got[1]}"[:900]]

# Edges and maps.

def same(tool, args, inp):
    g, o = (subprocess.run([tool] + args, executable=x, input=inp, capture_output=True, env=ENV) for x in (f"{ORIG}/{tool}", OURS))
    g, o = ((x.returncode, x.stdout, x.stderr) for x in (g, o))
    return [f"{shlex.join([tool] + args)[:200]}, {len(inp)} bytes\n  gnu  {[short(x) for x in g[1:]]}\n  ours {[short(x) for x in o[1:]]}"] if g != o else []

def edges(d):
    for size in range(0, 200): yield f"{size} bytes", edge, (size,)
    for b in range(0, 256, 8): yield f"bytes from {b}", values, (b,)
    yield "cksum blocks, tails and multiple inputs", cksum_edges, (d,)

def cksum_edges(d):
    data = random.Random(32).randbytes(131137)
    bad = []
    for n in (0, 1, 63, 64, 65, 127, 128, 129, 960, 2047, 2048, 2049, 65535, 65536, 65537, len(data)):
        bad += same("cksum", [], data[:n])
    sizes = (65537, 65, 0, 960)
    names = [f"{d}/crc-{n}" for n in sizes]
    for name, n in zip(names, sizes):
        with open(name, "wb") as f: f.write(data[:n])
    return bad + same("cksum", ["-z", *names, "-", names[0]], data[1:])

def edge(size):
    r = random.Random(size); bad = []
    for lines in (.01, .05, .3):
        x = bytes(10 if r.random() < lines else r.choice(b"ab\t\r~ z\x7f\xc3") for _ in range(size))
        lo = r.randrange(1, 70)
        for c in (["cut", f"-c{lo}-{lo + r.randrange(80)}"], ["cut", f"-c1-{r.randrange(1, 150)}"], ["cut", f"-c{lo}-"], ["nl", "-ba"], ["nl", "-ba", "-s", "-" * r.randrange(1, 60)], ["cat", "-A"], ["cat", "-sT"], ["cat", "-E"], ["base64", f"-w{r.randrange(1, 90)}"], ["tr", "-d", "a"], ["tr", "-s", "ab"], ["tr", "a-y", "b-z"]): bad += same(c[0], c[1:], x)
    return bad

def values(first): return [y for b in range(first, first + 8) for at in (0, 1, 15, 31, 32, 33, 63, 64, 95) for y in same("cat", ["-v"], b"x" * at + bytes([b]) + b"y" * (97 - at))]

def maps(d):
    for seed in range(60): yield f"map {seed}", one_map, (seed,)

def one_map(seed):
    r = random.Random(seed); every = list(range(256)); spell = lambda s: "".join("\\%03o" % b for b in s); to = every[:]
    if seed % 3 == 0: r.shuffle(to)
    elif seed % 3 == 1: to = [r.randrange(256) for _ in every]
    else:
        for _ in range(seed // 3 % 7 + 1): a = r.randrange(256); n = r.randrange(1, 257 - a); add = r.randrange(256); to[a:a + n] = [(b + add) % 256 for b in range(a, a + n)]
    return [x for size in (0, 1, 31, 32, 33, 100, 70000) for x in same("tr", [spell(every), spell(to)], r.randbytes(size))]

# Rules.

def handed(log, tool): return f'execve("/usr/bin/{tool}"' in open(log, errors="replace").read()

def rule(line, tool, own, log, args=()):
    """Runs a shell line in which PROGRAM is the program. `own` says whether the call has to be answered here."""
    def go(program, pre):
        p = subprocess.run(pre + [b"bash", b"-c", line.replace("PROGRAM", program).encode(), b"bash"] + list(args), stdin=open(os.path.dirname(log) + "/f"), capture_output=True, env=ENV, cwd=os.path.dirname(log)); return p.returncode, p.stdout, p.stderr
    g, o = go(f"{ORIG}/{tool}", []), go(OURS, [b"strace", b"-f", b"-qq", b"-e", b"trace=execve", b"-e", b"signal=none", b"-o", log.encode()]); bad = []
    if g != o: bad.append(f"gnu  {[short(x) if isinstance(x, bytes) else x for x in g]}\n  ours {[short(x) if isinstance(x, bytes) else x for x in o]}")
    if handed(log, tool) == own: bad.append("handed over" if own else "not handed over")
    return bad

def says(command, status, err, out=b""):
    """What only our program does, so there is nothing to compare with."""
    p = subprocess.run(command, capture_output=True, env=ENV); got = (p.returncode, p.stdout, p.stderr)
    return [f"want {(status, out, err)}\n  got  {got}"] if got != (status, out, err) else []

USAGE = b"usage: bcore NAME [WORD]...\n"
def missing(name): return b"bcore: cannot start the original " + name + b": No such file or directory\n"

def circles():
    """Where bcore stands in the original's place it must not start itself, on this processor and on an old one."""
    # Not in /dev/shm, from where programs may not be allowed to run.
    top = tempfile.mkdtemp(prefix="bt-root-"); atexit.register(shutil.rmtree, top, True); alone = b"bcore: cannot start the original cat: only bcore itself is there\n"
    qemu = shutil.which("qemu-x86_64"); needs = [qemu] + [w for w in subprocess.run(["ldd", qemu], capture_output=True, text=True).stdout.split() if w[0] == "/"] if qemu else []
    for setup in ("in the original's place", "as two copies", "through links", "as stripped copies", "as unreadable copies", "called by scripts", "beside another Blood tool"):
        root = f"{top}/{setup.split()[-2]}"; who = ["-r"]; cat = "/usr/bin/cat"; says_so = alone; tool = OURS
        for f in ("usr/bin", "bin", "opt", "tmp"): os.makedirs(f"{root}/{f}")
        for f in needs: os.makedirs(os.path.dirname(root + f), exist_ok=True); shutil.copy(f, root + f)
        shutil.copy(OURS, f"{root}/opt/bcore")
        if "stripped" in setup:
            tool = f"{root}/tmp/bcore"; shutil.copy(OURS, tool)
            if not shutil.which("strip") or subprocess.run(["strip", tool]).returncode: continue
        if "another" in setup:
            # A bcore that says it is another one. Were it started, it would do bcore's work.
            tool = f"{root}/tmp/other"; cat = "/opt/cat"; says_so = alone.replace(b"bcore itself is", b"another Blood tool is"); shutil.copy(OURS, f"{root}/opt/cat")
            with open(tool, "wb") as o: o.write(open(OURS, "rb").read().replace(b"blood-tool\0\0bcore\0", b"blood-tool\0\0other\0"))
            os.chmod(tool, 0o755)
        if "links" in setup: os.symlink("/opt/bcore", f"{root}/usr/bin/cat"); os.symlink("../usr/bin/cat", f"{root}/bin/cat")
        else:
            for f in ("usr/bin",) if "place" in setup else ("usr/bin", "bin"):
                if "scripts" in setup:
                    with open(f"{root}/{f}/cat", "w") as o: o.write("#!/opt/bcore cat\n")
                else: shutil.copy(tool, f"{root}/{f}/cat")
                os.chmod(f"{root}/{f}/cat", 0o111 if "unreadable" in setup else 0o755)
        if "unreadable" in setup: who = ["-U", "--map-user=1234", "--map-group=1234"]; says_so = alone.replace(b"only bcore itself is there", b"what is there can't be read")
        with open(f"{root}/tmp/f", "w") as o: o.write("one\n")
        inside = ["timeout", "5", "unshare"] + who + ["-R", root]
        yield f"{setup}: handed over", says, (inside + [cat, "--help"], 127, says_so)
        if "scripts" not in setup: yield f"{setup}: answered", says, (inside + [cat, "/tmp/f"], 0, b"", b"one\n")
        yield f"{setup}: turned off", says, (["env", "BLOOD_TOOLS_OFF=1"] + inside + [cat, "/tmp/f"], 127, says_so)
        if qemu: yield f"{setup}: an old processor", says, (inside + [qemu, "-cpu", "Nehalem", "/opt/bcore", "cat", "/tmp/f"], 127, says_so)

def rules(d):
    with open(f"{d}/f", "w") as f: f.write("one\ntwo\n")
    with open(f"{d}/g", "w") as f: f.write("pwd; echo $A; ls /proc/$$/fd; cat <&7\n")
    n = 0
    def case(name, line, tool, own, args=()):
        nonlocal n; n += 1; return name, rule, (line, tool, own, f"{d}/rule{n}", args)
    odd, many = b"\xff\xfe\n\x80", [b"w" * 100000] * 19
    yield case("the first word decides", "exec -a cat PROGRAM f", "cat", True)
    yield case("without its folders", "exec -a /some/where/cat PROGRAM f", "cat", True)
    yield case("a variable that turns it off", "BLOOD_TOOLS_OFF=1 exec -a cat PROGRAM f", "cat", False)
    yield case("another value of it", "BLOOD_TOOLS_OFF=0 exec -a cat PROGRAM f", "cat", True)
    yield case("POSIXLY_CORRECT, empty", "POSIXLY_CORRECT= exec -a cat PROGRAM f", "cat", False)
    yield case("LD_PRELOAD, empty", "LD_PRELOAD= exec -a cat PROGRAM f", "cat", True)
    yield case("LD_PRELOAD", "LD_PRELOAD=/gone.so exec -a cat PROGRAM f", "cat", False)
    for fd in ("<&-", ">&-", "2>&-", "<&- >&-", "<&- >&- 2>&-"): yield case("closed: " + fd, f"exec -a cat PROGRAM f {fd}", "cat", False)
    yield case("another language", "LC_ALL= LANG=de_DE.UTF-8 exec -a cat PROGRAM gone", "cat", False)
    yield case("odd words, known locale", 'exec -a basename PROGRAM "$@"', "basename", True, [b"/a/" + odd])
    yield case("odd words, unknown locale", 'LC_ALL=en_US.UTF-8 exec -a basename PROGRAM "$@"', "basename", False, [b"/a/" + odd])
    yield case("odd words arrive", 'exec -a printf PROGRAM "$@"', "printf", False, [b"%s|", odd, b"", b"\xc3", b"a b"])
    yield case("2 MB of words arrive", 'exec -a printf PROGRAM "$@"', "printf", False, [b"%s|"] + many)
    yield case("many small words arrive", 'exec -a printf PROGRAM "$@"', "printf", False, [b"%s|"] + [b"", b"x"] * 60000)
    yield case("2 MB of words here", 'exec -a basename PROGRAM "$@"', "basename", True, [b"-a"] + many)
    yield case("folder, files and variables stay", "D=$PWD; cd /; A=1 exec -a env PROGRAM -S\"sh $D/g\" 7<$D/f", "env", False)
    yield "the file's own name comes first", lambda: says(["bash", "-c", f"exec -a other {LINKS}/basename /a/b"], 0, b"", b"b\n"), ()
    yield "bcore NAME", lambda: says([OURS, "basename", "/a/b"], 0, b"", b"b\n"), ()
    yield "bcore NAME, with folders and odd words", lambda: says([OURS, "/x/basename", b"/a/" + odd], 0, b"", odd + b"\n"), ()
    yield "bcore NAME of no tool", lambda: says([OURS, "printf", "%s", odd], 0, b"", odd), ()
    yield "bcore alone", lambda: says([OURS], 2, USAGE), ()
    yield "no original", lambda: says(["bash", "-c", f"exec -a no-such-tool {OURS} x"], 127, missing(b"no-such-tool")), ()
    yield from circles()
    yield "no original for bcore NAME", lambda: says([OURS, "no-such-tool"], 127, missing(b"no-such-tool")), ()

# Processors.

def processors(d):
    if not shutil.which("qemu-x86_64"): print("processors: no qemu-x86_64 here, so nothing was tested"); return
    with open(f"{d}/f", "w") as f: f.write("one\ntwo\n")
    head = [f"{LINKS}/head", "-n1", f"{d}/f"]
    yield "Haswell", played, ("Haswell", head, True, (0, b"one\n"))
    for lack in ("avx2", "avx", "bmi1", "bmi2", "f16c", "fma", "movbe", "xsave", "sse4.2", "popcnt", "ssse3"): yield "Haswell without " + lack, played, ("Haswell,-" + lack, head, False, (0, b"one\n"))
    # The check tries LZCNT itself, and qemu may do it all the same. Then either way is right.
    yield "Haswell without abm", played, ("Haswell,-abm", head, None, (0, b"one\n"))
    for cpu in ("qemu64", "Nehalem", "SandyBridge", "IvyBridge"):
        yield cpu, played, (cpu, head, False, (0, b"one\n"))
        yield cpu + ", bcore NAME", played, (cpu, [OURS] + ["head"] + head[1:], False, (0, b"one\n"))
    yield "odd words on an old one", played, ("Nehalem", [f"{LINKS}/basename", b"/a/\xff\xfe"], False, (0, b"\xff\xfe\n"))
    yield "another tool on an old one", played, ("Nehalem", [OURS, "printf", "%s|", "a b", ""], False, (0, b"a b||"))
    yield "variables on an old one", played, ("Nehalem", [f"{LINKS}/env"], False, (0, b"".join(b"%s=%s\n" % (k.encode(), v.encode()) for k, v in ENV.items())))
    old = ["qemu-x86_64", "-cpu", "Nehalem"]
    yield "bcore alone on an old one", lambda: says(old + [OURS], 2, USAGE), ()
    yield "no original on an old one", lambda: says(old + [OURS, "no-such-tool"], 127, b"bcore: cannot start the original no-such-tool\n"), ()

def played(cpu, command, own, want):
    p = subprocess.run(["qemu-x86_64", "-cpu", cpu] + command, capture_output=True, env=ENV); got = (p.returncode, p.stdout)
    trace = subprocess.run(["qemu-x86_64", "-cpu", cpu, "-strace"] + command, capture_output=True, env=ENV).stderr
    return ([f"want {want}\n  got  {got} {p.stderr[:200]}"] if got != want else []) + (["handed over" if own else "not handed over"] if own is not None and (b'execve("/usr/bin/' in trace) == own else [])

if __name__ == "__main__":
    parts = [sorts, merges, edges, maps, rules, processors]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("ours"); ap.add_argument("originals")
    ap.add_argument("--mb", type=int, default=20); ap.add_argument("--only"); ap.add_argument("-v", action="store_true"); a = ap.parse_args()
    OURS, ORIG, MB = os.path.abspath(a.ours), os.path.abspath(a.originals), a.mb; top = tempfile.mkdtemp(prefix="bt-engines-", dir="/dev/shm"); LINKS = top + "/links"; os.mkdir(LINKS); began = time.time(); bad = 0
    for t in ("basename", "env", "head", "sort"): os.symlink(OURS, f"{LINKS}/{t}")
    def one(c):
        t = time.time()
        try: return c[0], c[1](*c[2]), time.time() - t
        except Exception as e: return c[0], [f"{type(e).__name__}: {e}"], time.time() - t
    try:
        for part in parts:
            if a.only and part.__name__ not in a.only.split(","): continue
            # The originals sort with eight threads, so only a few at a time.
            n = wrong = 0
            with cf.ThreadPoolExecutor(3 if part is sorts else max(2, (os.cpu_count() or 2) - 2)) as ex:
                for name, res, t in ex.map(one, part(top)):
                    n += 1; wrong += bool(res)
                    if a.v: print(f"{t:6.1f}s {'BAD' if res else 'ok '} {name}")
                    for x in res[:3]: print(f"{name}\n  {x}")
            print(f"{part.__name__}: {n} cases, {wrong} differ", flush=True); bad += wrong
    finally: shutil.rmtree(top)
    print(f"{bad} differ, {time.time() - began:.0f} seconds"); sys.exit(1 if bad else 0)
