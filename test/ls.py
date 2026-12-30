#!/usr/bin/env python3
"""Compare native ls with GNU 9.7 on pipes and real pseudo-terminals.

ls.py OURS                       fixed calls, each checked not to start the original (needs strace)
ls.py OURS ORIGINALS SECONDS     random calls: every option, colors, sizes, times, zones, locales and terminals
"""
import collections, errno, fcntl, os, pty, shutil, struct, subprocess, sys, tempfile, termios
from pathlib import Path

binary = Path(sys.argv[1]).resolve()

def random_calls(original, seconds):
    import random, socket, time
    seed = int(time.time()) * 100 + os.getpid() % 100; r = random.Random(seed); print("seed", seed)
    def grow(top):
        names = ["a", "b", "B", "c.txt", "d.TXT", "e.tar.gz", "f1", "f10", "f2", "f02", ".hid", "x y", "it's", "-n", "é", "漢字", "a\nb", "t\t", "q\"q", "$v", "back\\", "z~", "raw\udcff", "x:y", "#h", "~t", "{b", "a=b", "wide한", "n\u0301", "no.ext.", ".a.b", "10", "9", "p@q", "g>h", "s*"]
        dirs = [top]
        for _ in range(r.randrange(3, 26)):
            d = r.choice(dirs); p = f"{d}/{r.choice(names)}"
            if os.path.lexists(p): continue
            k = r.random()
            if k < .22: os.mkdir(p); dirs.append(p); os.chmod(p, r.choice([0o755, 0o777, 0o1777, 0o1755, 0o700, 0o2755]))
            elif k < .4: os.symlink(r.choice(["a", "b", "gone", "..", ".", "c.txt", "loop", "f1", "x y", "/dev/null"]), p)
            elif k < .44: os.mkfifo(p)
            elif k < .47:
                try: s = socket.socket(socket.AF_UNIX); s.bind(p); s.close()
                except (OSError, UnicodeError): pass
            elif k < .52 and any(os.path.isfile(x) for x in made): os.link(r.choice([x for x in made if os.path.isfile(x) and not os.path.islink(x)] or [__file__]), p) if [x for x in made if os.path.isfile(x) and not os.path.islink(x)] else None
            else:
                with open(p, "wb") as f: f.truncate(r.choice([0, 0, 1, 5, 999, 1000, 1023, 1024, 1025, 5000, 99999, 10**6, 3 * 10**9]))
                os.chmod(p, r.choice([0o644, 0o755, 0o4755, 0o2755, 0o600, 0o0, 0o444]))
                if r.random() < .06: os.setxattr(p, "system.posix_acl_access", struct.pack("<I", 2) + b"".join(struct.pack("<HHI", *x) for x in ((1, 6, 2**32 - 1), (2, 5, os.getuid()), (4, 4, 2**32 - 1), (16, 7, 2**32 - 1), (32, 0, 2**32 - 1))))
            if not os.path.lexists(p): continue
            made.append(p)
            at = r.choice([now, now, now - 100, now - 10**7, now - 2 * 10**7, 0, 86400 * 365 * 40, now + 10**6, 981173106, -5 * 10**8]) * 10**9 + r.choice([0, 0, 5, 999999999])
            os.utime(p, ns=(max(at + 10**9, now * 10**9 - r.randrange(5000) * 10**9), at), follow_symlinks=False)  # so that reading a folder leaves the time of access
    options = "-a -A -l -l -l -t -t -t -r -r -S -R -R -d -1 -C -x -m -F -p -L -H -h -i -s -n -g -o -G -k -c -u -U -f -v -X -B -Q -b -N -q -T0 -w0 -w30 -w100 -T4 -lt -lt -lrt -ltr -lat -alt -dt -lah -laR -lS -Z -D --color=always --color=always --color --color=auto --color=never --author --full-time --file-type --classify=auto --group-directories-first --si --block-size=K --block-size=1M --block-size=KiB --block-size=512 --time=atime --time=ctime --time=birth --sort=none --sort=width --sort=time --sort=version --sort=extension --sort=size --time-style=long-iso --time-style=full-iso --time-style=iso --time-style=+%s --time-style=+%F\n%T --quoting-style=c --quoting-style=shell --quoting-style=shell-always --quoting-style=shell-escape --quoting-style=escape --quoting-style=locale --quoting-style=c-maybe --hide=*.txt -I*~ -I[a-c]* --ignore=?? --format=commas --format=long --format=across --indicator-style=slash --zero --show-control-chars --dereference-command-line-symlink-to-dir --rev --bogus -y --sort=x --hyperlink=always".replace("\n%T", "\\n%T").split(" ")
    colors = [None, None, "", "di=1;33:*.txt=4:ln=target:or=9:mi=8:ex=7:fi=2", "no=5:fi=6", "*.TXT=32:*.txt=31", "*.gz=33:*t=35:mh=44", "or=41:mi=42", "di=:ex=0:ln=00", "rs=9:ec=E", "bad", "zz=1", "lc=<:rc=>", "*.txt=\\e[1m:tw=1:ow=2:st=3:su=4:sg=5:pi=6:so=7"]
    end = time.time() + seconds; count = 0; bad = {}
    with tempfile.TemporaryDirectory(prefix="bt-ls-") as temp:
        rounds = 0
        while time.time() < end:
            rounds += 1; now = int(time.time()) - 5; made = []; top = f"{temp}/{rounds}/w"; os.makedirs(top); grow(top)
            for _ in range(60):
                args = [x.replace("\\n", "\n") for x in r.choices(options, k=r.choice([0, 1, 1, 2, 2, 3, 4]))]
                args += r.choice([[], [], [], ["."], [os.path.relpath(r.choice(made), top)] if made else [], [os.path.relpath(x, top) for x in r.choices(made, k=3)] if made else [], ["gone"], ["a", "gone", "."], ["a/"]])
                if any(a in ("-u", "--time=atime") for a in args) and any("R" in a or a.startswith("-l") or not a.startswith("-") for a in args): continue  # reading changes it
                if sum(a in ("--bogus", "-y", "--sort=x") for a in args) > 1: continue  # which one is told first
                args = [a if not a.startswith("-n") or a in options else "./" + a for a in args]
                env = {"LC_ALL": r.choice(["C.UTF-8", "C.UTF-8", "C"]), "PATH": "/usr/bin:/bin", "TERM": r.choice(["xterm-256color", "xterm", "dumb", "linux"])}
                for name, values in (("LS_COLORS", colors), ("TZ", [None, None, "UTC", "America/New_York", "Asia/Kolkata", "EST5EDT,M3.2.0,M11.1.0", "Europe/Berlin", "", "No/Such"]), ("QUOTING_STYLE", [None] * 12 + ["c", "zz"]), ("BLOCK_SIZE", [None] * 12 + ["human-readable", "1M", "x"]), ("LS_BLOCK_SIZE", [None] * 20 + ["K"]), ("BLOCKSIZE", [None] * 20 + ["512"]), ("COLUMNS", [None] * 9 + ["40", "x"]), ("TIME_STYLE", [None] * 15 + ["long-iso", "bad", "posix-iso"]), ("TABSIZE", [None] * 15 + ["4"]), ("POSIXLY_CORRECT", [None] * 20 + ["1"])):
                    v = r.choice(values)
                    if v is not None: env[name] = v
                columns = r.choice([None, None, 80, 40, 132]); got = []
                for exe in (f"{original}/ls", str(binary)):
                    if columns:
                        master, slave = pty.openpty(); fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, columns, 0, 0))
                    p = subprocess.Popen(["ls", *args], executable=exe, cwd=top, env=env, stdin=subprocess.DEVNULL, stdout=slave if columns else subprocess.PIPE, stderr=subprocess.PIPE)
                    if columns:
                        os.close(slave); out = b""
                        try:
                            while chunk := os.read(master, 65536): out += chunk
                        except OSError as e:
                            if e.errno != errno.EIO: raise
                        os.close(master); err = p.stderr.read(); p.wait()
                    else: out, err = p.communicate(timeout=9)
                    got.append((p.returncode, out, err))
                count += 1
                if got[0] != got[1]: bad.setdefault(tuple(sorted(x for x in args if x.startswith("-")))[:3], (args, columns, env, *got))
            subprocess.run(["/bin/chmod" if os.path.exists("/bin/chmod") else "chmod", "-R", "u+rwx", top], stderr=subprocess.DEVNULL); shutil.rmtree(f"{temp}/{rounds}", ignore_errors=True)
    print("cases", count, "distinct differences", len(bad))
    for x in sorted(bad.values(), key=lambda x: (len(x[0]), len(x[3][1]) + len(x[4][1])))[:int(os.environ.get("SHOW", "10"))]:
        a, b = x[3], x[4]; k = next((i for i in range(min(len(a[1]), len(b[1]))) if a[1][i] != b[1][i]), min(len(a[1]), len(b[1]))); at = max(0, k - 60)
        print(f"\n{x[0]} columns {x[1]} { {k: v for k, v in x[2].items() if k != 'PATH'} }\n  gnu  {a[0]} ..{a[1][at:k + 90]} {a[2][:300]}\n  ours {b[0]} ..{b[1][at:k + 90]} {b[2][:300]}")
    sys.exit(1 if bad else 0)

