#!/usr/bin/env python3
"""live.py OURS ORIGINALS: bytes passed on while a slow writer (1 KB every 20 ms) is still going"""
import os, subprocess, sys, time, threading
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
