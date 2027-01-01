#!/usr/bin/env python3
"""Faults that earlier checks found, each as a small example beside the original. A finished build has to pass all of it.

found.py OURS ORIGINALS [--only WORDS] [-v]      Needs strace, bash and room in /dev/shm. Prints what differs, and what couldn't be tried.
"""
import argparse, fcntl, os, resource, shutil, signal, subprocess, sys, tempfile, time
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("ours"); ap.add_argument("originals"); ap.add_argument("--only"); ap.add_argument("-v", action="store_true"); a = ap.parse_args()
top = tempfile.mkdtemp(prefix="bt-found-", dir="/dev/shm"); os.chdir(top); WHO = {"gnu": os.path.abspath(a.originals), "ours": top + "/bin"}; os.mkdir("bin")
for t in "cat cp mv ln du df ls shred split rmdir file sysctl bc tee nice chroot timeout cksum od shuf dd touch env cmp head tail seq sort uniq expr md5sum sha1sum sha256sum sha384sum sha512sum b2sum true".split(): os.symlink(os.path.abspath(a.ours), "bin/" + t)
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}; EXAMPLES = []; LOCALES = subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout.lower().replace("-", "").split()
def example(name): return lambda f: EXAMPLES.append((name, f))
def limits(**k):
    def set():
        for n, kb in k.items(): resource.setrlimit(getattr(resource, "RLIMIT_" + n), (kb * 1024, kb * 1024))
    return set
def run(who, words, before=None, env=ENV, **k):
    p = subprocess.run(words, executable=f"{WHO[who]}/{words[0]}", env=env, preexec_fn=before, capture_output=True, timeout=60, **k); return p.returncode, p.stdout, p.stderr
def write(name, data):
    with open(name, "wb") as f: f.write(data)

@example("sort -V keeps ties across groups of versions with different leading zeros")
def _(w):
    # Each package has enough lines for another prefix split. Some tie on the entire
    # version even though their spellings and the fields after them differ.
    rows = [b"pkg%d.%0*d.tar.gz %d" % (i % 3, 1 + i % 7, i % 5, i) for i in range(300, 0, -1)]
    write("versions", b"\n".join(rows))
    return [run(w, ["sort", "-k1,1V", *opts, "versions"]) for opts in ([], ["-s"], ["-u"], ["-k2,2n"])]

def scenes(w, lines):
    """Each line runs in a folder of its own. What it said, and what is in the folder then: which names are one file, and what they hold."""
    got = []
    for line in lines.strip().split("\n"):
        with tempfile.TemporaryDirectory(dir=top) as d:
            p = subprocess.run(["bash", "-c", line.strip()], cwd=d, env={**ENV, "PATH": WHO[w] + ":/usr/bin:/bin"}, capture_output=True, timeout=30); ids = {}; there = []
            for at, dirs, files in os.walk(d):
                for n in sorted(dirs + files):
                    f = at + "/" + n; s = os.lstat(f); link = os.path.islink(f); there.append((f[len(d):], "" if n in dirs and not link else ids.setdefault(s.st_ino, len(ids)), os.readlink(f) if link else open(f, "rb").read() if n in files else ""))
            got.append((line, p.returncode, p.stdout, p.stderr.replace(WHO[w].encode() + b"/", b""), sorted(there)))
    return got

@example("cp and ln with names of one file, and links kept with -u")
def _(w):
    got = scenes(w, r"""
        mkdir s; echo x > s/a; ln s/a s/b; cp -a s d; rm d/b; cp -p s/b d/b; cp -a -u s/. d
        mkdir s; echo x > s/a; ln s/a s/b; cp -a s d; rm d/b; cp -p s/b d/b; cp -a --update=older s/. d
        mkdir s; echo x > s/a; ln s/a s/b; mkdir d; echo 1 > d/b; cp -a -u s/. d
        echo x > a; ln a b; mkdir d; echo 1 > d/a; echo 2 > d/b; cp -dpv -u a b d
        echo a > F; ln -s F l; cp -fl l l
        echo a > F; ln -s F l; cp -bl l l
        echo a > F; ln -s F l; ln l m; cp -bl l m
        echo a > F; ln -s F l; ln -s F m; cp -fl l m
        echo a > F; ln -s F l; cp -fsd l l
        echo a > F; ln -s F l; cp -fbs l l
        echo a > F; cp -f --backup F F; cp -bfv F F
        mkdir d; echo a > d/F; cp -fb -t d d/F; cp -fb d/F d; echo b > b; cp -fb b d/F d
        echo a > F; cp -f --backup=numbered F F; cp -bf ./F F
        echo a > F; ln -s F l; cp -bf l l; cp -bd l F
        echo a > F; ln -s F l; cp -bdf l l
        echo a > F; ln F G; cp -bf F G; cp -bd F G
        echo a > F; echo o > F~; cp -b F~ F; mv -b F~ F; cp -b ./F~ F
        echo a > F; echo o > F~; ln F~ t; mv -b t F
        echo a > a; echo b > b; ln b b~; ln -f --backup=simple a b
        echo a > a; echo b > b; ln b b~; ln -sfb a b
        echo a > a; echo b > b; ln b b~; mv -b a b
        echo a > F; ln F G; ln -b F G
        mkdir a b d; ln -s ../x a/f; echo hi > b/f; cp -d a/f b/f d
    """)
    return got