trace = shutil.which("strace")
counts = collections.Counter()

def run(args, native, columns, locale, extra, fault, full):
    argv = [str(root / "ls"), *args]
    env = dict(LC_ALL=locale, PATH="/usr/bin:/bin", **extra)
    executable = "/usr/bin/ls"
    if native:
        executable = None
        env["LD_LIBRARY_PATH"] = os.environ.get("LD_LIBRARY_PATH", "")
        prefix = [trace, "-qq", "-o", str(log), "-e", "trace=execve,faccessat,faccessat2,llistxattr",
                  "-e", "inject=execve:error=ENOENT:when=1+", "-E", "LD_LIBRARY_PATH"]
        if fault:
            prefix.extend(["-e", "inject=" + fault])
        argv = prefix + argv
    if columns is not None:
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, columns, 0, 0))
    try:
        p = subprocess.run(argv, executable=executable, cwd=tree, env=env, stdin=subprocess.DEVNULL,
                           stdout=slave if columns is not None else sink if full else subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=5)
    finally:
        if columns is not None:
            os.close(slave)
    output = p.stdout
    if columns is not None:
        output = b""
        try:
            while chunk := os.read(master, 8192):
                output += chunk
        except OSError as error:
            if error.errno != errno.EIO:
                raise
        finally:
            os.close(master)
    return p.returncode, output, p.stderr

