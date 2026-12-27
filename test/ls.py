#!/usr/bin/env python3
"""Compare native ls with GNU 9.7 on pipes and real pseudo-terminals."""
import collections, errno, fcntl, os, pty, shutil, struct, subprocess, sys, tempfile, termios
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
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
    # An unavailable original must give an explicit failure before any output.
    for args, extra in ((["-R"], {}), (["-l"], {"TIME_STYLE": "long-iso"}), (["--sort=time"], {})):
        status, out, err = run(args, True, None, "C", extra, None, False)
        assert status == 127 and not out and b"cannot start the original ls" in err, (args, status, out, err)
    # An extended attribute on a later entry must not leak the earlier file or error.
    status, out, err = run(["-l", "A", "missing", "sub"], True, None, "C", {},
                           "llistxattr:retval=1:when=3", False)
    assert status == 127 and not out and err.startswith(b"bcore: cannot start the original ls")
    assert "INJECTED" in log.read_text()
    status, out, err = run(["--help"], True, None, "C", {}, "faccessat,faccessat2:error=ENOENT", False)
    assert status == 0 and out.startswith(b"Usage: ls ") and not err
print("GNU matches without fallback", dict(counts))