@example("holes into a pipe, filters that stop, few open files, and a folder that is gone")
def _(w):
    got = scenes(w, r"""
        truncate -s 100000 h; echo end >> h; truncate -s 300000 h; cp h /dev/stdout | sha256sum; cp --sparse=always h /dev/stdout | sha256sum
        truncate -s 3M h; mkfifo p; (sha256sum < p > o &); cp h p; sleep .3; rm p
        yes | timeout 9 split --filter='head -c1 > $FILE.n' -n r/2 -; echo $?
        for i in $(seq 32); do echo $i > f$i; done; ulimit -n 7; sort -n -m f*; sort -u -n -m f* f*; sort -n -m -o out f*
        mkdir q; cd q; rmdir ../q; ls; ls -a; ls -la; ls .; echo $?
        echo abcdefghijklmnopqrstuvwxyz > f; shred -n0 -z -s010 f; echo abcdefghijklmnopqrstuvwxyz > g; shred -n0 -z -s0x10 g; shred -s08 g
        mkdir t; touch t/a t/b; for n in 0x10 010 08 8k +8; do ls -C -T$n t; ls -C -w$n t; TABSIZE=$n COLUMNS=$n ls -C t; done
        for v in BLOCK_SIZE BLOCKSIZE DF_BLOCK_SIZE; do env $v=1M df -P /dev/shm | head -n1 | tr -s ' '; done; POSIXLY_CORRECT=1 BLOCK_SIZE=1M df -P /dev/shm | head -n1 | tr -s ' '
        mkdir -p a/b; ln -s a l; ln -s nope n; rmdir l/; rmdir -p l/b/; rmdir n/
    """)
    if os.geteuid() == 0: got += scenes(w, "mkdir -p a/b/c; mount --bind a a/b/c || exit 9; du a > /dev/null; echo $?; umount a/b/c")
    return got

@example("sysctl never leaves /proc/sys")
def _(w):
    if w == "gnu": return [500, []]
    tried = 0; up = "../" * 12; out = top[1:] + "/outside"; dotted = lambda n: n.translate(str.maketrans("./", "/.")); bad = []
    names = ["kernel/" + up + out, "-kernel/" + up + out, up + out, "kernel/./" + up + out, "kernel//" + up.replace("/", "//") + out, "/proc/sys/kernel/" + up + out, "kernel/random/" + up + out, "kernel/" + up + top[1:] + "/out*", "*/" + up + out, "kernel/..", "..", "kernel/" + up + "proc/self/environ"]
    names += [dotted(n) for n in names] + ["kernel." + dotted(up + out)]
    for name in names:
        for how in (["-n"], ["-e"], ["-N"], ["-b"], ["-r", "."], ["-w"], ["-q"], ["-p"], ["-p", "-"], ["--load"]):
            for strange in ([], ["strace", "-qq", "-o", "/dev/null", "-e", "trace=openat2", "-e", "inject=openat2:error=ENOSYS"]):
                write("outside", b"SECRET\n"); line = name + "=7"; inp = b""; args = how + ["--", name]
                if how[0] in ("-w", "-q"): args = how + ["--", line]
                if how[0] in ("-p", "--load"): write("conf", line.encode() + b"\n"); inp = line.encode() + b"\n"; args = how if how[1:] else ["--load=conf"]
                p = subprocess.run(strange + [WHO[w] + "/sysctl", *args], input=inp, capture_output=True, env={**ENV, "MARK": "SECRET"}, timeout=10)
                tried += 1
                if open("outside", "rb").read() != b"SECRET\n" or b"SECRET" in p.stdout or b"/.." in name.encode() and p.returncode == 0 and how != ["-e"]: bad.append((how, name, p.returncode, p.stdout[:80], p.stderr[:80]))
    # A NUL ends a name for the kernel, but not for who looks for parts of it.
    for line in (b"kernel/..\0x/../../" + out.encode() + b"=7\n", b"kernel/../../../" + out.encode() + b"\0=7\n"):
        p = subprocess.run([WHO[w] + "/sysctl", "-p", "-"], input=line, capture_output=True, env=ENV, timeout=10)
        if p.returncode == 0 or open("outside", "rb").read() != b"SECRET\n": bad.append((line, p.returncode, p.stderr))
    return [tried, bad[:5]]

@example("what never ends, what isn't there, and sort onto its own input with few open files")
def _(w):
    got = scenes(w, r"""
        for n in 1 4096 100000; do timeout 9 tail -c $n /dev/zero | wc -c; done; timeout 9 tail -c 3 < /dev/zero | od -c
        echo bar | timeout 9 tail -f - MISSING; echo $?; echo bar | timeout 9 tail -q -f MISSING - M2; echo $?; echo bar | timeout 9 tail -f -
        seq 3 > out; ulimit -n 10; sort -m --batch-size=7 -o out out out out out out out out out out out; echo $?
        echo 1 > out; echo 2 > b; ulimit -n 6; sort -m -o out b out b out b out; echo $?
        echo 1 > out; echo 2 > b; ulimit -n 7; sort -m --batch-size=2 -o out b out b out b out; echo $?
        echo a > F; ln F G; ln -s F l; cp -dl l F; echo $?; cp -dlf l G; echo $?
        od -j 4096 /sys/kernel/profiling; echo $?; od -An -c -j 1 /sys/kernel/profiling
        shuf -n0 nope; echo $?; shuf -n0 -o out nope; echo $?
        dd count=00x99999999999999999999 if=/dev/zero of=/dev/null status=none; echo $?; dd skip=99999999999999999999x0 if=/dev/null status=none; echo $?
        export TZ=UTC _POSIX2_VERSION=199209; touch 0102030499 f; stat -c %Y f; touch 0102030468 g; touch 1302030499 h
        for t in ls expr env cmp sort cp; do command $t --help > /dev/full; echo $?; done 2> /dev/null
    """)
    # With too few even for that, the file that is read and written stays as it was.
    with tempfile.TemporaryDirectory(dir=top) as d:
        write(d + "/out", b"1\n2\n"); p = subprocess.run(["bash", "-c", "ulimit -n 5; sort -m -o out out out"], cwd=d, env={**ENV, "PATH": WHO[w] + ":/usr/bin:/bin"}, capture_output=True); got.append(open(d + "/out", "rb").read() in (b"1\n2\n", b"1\n1\n2\n2\n") and (p.returncode == 0) == (len(open(d + "/out").read()) == 8))
    return got

