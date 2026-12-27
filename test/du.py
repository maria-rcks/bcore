#!/usr/bin/env python3
"""Compare du with GNU coreutils 9.7, trapping attempts to replace the native tool."""
import collections, os, shutil, subprocess, sys, tempfile
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
trace = shutil.which("strace")
counts = collections.Counter()

def check(args, *, locale="C.UTF-8", extra=None, handover=False, full=False):
    argv = [str(root / "du"), *args]
    results = []
    for native in (False, True):
        env = {"LC_ALL": locale, "PATH": "/bin:/sbin", **(extra or {})}
        executable = "/usr/bin/du"
        command = argv
        if native:
            executable = None
            command = [trace, "-qq", "-o", str(log), "-e", "trace=execve,execveat", "-E", "LD_LIBRARY_PATH"]
            if not handover:
                command += ["-e", "inject=execve:error=ENOENT:when=1+", "-e", "inject=execveat:error=ENOENT"]
            env["LD_LIBRARY_PATH"] = os.environ.get("LD_LIBRARY_PATH", "")
            command += argv
        p = subprocess.run(command, executable=executable, cwd=work, env=env, timeout=10,
                           stdin=subprocess.DEVNULL, stdout=sink if full else subprocess.PIPE, stderr=subprocess.PIPE)
        results.append((p.returncode, p.stdout, p.stderr))
    calls = log.read_text(errors="replace")
    assert calls.count("execve(") == 1 + handover and "execveat(" not in calls, (args, calls)
    if handover:
        assert 'execve("/usr/bin/du"' in calls, calls
    assert results[0] == results[1], (args, results)
    counts["handovers" if handover else "native"] += 1
    return results[1]