def check(args, columns=None, locale="C.UTF-8", fault=None, full=False, **extra):
    gnu, ours = (run(args, native, columns, locale, extra, fault, full) for native in (False, True))
    if fault:
        assert "INJECTED" in log.read_text(errors="replace")
    assert log.read_text(errors="replace").count("execve(") == 1, (args, log.read_text())
    assert ours == gnu, (args, columns, locale, extra, ours, gnu)
    counts["pipe" if columns is None else "tty"] += 1

if len(sys.argv) > 3: random_calls(sys.argv[2], float(sys.argv[3]))

with tempfile.TemporaryDirectory(prefix="bt-ls-") as temp, open("/dev/full", "wb") as sink:
    root = Path(temp)
    log = root / "trace"
    (root / "ls").symlink_to(binary)
    tree = root / "tree"
    tree.mkdir()
    for directory in ("empty", "a dir", "x:y", ".hidden", "sub"):
        (tree / directory).mkdir()
    for file in ("b", "A", "-dash", ".file", "a b", "it's", "x=y", "line\nbreak", "\t", "escape\033",
                 "é", "中", "raw\udcff", "sub/one", "sub/.two", "sub/three", "sub/four", "sub/5"):
        (tree / file).touch()
    (tree / "A").write_bytes(b"data")
    (tree / "A").chmod(0o751)
    os.utime(tree / "A", (0, 0))
    os.utime(tree / "b", (2100000000, 2100000000))
    os.link(tree / "A", tree / "hard")
    os.mkfifo(tree / "pipe")
    for name, target in (("dirlink", "sub"), ("filelink", "a b"), ("dead", "gone"), ("loop", "loop")):
        (tree / name).symlink_to(target)
    for options in ([], ["-a"], ["-A"], ["-aA"], ["-Aa"], ["-1"], ["-l"], ["-la"], ["-l1"],
                    ["-1Alr"], ["-d"], ["-ld"], ["-lh"], ["-n"], ["--almost-all", "--reverse"]):
        for columns in (None, 80):
            check(options, columns)
    for operands in (["sub", "empty", "a dir", "x:y"], ["dirlink"], ["dirlink/"], ["dead", "loop", "filelink"],
                     ["sub", "A", "a b", "dirlink"], ["A", "a dir"], ["A", "not here"], ["sub", "missing", "A", "empty"],
                     ["", "A/child", "no such", "loop/"], ["./sub//", "sub", "sub"], ["--", "-dash"]):
        for option in ("-1", "-l", "-d", "-Ar", "-lan"):
            check([option, *operands])
            check([option, *operands], 38)
    for columns in (0, 4, 8, 10, 16, 20, 27, 39, 60, 78, 100, 160):
        for locale in ("C", "C.UTF-8"):
            check([], columns, locale)
            check(["sub"], columns, locale)
    check([str(tree / "sub"), str(tree / "dead")])
    check(["-a"], 0, COLUMNS="27")
    check(["-a"], 42, COLUMNS="27")
    check(["-la"], locale="C", TZ="UTC0")
    check(["-l", "sub", "a b"], fault="llistxattr:error=ENOSYS")
    check(["-l", "/dev/null", "/dev/zero", "A", "/etc/passwd"])
    check(["--color=never", "-1a"])
    check(["--color=auto", "sub"])
    check(["-a"], full=True)
    if os.getuid() != 0:
        try:
            for mode in (0, 0o400):
                (tree / "sub").chmod(mode)
                check(["-l", "sub", "empty", "b"])
                check(["-a", "sub"])
        finally:
            (tree / "sub").chmod(0o700)
    # More than one getdents buffer. Use sparse files for rounding boundaries.
    for i in range(1100):
        (tree / "sub" / f"entry-{i:04}").touch()
    for size in (1023, 1024, 1025, 10240, 10241, 1048575, 1048576):
        with (tree / "sub" / str(size)).open("wb") as file:
            file.truncate(size)
    check(["sub"])
    check(["-lah", "sub"])
    # What the original was started for in earlier versions.
    for args, extra in ((["-R"], {}), (["-l"], {"TIME_STYLE": "long-iso"}), (["--sort=time"], {}), (["-lt"], {"TZ": "America/New_York"}), (["-la", "--color=always"], {"TERM": "xterm"}), (["--bogus"], {}), (["-dt", "sub", "empty", "b"], {})):
        check(args, locale="C", **extra)
        check(args, 80, **extra)
    status, out, err = run(["--help"], True, None, "C", {}, None, False)
    assert status == 0 and out.startswith(b"Usage: ls ") and not err
print("GNU matches without fallback", dict(counts))