@example("bc calculates, and its library knows the last digit")
def _(w):
    got = []
    for p in ("scale=20; 1/3; 2^200; -7%3; 7.5%2.25; 1.5^-3; sqrt(2); .5; -.5; 0.00; 2^-2; -3^2; 2^3^2", "ibase=16; FF; F.8; ibase=A; obase=2; 5.5; obase=17; -300.5; obase=1000; 1234567.891", "a=b=3; a++ + ++a; a; x[1.9]=3; x[1]; (a=7); 1+c=3; !a+1; 0&&(a=5); a; a=3<5",
              "define f(n){if(n<2) return(n); return(f(n-1)+f(n-2))}\nf(20); define", "define f(a[],*b[]){a[0]=1;b[0]=2}\nx=f(y[],z[]); y[0]; z[0]", "for(i=0;i<5;i++){if(i==1)continue;if(i==4)break;i}; while(i) {i-=2;print i,\"\\t\\q\\n\"}", "1/0; 5\n6\nsqrt(-1)\nf(1)\n7", "print 2^100,2^200,2^300", "5;quit;6", "if (0) halt; 1; halt; 2", "length(.001); length(1.230); scale(1.230); last; .+1", "ibase=2; 4.07; 1.9"):
        r = subprocess.run([WHO[w] + "/bc"], input=p.encode() + b"\n", capture_output=True, env=ENV, timeout=9); got.append((p, r.returncode, r.stdout, r.stderr.count(b"error")))
    # The truth is the original's with more digits, cut off: its own last one isn't always right.
    for s in (5, 20, 60):
        for x in ("s(1)", "s(100)", "c(-3)", "c(.5)", "a(10)", "a(.1)", "l(2)", "l(1000)", "l(.001)", "e(1)", "e(-5)", "e(30.5)", "j(0,1)", "j(2,3.5)", "j(-1,2)"):
            more = 25 if w == "gnu" else 0; v = subprocess.run([WHO[w] + "/bc", "-l"], input=f"scale={s + more};{x}\n".encode(), capture_output=True, env={**ENV, "BC_LINE_LENGTH": "0"}).stdout.decode().strip(); got.append((x, s, v[:v.index(".") + 1 + s]))
    return got

@example("no time isn't no limit, and touch, chroot, tee, nice and cksum at their edges")
def _(w):
    got = scenes(w, r"""
        for d in 1e-10000 1e-5000d 0x1p-99999 0.0000000001; do timeout $d sleep 1; echo $?; done; timeout 0 true; echo $?; bash -c "timeout -k 1e-9999 .05 sh -c 'trap \\"\\" TERM; sleep 1'; echo \\$?" 2> /dev/null
        echo a > f; cksum --base64 --raw f; echo $?; for l in 'SHA256 (f) = zz' bad 'MD5 (f) = zz' 'BLAKE2b-7 (f) = x'; do echo "$l"; done > s; cksum --warn --check s; echo $?
        chmod 777 .; echo x > f; chmod 666 f; touch -d 2001-01-01 f
        for a in "-d now" "-d today" "-h -d now" "-d now -a" "-d now -m" "-a" "-t 200001010000" "-r /" "-d yesterday" "-d now -r /"; do touch -d 2001-01-01 f; setpriv --reuid 1001 --regid 1001 --clear-groups $(command -v touch) $a f; [ $(stat -c %Y f) -gt 1000000000 ]; echo "$a $?"; done
        PATH=$PATH:/usr/sbin; for s in 65534: 65534 12345: +65534: 65534:0 : 12345:5; do chroot --userspec=$s / id -u; chroot --userspec=$s / id -g; done
        setpriv --reuid 1001 --regid 1001 --clear-groups $(command -v nice) -n -1 echo ran 2> /dev/full; echo $?
    """)
    # The reader goes while nothing comes in: only where a pipe may go without a word is that seen at once.
    for how in (["-p"], ["--output-error=exit-nopipe"], ["--output-error=warn"], []):
        (ri, wi), (ro, wo) = os.pipe(), os.pipe(); p = subprocess.Popen([WHO[w] + "/tee", *how], stdin=ri, stdout=wo, stderr=subprocess.DEVNULL); os.close(ri); os.close(wo); os.write(wi, b"first\n"); os.read(ro, 99); os.close(ro)
        try: early = p.wait(.4)
        except subprocess.TimeoutExpired: early = "waits"
        try: os.write(wi, b"more\n")
        except BrokenPipeError: pass
        os.close(wi); got.append((how, early, p.wait(5)))
    return got

