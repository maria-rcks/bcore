#!/usr/bin/env python3
"""Check which against debianutils 5.23.2. Trap any attempt to run a second program."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
trace = shutil.which("strace")
count = 0

def check(args, path="bin:other", full=False, locale="C.UTF-8"):
    global count
    results = []
    # The reference is a script. Give it exactly the same invocation path for usage errors.
    for app in ("/usr/bin/which", binary):
        program.symlink_to(app)
        argv = [str(program), *args]
        env = dict(LC_ALL=locale)
        if path is not None:
            env["PATH"] = path
        if app == binary:
            env["LD_LIBRARY_PATH"] = os.environ.get("LD_LIBRARY_PATH", "")
            argv = [trace, "-qq", "-o", str(log), "-e", "trace=execve,execveat",
                    "-e", "inject=execve:error=ENOENT:when=1+", "-e", "inject=execveat:error=ENOENT",
                    "-E", "LD_LIBRARY_PATH", *argv]
        p = subprocess.run(argv, env=env, cwd=tree, stdin=subprocess.DEVNULL, timeout=5,
                           stdout=sink if full else subprocess.PIPE, stderr=subprocess.PIPE)
        results.append((p.returncode, p.stdout, p.stderr))
        program.unlink()
    calls = log.read_text(errors="replace")
    assert calls.count("execve(") == 1 and "execveat(" not in calls, (args, calls)
    assert results[0] == results[1], (args, path, results)
    count += 1
    return results[1]

with tempfile.TemporaryDirectory(prefix="bt-which-") as temp, open("/dev/full", "wb") as sink:
    root = Path(temp)
    program = root / "which"
    tree = root / "tree"
    tree.mkdir()
    log = root / "trace"
    for folder in ("bin", "other", "a b", "bin/folder", "locked"):
        (tree / folder).mkdir()
    for name in ("tool", "here", "bin/tool", "other/tool", "other/later", "bin/first", "other/loop",
                 "bin/-", "bin/-s", "bin/-a", "bin/--", "bin/--help", "bin/*", "bin/a b", "bin/a:b",
                 "bin/line\nbreak", "bin/%s", "bin/raw\udcff", "a b/spaced", "locked/secret"):
        (tree / name).touch(mode=0o700)
    (tree / "bin/first").chmod(0o100)
    (tree / "bin/later").touch(mode=0o600)
    (tree / "bin/plain").touch(mode=0o600)
    for name, target in (("bin/alias", "tool"), ("bin/dead", "gone"), ("bin/linkdir", "folder"),
                         ("bin/loop", "loop"), ("alt", "bin"), ("bin/linkplain", "plain")):
        (tree / name).symlink_to(target)
    os.mkfifo(tree / "bin/pipe", 0o700)
    assert check(["sh"], "/bin:/sbin") == (0, b"/bin/sh\n", b"")
    for args in ([], ["-a"], ["--"], ["-s"], ["tool"], ["tool", "tool"], ["missing"], [""],
                 ["missing", "first", "later"], ["first", "missing", "tool"], ["tool", "missing"],
                 ["plain", "later"], ["folder", "linkdir", "linkplain", "pipe"], ["alias", "dead", "loop"],
                 ["./bin/tool", "bin//alias", "bin/tool/", "bin/folder", "other/later"],
                 ["/bin/sh", "/bin", "/does/not/exist"], ["a b", "a:b", "*", "line\nbreak", "%s", "raw\udcff"],
                 ["--", "-a", "-s", "-", "--", "--help"], ["tool", "-s", "-a"], ["-", "-a"]):
        for options in ([], ["-a"], ["-s"], ["-as"]):
            check(options + args)
    for path in (None, "", ":", "::", ":::", ":bin", "bin:", "bin::", "bin:::", ":bin::other:", ":bin::other::",
                 "./", ".", "bin/:bin//:./bin:bin/.:alt", "bin:bin:other", "bin/../bin", "a b:bin", "*",
                 "missing:bin", "bin/plain:other", str(tree / "bin"), "/usr/bin:/bin"):
        check(["-a", "tool", "here", "sh", "spaced"], path)
        check(["tool", "./bin/first"], path)
    for args in (["-x"], ["--help"], ["--version"], ["-sa?"], ["-as", "-z"], ["-xa"], ["-a-"],
                 ["-ss", "tool"], ["-aa", "tool"], ["-s", "-a", "missing", "tool"], ["-é"]):
        check(args, locale="C")
    for args in (["tool"], ["-a", "tool"], ["-s", "first"], ["-v"]):
        check(args, full=True)
    try:
        (tree / "locked").chmod(0)
        check(["secret", "tool"], "locked:bin")
    finally:
        (tree / "locked").chmod(0o700)
print(count, "debianutils matches without fallback")
