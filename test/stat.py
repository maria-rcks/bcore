#!/usr/bin/env python3
"""Compare native file status with GNU stat 9.7, trapping handovers with strace."""
import collections, os, shutil, socket, subprocess, sys, tempfile
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
trace = shutil.which("strace")
counts = collections.Counter()

def check(args, tool="stat", locale="C.UTF-8", fallback=False, full=False, fault=None, **extra):
    argv = [str(root / tool), *args]
    results = []
    for native in (False, True):
        env = {"LC_ALL": locale, "PATH": "/usr/bin:/bin", **extra}
        command = argv
        executable = "/usr/bin/" + tool
        if native:
            executable = None
            env["LD_LIBRARY_PATH"] = os.environ.get("LD_LIBRARY_PATH", "")
            command = [trace, "-qq", "-o", str(log), "-e", "trace=execve,statx,readlink", "-E", "LD_LIBRARY_PATH"]
            if not fallback:
                command += ["-e", "inject=execve:error=ENOENT:when=1+"]
            if fault:
                command += ["-e", "inject=" + fault]
            command += argv
        with (tree / "sample.txt").open("rb", buffering=0) as source:
            source.seek(3)
            p = subprocess.run(command, executable=executable, env=env, cwd=tree, stdin=source, timeout=5,
                               stdout=sink if full else subprocess.PIPE, stderr=subprocess.PIPE)
            assert source.tell() == 3, args
        results.append((p.returncode, p.stdout, p.stderr))
    calls = log.read_text(errors="replace")
    assert calls.count("execve(") == (2 if fallback else 1), (args, calls)
    assert results[0] == results[1], (args, locale, extra, results)
    counts["handover" if fallback else tool] += 1

with tempfile.TemporaryDirectory(prefix="bt-stat-") as temp, open("/dev/full", "wb") as sink:
    root = Path(temp)
    tree = root / "tree"
    tree.mkdir()
    log = root / "trace"
    for tool in ("stat", "ls"):
        (root / tool).symlink_to(binary)
    (tree / "sample.txt").write_bytes(b"hello, world!\n")
    (tree / "sample.txt").chmod(0o751)
    os.link(tree / "sample.txt", tree / "hard")
    (tree / "dir").mkdir()
    (tree / "dir").chmod(0o1755)
    for name in ("empty", "-dash", "a b", "it's", "line\nbreak", "é", "raw\udcff"):
        (tree / name).touch()
    (tree / "empty").chmod(0)
    os.utime(tree / "empty", ns=(-1_250_000_000, 1_600_000_000_123_456_789))
    with (tree / "sparse").open("wb") as file:
        file.truncate(2**33 + 33)
    os.mkfifo(tree / "pipe")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.bind(str(tree / "socket"))
    for name, target in (("link", "sample.txt"), ("dangling", "gone"), ("loop", "loop"),
                         ("dirlink", "dir"), ("link name", "a b")):
        (tree / name).symlink_to(target)
        # Keep relatime from changing the link between the two reads of its target.
        st = (tree / name).lstat()
        os.utime(tree / name, ns=(st.st_ctime_ns + 3600_000_000_000, st.st_mtime_ns), follow_symlinks=False)
    check(["-c", "%s", "sample.txt"])
    files = ["sample.txt", "hard", "empty", "sparse", "dir", "pipe", "socket", "link", "dangling",
             "loop", "dirlink", "dirlink/", "link name", "/dev/null", "/etc/passwd", "-"]
    for opt in ([], ["-t"], ["-L"], ["-Lt"], ["-c", "%s %n %N %a %A %f %F %h %i %u %U %g %G"],
                ["--format=%d %D %Hd %Ld %r %R %Hr %Lr %t %T %b %B %o"], ["-c", "%w %W %x %X %y %Y %z %Z"],
                ["-c", "%04a %#a %08s %-12n %10i %%"], ["--dereference", "-c", "%n|%N|%s|%F"],
                ["--printf=%n\\0%s\\t%Y\\r\\n"], ["-c", "%n\\n%s"], ["-c", ""], ["--printf="]):
        check([*opt, *files])
    for locale in ("C", "C.UTF-8"):
        check(["-c", "%N", "--", "-dash", "line\nbreak", "it's", "raw\udcff", "é", "link name"], locale=locale)
        check(["-c", "%s", "missing", "sample.txt", "", "sample.txt/child", "dir", "missing name"], locale=locale)
        check(["-Lc", "%n %A %s", "dangling", "link", "loop", "dirlink/"], locale=locale)
        check(["-c", "%Y %y", "empty", "sample.txt"], locale=locale, TZ="UTC0")
        check(["-ld", "dir", "sample.txt", "empty", "link", "pipe"], tool="ls", locale=locale)
    for args in ([], ["-c", "%s"], ["-c%s", "sample.txt"], ["-c", "%n", "-c", "%s", "sample.txt"],
                 ["-c", "%a", "--printf=%s", "sample.txt"], ["--printf=%s", "-c", "%a", "sample.txt"],
                 ["-t", "-c", "%s", "sample.txt"], ["--terse", "--", "-dash"], ["-c", "%s", str(tree / "sample.txt")]):
        check(args)
    check(["-c", "%s", "sample.txt"], full=True)
    for args in (["-f", "-c", "%T", "sample.txt"], ["--cached=always", "-c", "%s", "sample.txt"],
                 ["-c", "%8N", "link"], ["-c", "%s %q", "sample.txt"], ["-c", "%.3Y", "sample.txt"],
                 ["--printf=%s\\x21", "sample.txt"], ["--bad"], ["--version"]):
        check(args, fallback=True)
    check(["-c", "%N", "link"], fallback=True, QUOTING_STYLE="literal")
    check(["-c", "%s", "sample.txt", "dir"], fallback=True, fault="statx:error=ENOSYS:when=2")
    for fault, args in (("statx:error=EIO", ["-c", "%s", "-"]),
                        ("readlink:error=EACCES", ["-c", "file=%N", "link"])):
        results = []
        for command in ("/usr/bin/stat", str(root / "stat")):
            p = subprocess.run([trace, "-qq", "-o", str(log), "-e", "trace=execve,statx,readlink",
                                "-e", "inject=execve:error=ENOENT:when=1+", "-e", "inject=" + fault,
                                "-E", "LD_LIBRARY_PATH", command, *args], cwd=tree, capture_output=True,
                               env={"LC_ALL": "C", "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH", "")},
                               timeout=5)
            calls = log.read_text()
            assert calls.count("execve(") == 1 and "INJECTED" in calls, calls
            results.append((p.returncode, p.stdout, p.stderr))
        assert results[0] == results[1] and results[0][0] == 1, (fault, results)
        counts["fault"] += 1
    p = subprocess.run([trace, "-qq", "-o", str(log), "-e", "trace=execve,faccessat,faccessat2",
                        "-e", "inject=faccessat,faccessat2:error=ENOENT", "-e", "inject=execve:error=ENOENT:when=1+",
                        str(root / "stat"), "--help"], capture_output=True, timeout=5)
    assert p.returncode == 0 and p.stdout.startswith(b"Usage: stat ") and not p.stderr, p
print("GNU matches", dict(counts))