@example("column counts hidden columns from the end, and whereis knows endings")
def _(w):
    return scenes(w, r"""
        for a in "-H -1" "-H -2" "-H 1,-1" "-H -1,-2" "-H -2,-1" "-H -9" "-H -1 -O 3,1" "-H -1 -N A,B,C,D" "-R -2"; do printf 'a b c d\nee ff gg hh\n1 2\n' | column -t $a; done
        mkdir b m s; touch b/ls b/ls.1 b/ls.exe m/ls m/ls.1 m/ls.1.gz m/ls.1p.gz m/ls.1.lzma m/ls.so.1 m/ls.n s/ls.c s/s.ls s/ls,v s/ls.tar.gz s/ls.java; ln -s b l; for n in ls ls.1 ls.1.gz ls.c ls.tar ls.so; do for k in "-b -B l" "-m -M m/../m" "-s -S ./s"; do whereis $k -f $n | sed 's#/[^ ]*/w*##g' | tr ' ' '\n' | sort; done; done
    """)

@example("names with control codes, as the original cleans them")
def _(w):
    got = []
    for odd in (b"\x1b[31m", b"\x07", b"\x7f", b"\xc2\x9b31m", b"\xff", b"\xe2\x82", b"\xe2\x80\xa8", b"\xcd\xb8", b"\xc3\xa9", b"\xf0\x9f\x98\x80"):
        name = b"a" + odd + b"z"
        for loc in ("C.UTF-8", "C"):
            with tempfile.TemporaryDirectory(dir=top) as d:
                open(d.encode() + b"/" + name, "wb").write(b"hi\n"); write(d + "/list", name + b"\n")
                for c in (["file", name], ["file", "-i", name], ["file", "-f", "list"], ["file", name + b"Q"]): p = subprocess.run([WHO[w] + "/" + c[0], *c[1:]], cwd=d, env={"LC_ALL": loc}, capture_output=True); got.append((p.returncode, p.stdout, p.stderr))
    return got

@example("file says what it can't read, and knows keys")
def _(w):
    if not os.path.exists(WHO["gnu"] + "/file"): return []
    key = lambda way, tag=0x99: bytes([tag, 1, 13, 4, 0x65, 0x53, 0xf1, 0, way, 8, 0]) + b"\x91" * 256 + b"\0\x11\1\0\1"; user = b"\xb4\5t <t>"; sign = b"\x88\4\4\x13\1\x08"
    for name, data in {"rsa": key(1) + user + sign, "dsa": key(17) + sign + sign, "ec": key(22) + user + sign, "secret": key(1, 0x95) + user + sign, "sub": key(1) + b"\xb8\1\4" + user, "user": key(1) + user, "alone": key(1)}.items(): write("key-" + name, data)
    got = [run(w, ["file", *o, "key-" + n]) for o in ([], ["-i"], ["--mime-type"]) for n in ("rsa", "dsa", "ec", "secret", "sub", "user", "alone")]
    write("closed", b"text\n"); os.chmod("closed", 0)
    if not os.path.lexists("nowhere"): os.symlink("gone", "nowhere")
    drop = (lambda: os.setuid(65534)) if os.geteuid() == 0 else None; os.chmod(top, 0o755)
    return got + [run(w, ["file", *o, n], drop) for o in ([], ["-i"], ["--mime-type"], ["--mime-encoding"], ["-L", "-i"]) for n in ("closed", "nowhere") if (o, n) != (["--mime-encoding"], "nowhere")]

@example("head and tail find the last 20 lines across an 8 KiB boundary")
def _(w):
    got = []
    for cut in (262143, 262144, 262145):
        for end in (b"", b"\n"):
            # The separator just before the suffix falls in either the second or third read from the end.
            write("suffix", b"p" * (cut - 1) + b"\n" + b"x" * 8192 + b"\n" + b"y\n" * 18 + b"z" + end)
            for tool, count in (("tail", "20"), ("head", "-20")):
                got.append(run(w, [tool, "-n", count, "suffix"]))
    return got

@example("cat leaves the file positions after an append or a short copy")
def _(w):
    data = bytes(range(256)) * 2400
    got = []
    for same, mode, start in ((True, "ab", 0), (True, "ab", len(data)), (False, "ab", 37), (False, "r+b", 37)):
        write("source", data)
        write("dest", b"prefix")
        name = "source" if same else "dest"
        def before():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            limits(FSIZE=1024 if same else 5)()
        with open("source", "rb", buffering=0) as src, open(name, mode, buffering=0) as dst:
            src.seek(start)
            dst.seek(2)
            p = subprocess.run(["cat"], executable=f"{WHO[w]}/cat", stdin=src, stdout=dst,
                               stderr=subprocess.PIPE, env=ENV, preexec_fn=before, timeout=5)
            with open(name, "rb") as result:
                got.append((p.returncode, p.stderr, src.tell(), dst.tell(), result.read()))
    return got