with tempfile.TemporaryDirectory(prefix="bt-du-") as temp, open("/dev/full", "wb") as sink:
    root = Path(temp)
    (root / "du").symlink_to(binary)
    log = root / "trace"
    work = root / "work"
    tree = work / "tree"
    (tree / "sub").mkdir(parents=True)
    (tree / "alpha.txt").write_bytes(b"alpha\n")
    (tree / "sub/code.txt").write_bytes(b"foo42\nbar\n")
    (tree / "sub/notes.txt").write_bytes(b"hay\nneedle\n")
    # bos blood/tool_coverage.py
    rc, out, err = check(["-s", "tree"], locale="C")
    assert rc == 0 and out.endswith(b"\ttree\n") and out.split(b"\t")[0].isdigit() and not err
    for name in ("empty", "tree/nest/deep", "tree/.private", "tree/blocked", "other", "-dash", "a\nb"):
        (work / name).mkdir(parents=True)
    (tree / ".private/hidden").write_bytes(b"hidden")
    (tree / "zero").touch()
    (tree / "nest/deep/file").write_bytes(b"x" * 12345)
    (tree / "blocked/child").write_bytes(b"child")
    with (tree / "sparse").open("wb") as file:
        file.seek(64 * 1024 * 1024)
        file.write(b"x")
    assert (tree / "sparse").stat().st_blocks * 512 < (tree / "sparse").stat().st_size
    os.link(tree / "alpha.txt", tree / "nest/hard")
    os.link(tree / "alpha.txt", work / "other/hard")
    os.mkfifo(tree / "pipe")
    for name, target in (("loop", "."), ("nest/up", ".."), ("self", "self"), ("broken", "missing"),
                         ("link", "sub"), ("alias", "alpha.txt"), ("long", "x" * 180)):
        (tree / name).symlink_to(target)
    for args in ([], ["empty"], ["tree"], ["tree/", "tree"], ["./tree///"], ["tree//sub/."],
                 ["tree/sparse", "tree/zero", "tree/pipe"], ["tree/sub", "tree"], ["tree", "tree/sub"],
                 ["tree/alpha.txt", "tree/nest/hard", "other/hard"], ["tree/sub/code.txt", "tree/sub/code.txt"],
                 ["tree/sub/notes.txt", "tree"], ["tree", "other"], ["other", "tree"],
                 ["tree/loop", "tree/broken", "tree/self", "tree/alias", "tree/long"], ["tree/link/"],
                 ["tree/link", "tree/link/"], ["tree/self/", "tree/zero/"], ["missing", "tree", "no such file"],
                 ["", "tree/absent///", "a\nb"], ["--", "-dash"]):
        for flags in ([], ["-s"], ["-sh"], ["--summarize", "--human-readable", "--null"]):
            check(flags + args)
    for args in (["tree", "-s"], ["-skh", "tree"], ["-shk", "tree"], ["-0P", "tree"],
                 ["--no-dereference", "-h", "tree"], ["-s", "o'hare", "raw\udcff", "missing\nfile"]):
        check(args, locale="C")
    # A hidden subtree must still be visited. Its file is also linked below
    # a second operand, where it must not be counted again.
    os.link(tree / "nest/deep/file", work / "other/also")
    for flags in (["-hd1"], ["-d", "1"], ["--max-depth=1"], ["-d0"], ["--max-depth", "2"],
                  ["-0hd2"], ["-d2", "-d1"], ["-d0", "-d2"], ["-d1", "-h", "-k"]):
        for operands in ([], ["tree"], ["tree", "other"], ["other", "tree"],
                         ["missing", "tree", "tree/nest/deep/file", "tree/loop"], ["--", "-dash"]):
            check(flags + operands)
    check(["tree", "-d", "1", "missing", "other"])
    # Compute an independent total from allocated blocks. No fixture sizes
    # depend on the block size or directory allocation of the test filesystem.
    rc, out, err = check(["-d1", "tree/nest"])
    blocks = sum((tree / name).lstat().st_blocks for name in
                 ("nest", "nest/up", "nest/hard", "nest/deep", "nest/deep/file"))
    assert rc == 0 and not err and out.endswith(b"%d\ttree/nest\n" % ((blocks + 1) // 2))
    for value in ("0", "+1", "-1", "010", "0x2", "0B1", " 1", "-0", "9223372036854775807", "-9223372036854775808"):
        check(["-d", value, "tree"])
        check(["-s", "--max-depth=" + value, "tree"])
    for locale in ("C", "C.UTF-8"):
        for value in ("", "08", "0x", "0b2", "1K", "1h", "1 ", "bad", "a'b", "a\nb", "é", "+", "--",
                      "9223372036854775808", "-9223372036854775809"):
            check(["--max-depth=" + value, "tree"], locale=locale)
        for args in (["-d"], ["-hd"], ["--max-depth"], ["--max"], ["-d1", "-d"], ["-d0", "-s", "missing", "tree"],
                     ["-sd1", "missing"], ["-sd1", "-d0", "tree"], ["-sd0", "-d2", "tree"], ["-dBAD", "-d1", "tree"]):
            check(args, locale=locale)
    check(["-s", "tree"], full=True)
    try:
        (tree / "blocked").chmod(0)
        check(["-s", "tree"])
        check(["-d0", "tree"])
        check(["tree/blocked", "other"])
        check(["tree/blocked/child"])
    finally:
        (tree / "blocked").chmod(0o700)
    # More than one getdents64 buffer, with the same inode on either side.
    many = work / "many"
    many.mkdir()
    for i in range(550):
        os.link(tree / "alpha.txt", many / ("file-%04d-" % i + "x" * 48))
    check(["-sh", "many"])
    check(["-s", "many", "tree", "other"])
    for args in (["-a", "tree"], ["-b", "tree/sparse"], ["--apparent-size", "tree"], ["-L", "tree/link"],
                 ["--max-depth=1", "--apparent-size", "tree"], ["-d", "深", "tree"],
                 ["--si", "tree"], ["--s", "tree"], ["-sl", "tree"], ["--help"]):
        check(args, handover=True)
    for key in ("DU_BLOCK_SIZE", "BLOCK_SIZE", "BLOCKSIZE", "POSIXLY_CORRECT"):
        check(["-s", "tree"], extra={key: "512"}, handover=True)
    # A late handover must not repeat earlier results or errors.
    deep = work / "deep"
    (deep / ("d/" * 130)).mkdir(parents=True)
    check(["-s", "tree", "missing", "deep"], handover=True)
    check(["-hd1", "tree", "missing", "deep"], handover=True)
    check(["-sd0", "tree", "missing", "deep"], handover=True)
print(dict(counts))
