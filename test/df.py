#!/usr/bin/env python3
"""Compare mount lists and explicit-path df with GNU coreutils 9.7 on the mounts of the test host."""
import collections, decimal, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
trace = shutil.which("strace")
counts = collections.Counter()

def value(field):
    if field == b"-":
        return -1
    if field.endswith(b"%"):
        return int(field[:-1])
    if field[-1:].isdigit():
        return int(field)
    return decimal.Decimal(field[:-1].decode()) * 1024 ** (1 + b"KMGTPE".index(field[-1:]))

def compare(before, actual, after):
    # Exact bytes for a stable filesystem. For changing counters, keep GNU's
    # labels and column positions and bound each space figure by both samples.
    if before == after:
        assert actual == before, (before, actual)
        counts["exact"] += 1
        return
    first, got, last = (out.splitlines() for out in (before, actual, after))
    assert len(first) == len(got) == len(last) and first[0] == got[0] == last[0], (before, actual, after)
    for a, b, c in zip(first[1:], got[1:], last[1:]):
        left, row, right = (line.split(None, 5) for line in (a, b, c))
        assert len(row) == 6 and left[:2] == row[:2] == right[:2] and left[5] == row[5] == right[5], (a, b, c)
        for i in (2, 3, 4):
            lo, hi = sorted((value(left[i]), value(right[i])))
            assert lo <= value(row[i]) <= hi, (a, b, c)
        ends = lambda line: [m.end() for m in re.finditer(rb"\S+", line)][1:5]
        assert ends(a) == ends(b) == ends(c), (a, b, c)
    counts["changing"] += 1

def check(args, *, cwd=None, handover=False, fault=None, gnu_fault=None, full=False, locale="C", **extra):
    argv = [str(root / "df"), *args]
    env = {"LC_ALL": locale, "PATH": "/bin:/sbin", **extra}
    options = dict(cwd=cwd or work, stdin=subprocess.DEVNULL, timeout=5,
                   stdout=sink if full else subprocess.PIPE, stderr=subprocess.PIPE)
    def gnu():
        if gnu_fault:
            # GNU asks about a path, bcore uses the open descriptor for that mount.
            command = [trace, "-qq", "-o", "/dev/null", "-E", "LD_LIBRARY_PATH", "-e", "trace=statfs",
                       "-e", "inject=" + gnu_fault, "/usr/bin/df", *args]
            return subprocess.run(command, env={**env, "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH", "")},
                                  **options)
        return subprocess.run(argv, executable="/usr/bin/df", env=env, **options)
    # A trace file on the filesystem being measured could change the result.
    with os.fdopen(os.memfd_create("df-trace"), "w+b") as log:
        command = [trace, "-qq", "-o", f"/proc/self/fd/{log.fileno()}", "-E", "LD_LIBRARY_PATH",
                   "-e", "trace=execve,execveat,statx,fstatfs"]
        if not handover:
            command += ["-e", "inject=execve:error=ENOENT:when=1+", "-e", "inject=execveat:error=ENOENT"]
        if fault:
            command += ["-e", "inject=" + fault]
        before = gnu()
        p = subprocess.run(command + argv, pass_fds=(log.fileno(),),
                           env={**env, "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH", "")}, **options)
        after = gnu()
        log.seek(0)
        calls = log.read()
    assert calls.count(b"execve(") == 1 + handover and b"execveat(" not in calls, (args, calls)
    if handover:
        assert b'execve("/usr/bin/df"' in calls, (args, calls)
    elif p.stdout:
        assert b"fstatfs(" in calls, (args, calls)
    if fault:
        assert b"INJECTED" in calls, (args, calls)
    assert before.returncode == p.returncode == after.returncode, (args, before, p, after)
    assert before.stderr == p.stderr == after.stderr, (args, before.stderr, p.stderr, after.stderr)
    compare(before.stdout, p.stdout, after.stdout)
    counts["handover" if handover else "native"] += 1
    return p

with tempfile.TemporaryDirectory(prefix="bt-df-") as temp, open("/dev/full", "wb") as sink:
    root = Path(temp)
    (root / "df").symlink_to(binary)
    work = root / "work"
    work.mkdir()
    (work / "file").write_bytes(b"sample\n")
    (work / "space here").mkdir()
    (work / "link").symlink_to("/dev/shm")
    (work / "cycle").symlink_to("cycle")
    (work / "dangling").symlink_to("absent")
    (work / "-dash").touch()
    # The real mount table supplies all labels, counts and duplicate devices.
    # Keep repeated source labels when they represent different filesystems.
    for args in ([], ["-h"], ["-k"], ["--human-readable"], ["-hk"], ["--"]):
        table = check(args)
        assert table.returncode == 0 and not table.stderr, table
        targets = [line.split(None, 5)[5] for line in table.stdout.splitlines()[1:]]
        assert b"/" in targets and len(targets) == len(set(targets)), targets
    check(["-h"], locale="C.UTF-8", fault="statx:error=ENOSYS")
    check([], full=True)
    for failure in ("EIO:when=1", "EACCES:when=1", "ENOENT:when=1", "EACCES", "EIO"):
        check([], fault="fstatfs:error=" + failure, gnu_fault="statfs:error=" + failure)
    check([], handover=True, DF_BLOCK_SIZE="512")
    check(["-h"], handover=True, fault="fstatfs:error=ENOSYS:when=2")
    # bos blood/tool_coverage.py, with the same PATH and locale.
    result = check(["."])
    assert result.returncode == 0 and result.stdout.startswith(b"Filesystem ") and not result.stderr
    for args in (["."], ["file"], ["space here/.."], ["--", "-dash"], ["/"], ["/sys"], ["/dev"],
                 ["/dev/shm"], ["/sys/fs/cgroup"], ["/dev/pts"], ["/etc/hosts"], ["/etc/hostname"],
                 ["link", "/dev", "/sys", "link"], ["/dev/shm", "/sys", "/etc/hosts", "/dev/shm"],
                 ["missing"], ["cycle", "dangling", "file/child", ""], ["no such", "o'hare", "raw\udcff", "/sys"]):
        for flags in ([], ["-h"]):
            check(flags + args, locale="C.UTF-8")
    for args in (["."], ["-h", "."], ["-k", "."], ["-hk", "."], ["--human-readable", "."], [".", "-h"]):
        check(args, cwd=Path.cwd())
    for args in (["."], ["-h", "."], ["/sys", "link", "/etc/hosts", "/etc/hostname"], ["space here/.."]):
        check(args, fault="statx:error=ENOSYS")
    check(["."], cwd=Path.cwd(), fault="statx:error=ENOSYS")
    check(["/sys"], full=True)
    for args in (["-i", "/sys"], ["-H", "/sys"], ["-T", "/sys"], ["--output=target", "/sys"],
                 ["-B512", "/sys"], ["--help"], ["--version"]):
        check(args, handover=True)
    for key in ("DF_BLOCK_SIZE", "BLOCK_SIZE", "BLOCKSIZE", "POSIXLY_CORRECT"):
        check(["/sys"], handover=True, **{key: "512"})
    check(["missing", "/sys", "/dev"], handover=True, fault="fstatfs:error=EIO:when=2")
    if Path("/proc/self/mountinfo").read_bytes().count(b" - proc ") > 1:
        check(["/sys", "missing", "/proc"], handover=True)
print(dict(counts))