@example("cp reports failed transfers and keeps the bytes already copied")
def _(w):
    got = []
    for op, error, when in (("ioctl", "ENOSPC", 1), ("copy_file_range", "EIO", 1),
                            ("copy_file_range", "EINTR", 1), ("copy_file_range", "EXDEV", 2),
                            ("copy_file_range", "EIO", 2)):
        with tempfile.TemporaryDirectory(dir=top) as d:
            write(d + "/in", bytes(range(256)) * 512)
            write(d + "/next", b"second")
            os.mkdir(d + "/out")
            cmd = ["strace", "-f", "-qq", "-o", "log", "-e", "trace=ioctl,copy_file_range,execve"]
            if op == "copy_file_range": cmd += ["-e", "inject=ioctl:error=EOPNOTSUPP"]
            cmd += ["-e", f"inject={op}:error={error}:when={when}", f"{WHO[w]}/cp", "in", "next", "out/"]
            p = subprocess.run(cmd, cwd=d, env=ENV, capture_output=True, timeout=10)
            with open(d + "/log") as f: trace = f.read()
            assert trace.count("execve(") == 1 and any(op + "(" in line and "INJECTED" in line for line in trace.splitlines())
            with open(d + "/out/in", "rb") as first, open(d + "/out/next", "rb") as second:
                got.append((op, error, when, p.returncode, p.stdout, p.stderr, first.read(), second.read()))
    def before():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        limits(FSIZE=5)()
    # A real short copy followed by a successful -f handover still has to fail.
    with tempfile.TemporaryDirectory(dir=top) as d:
        write(d + "/in", b"x" * 8192)
        write(d + "/next", b"second")
        os.mkdir(d + "/out")
        write(d + "/out/next", b"old")
        os.chmod(d + "/out/next", 0o444)
        result = run(w, ["cp", "-f", "in", "next", "out"], before, cwd=d)
        with open(d + "/out/in", "rb") as first, open(d + "/out/next", "rb") as second:
            got.append((result, first.read(), second.read()))
    # Restrict injection to the operand, away from the loader and the next copy.
    # A second attempt can make a one-off error disappear or repeat a persistent one.
    for existing in (False, True):
        for op, name, error, when in (
            ("close", "out/in", "EIO", "1"), ("close", "out/in", "ENOSPC", "1+"),
            ("close", "in", "EIO", "1"), ("read", "in", "EIO", "2"),
            ("write", "out/in", "ENOSPC", "1"), ("write", "out/in", "EIO", "2"),
            ("write", "out/in", None, None), ("ftruncate", "out/in", "ENOSPC", "1"),
        ):
            with tempfile.TemporaryDirectory(dir=top) as d:
                write(d + "/in", bytes(range(256)) * 1100)
                if op == "ftruncate": os.truncate(d + "/in", 1 << 20)
                write(d + "/next", b"second")
                os.mkdir(d + "/out")
                if existing: write(d + "/out/in", b"old")
                target = d + "/" + name
                cmd = ["strace", "-f", "-qq", "-y", "-o", "log", "-P", target,
                       "-e", "trace=ioctl,copy_file_range,read,write,close,ftruncate"]
                if op == "read": cmd += ["-P", d + "/out/in"]
                if op != "close": cmd += ["-e", "inject=ioctl:error=EOPNOTSUPP"]
                if op in ("read", "write"): cmd += ["-e", "inject=copy_file_range:error=EXDEV"]
                if error: cmd += ["-e", f"inject={op}:error={error}:when={when}"]
                cmd += [f"{WHO[w]}/cp", "-f", "in", "next", "out/"]
                p = subprocess.run(cmd, cwd=d, env=ENV, preexec_fn=None if error else before, capture_output=True, timeout=10)
                with open(d + "/log") as f: lines = list(f)
                hits = [l for l in lines if op + "(" in l and f"<{target}>" in l and ("INJECTED" in l if error else l.endswith("= 5120\n"))]
                assert len(hits) == 1, (op, name, hits)
                if op in ("read", "write"): assert sum("copy_file_range(" in l and "EXDEV" in l for l in lines) == 1
                with open(d + "/out/in", "rb") as first, open(d + "/out/next", "rb") as second:
                    got.append((existing, op, name, error, p.returncode, p.stdout, p.stderr, first.read(), second.read()))
    return got

@example("cp stops at a failed sparse seek and keeps earlier extents")
def _(w):
    got = []
    for name, when, seek in (
        ("in", 1, "0, SEEK_DATA"), ("in", 2, "8192, SEEK_HOLE"), ("in", 3, "8192, SEEK_SET"),
        ("in", 4, "12288, SEEK_DATA"), ("in", 5, "36864, SEEK_HOLE"), ("in", 6, "36864, SEEK_SET"),
        ("out/in", 1, "8192, SEEK_CUR"), ("out/in", 2, "24576, SEEK_CUR"),
    ):
        errors = [("EIO", ""), ("EIO", "+")]
        if name == "in" and when == 1: errors += [("EINVAL", ""), ("EOPNOTSUPP", "")]
        if name == "in" and when in (4, 5): errors += [("ENXIO", ""), ("EINVAL", "")]
        for error, repeat in errors:
            with tempfile.TemporaryDirectory(dir=top) as d:
                scan = when == 1 and error in ("EINVAL", "EOPNOTSUPP")
                with open(d + "/in", "wb") as f:
                    f.truncate(1 << 20 if scan else 131072)
                    for offset in (8192, 36864, 110592):
                        f.seek(offset)
                        f.write(b"x" * 4096)
                    if scan:
                        f.seek(3 << 18)
                        f.write(b"after a long hole")
                write(d + "/next", b"second")
                os.mkdir(d + "/out")
                if repeat: write(d + "/out/in", b"old")
                target = d + "/" + name
                cmd = ["strace", "-f", "-qq", "-y", "-o", "log", "-P", target, "-e", "trace=lseek"]
                if scan: cmd += ["-P", d + "/out/in"]
                cmd += ["-e", f"inject=lseek:error={error}:when={when}{repeat}", f"{WHO[w]}/cp", "-f", "in", "next", "out/"]
                p = subprocess.run(cmd, cwd=d, env=ENV, capture_output=True, timeout=10)
                with open(d + "/log") as f: lines = list(f)
                hits = [l for l in lines if "INJECTED" in l]
                assert len(hits) == 1 and f"<{target}>, {seek})" in hits[0], hits
                skips = [l.split(">, ")[1].split(",")[0] for l in lines if "SEEK_CUR" in l]
                with open(d + "/in", "rb") as src, open(d + "/out/in", "rb") as first, open(d + "/out/next", "rb") as second:
                    got.append((name, when, error, repeat, skips, p.returncode, p.stdout, p.stderr, os.fstat(first.fileno()).st_blocks,
                                first.read(), second.read(), src.read()))
    return got

