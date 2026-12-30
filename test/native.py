#!/usr/bin/env python3
"""Check that calls are answered by our binary itself, not handed over, and that they match the original.

native.py OURS ORIGINALS [--tools head,cat]              every line of forms.txt: same result, and not handed over
native.py OURS ORIGINALS [--tools head,cat] --share N    N random calls per tool: how many we answered ourselves
Needs strace. The commands run in made-up folders in /dev/shm.
"""
import argparse, concurrent.futures as cf, os, random, shlex, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import change, fuzz
# In memory, unless there is no room.
BASE = os.environ.get("BCORE_TMP", "/dev/shm")
CHANGES = set(change.TOOLS) | {"mktemp"}

def folder(d, tool, r):
    if tool in CHANGES: change.setup(d, r); return
    data = {k: fuzz.blob(r) for k in ["f1", "f2", "f3", "we ird", "it's"]}
    data |= {"empty": b"", "b64": fuzz.b64(r), "nums": fuzz.nums(r), "sums": fuzz.sums(r, data | {"empty": b"", "nums": b""}), "lines": b"".join(b"%d one  two\tthree:four %d\n" % (i, i * 7 % 13) for i in range(300))}
    data["good"] = b"".join(__import__("hashlib").sha256(data[n]).hexdigest().encode() + b"  " + n.encode() + b"\n" for n in ("f1", "f2", "lines"))
    fuzz.setup(d, data)
    # Both runs have to see the same times.
    for root, ds, fs in os.walk(d, topdown=False):
        for k, n in enumerate(sorted(ds + fs)): os.utime(os.path.join(root, n), (1.7e9 + k * 100, 1.7e9 + k * 100), follow_symlinks=False)
    os.utime(d, (1.8e9, 1.8e9)); os.utime(os.path.dirname(d), (1.8e9, 1.8e9))

def call(binary, tool, args, d, env, inp, log=None):
    pre = [change.STRACE, "-f", "-qq", "-e", "trace=execve", "-e", "signal=none", "-o", log, "bash", "-c", 'exec -a "$0" "$@"', tool, binary] if log else ["bash", "-c", 'exec -a "$0" "$@"', tool, binary]
    try: return change.limited(pre + args, 10, inp, cwd=d, env={"PATH": "/usr/bin:/bin", "TMPDIR": BASE, **env})
    except subprocess.TimeoutExpired: return ("timeout",)

def handed(log, tool): return any(f'execve("{b}/{tool}"' in open(log, errors="replace").read() for b in ("/usr/bin", "/bin"))

def form(a):
    ours, orig, line = a; words = shlex.split(line); env = {"LC_ALL": "C.UTF-8"}
    while "=" in words[0]: k, v = words.pop(0).split("=", 1); env[k] = v
    tool, args = words[0], words[1:]; top = tempfile.mkdtemp(prefix="bt-native-", dir=BASE); res = []
    for who, b in (("gnu", fuzz.original(orig, tool)), ("ours", ours)):
        w = f"{top}/in/w"; os.makedirs(w); folder(w, tool, random.Random(7)); began = time.time()  # the same path for both
        inp = open(w + "/lines", "rb").read() if tool not in CHANGES else b"to every place\n"
        out = call(b, tool, args, w, env, inp, top + "/log" if who == "ours" else None)
        res.append((out, change.tree(w, began) if tool in CHANGES else None)); change.wipe(top + "/in")
    own = not handed(top + "/log", tool); shutil.rmtree(top)
    if tool == "mktemp": res = [r[0][0] for r in res]
    return line, own, res[0] == res[1], res

def share(a):
    ours, tool, seed, n = a; r = random.Random(seed); top = tempfile.mkdtemp(prefix="bt-native-", dir=BASE); mine = 0
    for i in range(n):
        w = f"{top}/{i}/w"; os.makedirs(w); folder(w, tool, r); args = change.gen(tool, r) if tool in change.TOOLS else fuzz.GEN[tool](r)
        call(ours, tool, args, w, {"LC_ALL": "C.UTF-8"}, b"a\nb\nb\n", top + "/log"); mine += not handed(top + "/log", tool)
        change.wipe(f"{top}/{i}")
    shutil.rmtree(top); return tool, n, mine

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("ours"); ap.add_argument("originals"); ap.add_argument("--tools"); ap.add_argument("--share", type=int)
    a = ap.parse_args(); ours = os.path.abspath(a.ours); pick = set(a.tools.split(",")) if a.tools else None
    with cf.ProcessPoolExecutor(len(os.sched_getaffinity(0))) as ex:
        if a.share:
            tools = [t for t in list(fuzz.GEN) + change.TOOLS if t != "handover" and (not pick or t in pick)]; got = {}
            for t, n, m in ex.map(share, [(ours, t, s, a.share // 8 + 1) for t in tools for s in range(8)]): x = got.setdefault(t, [0, 0]); x[0] += n; x[1] += m
            for t, (n, m) in got.items(): print(f"{t:10} {100 * m // n:3}% answered here")
            sys.exit()
        lines = [l.strip() for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "forms.txt")) if l.strip() and l[0] != "#"]
        lines = [l for l in lines if not pick or next(w for w in shlex.split(l) if "=" not in w) in pick]; bad = 0
        for line, own, same, res in ex.map(form, [(ours, a.originals, l) for l in lines]):
            if own and same: continue
            bad += 1; print(("handed over: " if not own else "differs:     ") + line)
            if own: print(f"  gnu  {str(res[0])[:300]}\n  ours {str(res[1])[:300]}")
    print(f"{len(lines)} forms, {bad} not done"); sys.exit(1 if bad else 0)
