#!/usr/bin/env python3
"""live.py OURS ORIGINALS: bytes passed on while a slow writer (1 KB every 20 ms) is still going, and what `tail -f` and `-F` print while
things happen to their files, beside the original"""
import concurrent.futures as cf, os, shutil, subprocess, sys, tempfile, time, threading
C = ["tr 0 b", "tr -d 0", "tr -s 0", "head -n 5000", "head -c 99999", "tail -n +2", "tail -c +5", "cat", "cat -n", "cat -A", "nl -ba", "cut -c1-900", "cut -d: -f1", "uniq", "base64", "base64 -w0", "head -c -5", "head -n -2", "tail -n +2 -", "cat -s", "cat -E", "cat -v", "cat -b", "nl", "nl -bn", "cut -c2- --output-delimiter=:", "cut -d0 -f1,3", "cut -d: -f1 -s", "uniq -c", "uniq -d", "uniq -u", "uniq -i", "tr -cd 1", "tr -c 0 x", "tr -s 0 a", "tr -ds 1 0", "base64 -d", "tee", "tee /dev/null", "env cat", "timeout 9 cat", "nice cat"]
def run(path, args):
    p = subprocess.Popen(args, executable=path, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={"LC_ALL": "C.UTF-8"}); os.set_blocking(p.stdout.fileno(), False); got = 0
    for i in range(20): p.stdin.write(b"%01023d\n" % i); p.stdin.flush(); time.sleep(.02)
    while (b := p.stdout.read(1 << 20)): got += len(b)
    p.kill(); p.wait(); return got
res = {}
def one(c): a = c.split(); res[c] = (run(f"{sys.argv[2]}/{a[0]}", a), run(sys.argv[1], a))
ts = [threading.Thread(target=one, args=(c,)) for c in C]; [t.start() for t in ts]; [t.join() for t in ts]
for c in C: print(f"{c:16} gnu {res[c][0]:7} ours {res[c][1]:7}{'' if res[c][1] >= res[c][0] else '   LATE'}")
# In memory: on some disks, such as a container's, the original isn't told of changes and looks only once a second.
BASE = os.environ.get("BCORE_TMP", "/dev/shm")
# Arguments, and what happens one after another. Where the original looks away for a moment, it isn't asked.
SCENES = [("-f f", ["echo a>>f", "echo b>>f; echo c>>f", "printf x>>f"]), ("-f f g", ["echo a>>f", "echo b>>g", "echo c>>g", "echo d>>f"]), ("-qf f g", ["echo a>>f", "echo b>>g"]),
          ("-f f", [": > f", "echo new>>f", "echo more>>f"]), ("-f f", ["rm f", "echo x>f"]), ("-F f", ["rm f", "echo x>f", "echo y>>f"]), ("-F f", ["mv f f2", "echo old>>f2", "echo x>f", "echo y>>f"]),
          ("-F f", ["echo n>t; mv t f", "echo y>>f"]), ("--follow=name f", ["rm f"]), ("--follow=name f g", ["rm f", "echo x>f", "echo y>>g"]), ("-F f", ["rm f", "mkdir f", "rmdir f", "echo q>f"]), ("-F missing", ["echo x>missing"]),
          ("--retry -f missing", ["echo x>missing"]), ("-f missing f", ["echo a>>f"]), ("-f missing", []), ("-f p", ["echo a > p", "echo b > p"]), ("-f p f", ["echo a > p", "echo b >> f", "echo c > p"]), ("-n0 -f f", ["echo abc>>f"]),
          ("-c3 -f f", ["echo abc>>f"]), ("-vF f", ["echo a>>f"]), ("-F f", ["truncate -s 0 f", "seq 20 >> f"]), ("--pid=$PID -f f", ["echo a>>f", "kill $PID"]), ("-zf f", ["printf 'a\\0b\\0' >> f"]), ("-F 'a b'", ["rm 'a b'", "echo 1 > 'a b'"])]
def follow(path, args, steps):
    d = tempfile.mkdtemp(prefix="bt-live-", dir=BASE); subprocess.run(["bash", "-c", "seq 5 > f; seq 2 > g; mkfifo p; echo w > 'a b'"], cwd=d); other = subprocess.Popen(["sleep", "60"]); fill = lambda x: x.replace("$PID", str(other.pid))
    with open(d + "/.log", "wb") as log: p = subprocess.Popen(["bash", "-c", f"exec -a tail {path} {fill(args)}"], cwd=d, stdout=log, stderr=log, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    time.sleep(.4)
    for s in steps:
        subprocess.run(["bash", "-c", fill(s)], cwd=d)
        if "kill" in s: other.wait()
        # Without a name to begin with, the original looks once a second, and reads what it finds a second later.
        time.sleep(2.3 if "kill" in s or "missing" in args else .4)
    end = p.poll(); p.kill(); p.wait(); other.kill(); other.wait(); got = open(d + "/.log", "rb").read(); shutil.rmtree(d); return end, got
bad = 0
with cf.ThreadPoolExecutor(6) as x:
    for (args, steps), g, o in x.map(lambda c: (c, follow(f"{sys.argv[2]}/tail", *c), follow(os.path.abspath(sys.argv[1]), *c)), SCENES):
        if g != o: bad += 1; print(f"tail {args}, {steps}\n  gnu  {g}\n  ours {o}")
print(f"{len(SCENES)} scenes of tail, {bad} differ"); sys.exit(bad > 0)