@example("head -c -N reports a failed position check and continues with the next file")
def _(w):
    write("next", b"second file\n")
    got = []
    for name in ("source", "-"):
        for error, start, size in (("EIO", 0, 65536), ("EIO", 37, 4096), ("ESPIPE", 37, 65536), ("EINVAL", 37, 65536)):
            write("source", (bytes(range(251)) * 262)[:size])
            with open("source", "rb", buffering=0) as src:
                src.seek(start)
                cmd = ["strace", "-f", "-qq", "--argv0=head", "-o", "log", "-e", "trace=execve,execveat,lseek",
                       "-e", "inject=execve:error=ENOENT:when=1+", "-e", f"inject=lseek:error={error}:when=1",
                       f"{WHO[w]}/head", "-c", "-5", name]
                if start: cmd.extend([name, "next"])
                p = subprocess.run(cmd, stdin=src, env=ENV, capture_output=True, timeout=10)
                with open("log") as f: trace = f.read()
                assert trace.count("execve(") == 1 and "execveat(" not in trace
                assert any("0, SEEK_CUR)" in l and "INJECTED" in l for l in trace.splitlines())
                got.append((name, error, start, p.returncode, p.stderr, src.tell(), src.read(16), p.stdout))
    return got

@example("head -c -N leaves shared stdin at the failed output block")
def _(w):
    write("source", bytes(range(251)) * 1300)
    got = []
    for start, rest in ((0, []), (37, []), (37, ["-", "missing"])):
        for kb in (None, 5, 8, 17, 64, 265):
            def before():
                signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
                limits(FSIZE=kb)()
            with open("source", "rb", buffering=0) as src, open("/dev/full" if kb is None else "out", "w+b") as dst:
                src.seek(start)
                cmd = ["strace", "-f", "-qq", "--argv0=head", "-o", "log", "-e", "trace=execve,execveat",
                       "-e", "inject=execve:error=ENOENT:when=1+", f"{WHO[w]}/head", "-c", "-5", *rest]
                p = subprocess.run(cmd, stdin=src, stdout=dst, stderr=subprocess.PIPE, env=ENV,
                                   preexec_fn=before if kb else None, timeout=5)
                with open("log") as f: trace = f.read()
                assert trace.count("execve(") == 1 and "execveat(" not in trace
                if kb: dst.seek(0)
                got.append((start, rest, kb, p.returncode, p.stderr, src.tell(), src.read(16), dst.read() if kb else b""))
    return got

@example("dd past the system's memory: the blocks begin at borders of pages, whatever the sizes")
def _(w): return scenes(w, "\n".join("seq 50000 | head -c %d > a; dd if=a of=b status=none %s" % (size, o) for size in (262144, 200001) for o in (
    "iflag=direct bs=4096", "oflag=direct bs=64k", "iflag=direct oflag=direct bs=1M", "iflag=direct ibs=4096 obs=12288", "ibs=1000 obs=4096 oflag=direct", "oflag=direct bs=4096 conv=ucase",
    "iflag=direct oflag=direct bs=4096 skip=3 seek=2", "oflag=direct bs=4096 conv=sync", "oflag=direct bs=4096 conv=sparse")) + "".join(f"\ndd if=/dev/zero of=/dev/full count=1 status=none {o}" for o in ("", "bs=512", "obs=1024", "ibs=1024 obs=512")))

# A file that changes while it is read.

def cut(who, words, name, size, to, wait=.15):
    """The reader of the output waits, and meanwhile the file is cut."""
    write(name, size); r, w = os.pipe(); p = subprocess.Popen(words, executable=f"{WHO[who]}/{words[0]}", env=ENV, stdout=w, stderr=subprocess.PIPE); os.close(w); time.sleep(wait); os.truncate(name, to)
    while os.read(r, 1 << 16): pass
    os.close(r); e = p.stderr.read(); return p.wait(), e
@example("head -c -N, head -n -N: the file shrinks while it is printed")
def _(w): d = b"".join(b"%d\n" % i for i in range(1, 60001))[:300000]; return [cut(w, ["head", o, n, "f"], "f", d, 100000) for o, n in (("-c", "-5"), ("-n", "-1"), ("-n", "-200"))]
@example("head -n -N, tail -n N: the file is cut between the look at its size and the search")
def _(w):
    got = []
    for words, to in ((["head", "-n", "-100", "f"], 1572864), (["head", "-n", "-100", "f"], 3139000), (["tail", "-n", "100", "f"], 1572864), (["tail", "-n", "100", "f"], 1572870)):
        write("f", b"".join(b"%023d\n" % i for i in range(1, 131073))); p = subprocess.Popen(["strace", "-qq", "-o", "/dev/null", "-P", "f", "-e", "trace=lseek", "-e", "inject=lseek:delay_enter=700ms:when=1", f"{WHO[w]}/{words[0]}"] + words[1:], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        time.sleep(.35); os.truncate("f", to); out = p.stdout.read(); got.append((p.wait(), len(out), out[:60], out[-60:]))
    return got

@example("head -n -N: the file is cut inside its last 8 KB before the first read")
def _(w):
    got = []
    for n, size, to in (("-2", 1638600, 1638400), ("-2", 1638600, 1638404), ("-100", 20000, 16384), ("-3000", 1638600, 1638400), ("-2", 1638600, 1600000)):
        write("f", b"".join(b"%07d\n" % i for i in range(1, 204826))[:size]); p = subprocess.Popen(["strace", "-qq", "-o", "/dev/null", "-P", "f", "-e", "trace=read", "-e", "inject=read:delay_enter=600ms:when=1", f"{WHO[w]}/head", "-n", n, "f"], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        time.sleep(.3); os.truncate("f", to); out = p.stdout.read(); got.append((p.wait(), len(out), out[-20:]))
    return got

# Memory that isn't given.

@example("sort: a file that says it is empty, 12 MB allowed")
def _(w): return [run(w, ["sort", "/proc/kallsyms"], limits(AS=12000)), run(w, ["sort"], limits(AS=12000), stdin=open("/proc/kallsyms"))]
@example("sort: a thousand small files with long names, 6 MB allowed")
def _(w):
    d = "n" * 180; os.makedirs(d, exist_ok=True)
    for i in range(1000): write(f"{d}/{i:04}", b"\n" * (76 if i < 999 else 876))
    return [run(w, ["sort"] + [f"{d}/{i:04}" for i in range(1000)], limits(DATA=kb)) for kb in (4500, 6000, 7500)]
@example("sort: 100 MB, less than that allowed, from a file and through a pipe")
def _(w):
    if not os.path.exists("large"): write("large", b"".join(b"%d some words to fill the line up\n" % (i * 7919 % 2500000) for i in range(2500000)))
    return [run(w, ["sort", "large"], limits(AS=100000)), run(w, ["sort", "-k2,2", "-k1,1n"], limits(AS=60000), stdin=subprocess.Popen(["cat", "large"], stdout=subprocess.PIPE).stdout)]
@example("sort: a file that grows from a few lines to 40 MB once its size is known, 30 MB allowed")
def _(w):
    one = b"".join(b"%d\n" % (i * 7919 % 200000) for i in range(200000)); write("g", one[:1000])
    p = subprocess.Popen(["strace", "-f", "-qq", "-o", "/dev/null", "-P", "g", "-e", "trace=read,mmap", "-e", "inject=read,mmap:delay_enter=900ms:when=1", "sh", "-c", 'ulimit -v 30000; exec "$0" g', f"{WHO[w]}/sort"], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(.5)
    with open("g", "ab") as f: f.write(one * 31)
    out, e = p.communicate(); return p.returncode, len(out), hash(out), e
@example("sort: short lines first, long ones after them: no more memory than the text calls for")
def _(w):
    got = []; write("s", b"\n" * 65536 + (b"x" * 99 + b"\n") * 250000); write("one", b"z\n")
    for words, src in ((["sort"], "s"), (["sort", "s", "one"], "one"), (["sort", "-n"], "s")):
        p = subprocess.Popen(words, executable=f"{WHO[w]}/sort", env=ENV, stdin=open(src), stdout=subprocess.PIPE); n = 0
        while d := p.stdout.read(1 << 16): n += len(d)
        _, status, use = os.wait4(p.pid, 0); p.returncode = status; got.append((status, n, use.ru_maxrss < 300000))
    return got
@example("sort: little memory, in small steps")
def _(w):
    write("e", b"\n" * 115200); write("h", b"".join(b"%d a%d\n" % (i * 7919 % 99991, i % 77) for i in range(150000))); got = []
    for kb in range(7200, 16000, 400):
        for words in (["sort", "-u", "e"], ["sort", "-k2", "h"], ["sort", "-V", "h"], ["sort", "h"]):
            if run("gnu", words, limits(AS=kb))[0] == 0: got.append((kb, words, run(w, words, limits(AS=kb))))
    return got
@example("sums of files over 1 MB with little memory")
def _(w):
    write("f", b"\0" * 1048577)
    return [(t, kind, kb, got) for t in ("md5sum", "sha1sum", "sha256sum", "sha384sum", "sha512sum", "b2sum") for kind, some in (("DATA", (750, 1000, 2000, 3000, 4500)), ("AS", (1500, 4400, 4500, 5250, 5500))) for kb in some for got in [run(w, [t, "f"], limits(**{kind: kb}))] if fair(t, kind, kb)]
def fair(tool, kind, kb):
    """Whether the original can start at all."""
    key = tool, kind, kb
    if key not in FAIR: FAIR[key] = run("gnu", [tool, "f"], limits(**{kind: kb}))[0] == 0
    return FAIR[key]
FAIR = {}
@example("sums of files over 1 MB with so little memory that the original can't start: the right sum or a plain message, from where bcore itself fits")
def _(w):
    write("f", b"\0" * 1048577); bad = []
    for t in ("sha1sum", "sha256sum", "b2sum"):
        right = run("gnu", [t, "f"])
        for kb in (4400, 4500, 5250, 5500):
            got = run(w, [t, "f"], limits(AS=kb))
            if w == "ours" and got != right and got != (1, b"", f"{t}: memory exhausted\n".encode()): bad.append((t, kb, got))
    return bad
@example("expr with a long text, a large pattern or deep brackets, and little memory")
def _(w):
    x = "a" * 120000; y = "ab/" * 40000; plain = lambda r: (3, b"", b"expr: memory exhausted\n") if r[0] == 3 and b"memory" in r[2] else r; return [plain(run(w, ["expr"] + e, limits(DATA=kb))) for e in ([x, ":", ".*"], [y, ":", ".*/\\([^/]*\\)b/$"], ["a", ":", "a\\{200\\}" * 40], ["length", x], ["("] * 250 + ["1"] + [")"] * 250) for kb in (6000, 12000)]

# Pipes.

def drain(who, words, flags, size):
    r, w = os.pipe2(flags); p = subprocess.Popen(words, executable=f"{WHO[who]}/{words[0]}", env=ENV, stdout=w); os.close(w); n = 0
    while d := os.read(r, size): n += len(d); time.sleep(.001)
    os.close(r); return n, p.wait()
@example("a pipe that keeps packets apart: no byte is lost between two files")
def _(w): write("a", (b"y" * 99 + b"\n") * 21011 + b"z" * 52); write("b", b"b\n" * 100); return [drain(w, c, os.O_DIRECT, 4096) for c in (["cat", "a", "b"], ["head", "-n", "-1", "a", "b"], ["tail", "-n", "+2", "a", "b"], ["head", "-c", "-5", "a"])]
@example("a pipe keeps its size: who writes too much is stopped, and the next one finds it as it was")
def _(w):
    write("z", b"\0" * 2097152); got = []
    for words in (["head", "-c", "1048576", "z"], ["cat", "z"], ["tail", "-c", "+2", "z"]):
        r, o = os.pipe(); size = fcntl.fcntl(r, 1032); p = subprocess.Popen(words, executable=f"{WHO[w]}/{words[0]}", env=ENV, stdout=o); os.close(o); time.sleep(.3); after = fcntl.fcntl(r, 1032); os.read(r, 10); os.close(r); got.append((p.wait(), size == after))
    return got
@example("tail -n +100 copies bytes into the pipe before the file changes")
def _(w):
    prefix = b"x\n" * 99
    # End on a full 64 KiB read so the last byte goes through the main copy loop.
    length = (3 << 20) - len(prefix)
    write("mutable", prefix + b"a" * length)
    # Leave the last byte in the kernel pipe, with no buffered reader in front of it.
    with subprocess.Popen(["tail", "-n", "+100", "mutable"], executable=f"{WHO[w]}/tail",
                          stdout=subprocess.PIPE, bufsize=0, env=ENV) as p:
        left = length - 1
        while left:
            chunk = p.stdout.read(min(left, 65536))
            if not chunk: break
            left -= len(chunk)
        status = p.wait(timeout=10)
        with open("mutable", "r+b") as f:
            f.seek(-1, os.SEEK_END)
            f.write(b"b")
        return status, left, p.stdout.read()

@example("seq into a full pipe that isn't waited for")
def _(w):
    got = []
    for words in (["seq", "100000"], ["seq", "1", "3", "900000"], ["seq", "9000000", "-7", "1"]):
        r, o = os.pipe(); os.set_blocking(o, False); p = subprocess.run(words, executable=f"{WHO[w]}/{words[0]}", env=ENV, stdout=o, stderr=subprocess.PIPE); os.close(o); n = 0
        while d := os.read(r, 1 << 16): n += len(d)
        os.close(r); got.append((n > 60000, p.returncode, p.stderr))  # how much of a write a pipe takes depends on its size
    return got

# The start.

@example("SIGILL blocked, and already waiting when the program starts")
def _(w):
    def before(waits):
        def set():
            signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGILL})
            if waits: os.kill(os.getpid(), signal.SIGILL)
        return set
    return [run(w, c, before(waits)) for waits in (False, True) for c in (["true"], ["seq", "3"], ["expr", "1", "+", "2"])]

# Locales.

@example("the order of texts, where only a part of the locale is a real one")
def _(w):
    envs = [e for e in ({"LC_COLLATE": "en_US.UTF-8"}, {"LC_CTYPE": "C", "LANG": "en_US.UTF-8"}, {"LC_COLLATE": "et_EE.UTF-8"}, {"LC_COLLATE": "tr_TR.UTF-8"}, {"LC_COLLATE": "en_US.iso88591"}) if all(v == "C" or v.lower().replace("-", "") in LOCALES for v in e.values())]
    write("l", b"b\nB\na\nA\nz\nZ\ni\nI\n"); return [run(w, c, env={"PATH": "/usr/bin:/bin", **e}) for e in envs for c in (["expr", "a", "<", "B"], ["expr", "B", "<=", "a"], ["expr", "z", ">", "T"], ["expr", "a", "=", "A"], ["sort", "l"], ["uniq", "-i", "l"])]

bad = 0; began = time.time()
missing = [l for l in ("en_US.UTF-8", "et_EE.UTF-8", "tr_TR.UTF-8", "en_US.iso88591") if l.lower().replace("-", "") not in LOCALES]
if missing: print("not installed, so not tried:", " ".join(missing))
def short(x): s = repr(x); return s if len(s) < 260 else s[:255] + "..."
for name, f in EXAMPLES:
    if a.only and not any(o in name for o in a.only.split(",")): continue
    got = {}
    for w in WHO:
        try: got[w] = f(w)
        except Exception as e: got[w] = f"{type(e).__name__}: {e}"
    if got["gnu"] != got["ours"] or isinstance(got["gnu"], str):
        bad += 1; print(f"DIFFERS: {name}")
        for g, o in zip(got["gnu"], got["ours"]) if not isinstance(got["gnu"], str) and not isinstance(got["ours"], str) and len(got["gnu"]) == len(got["ours"]) else [(got["gnu"], got["ours"])]:
            if g != o: print(f"  gnu  {short(g)}\n  ours {short(o)}"); break
    elif a.v: print("same:", name)
print(f"{len(EXAMPLES)} examples, {bad} differ, {time.time() - began:.0f} seconds"); os.chdir("/"); shutil.rmtree(top); sys.exit(bad > 0)
