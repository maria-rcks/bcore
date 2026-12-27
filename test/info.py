#!/usr/bin/env python3
"""Check external pwd, uname and id with GNU 9.7, local accounts and strace."""
import collections, os, pwd, shutil, subprocess, sys, tempfile
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
trace = shutil.which("strace")
counts = collections.Counter()

def check(tool, args, cwd, extra=None, locale="C.UTF-8", full=False):
    # Use the same argv[0] for both. Even the path in an option error must match.
    argv = [str(root / tool), *args]
    env = {"LC_ALL": locale, "PATH": "/usr/bin:/bin", **(extra or {})}
    options = dict(cwd=cwd, stdin=subprocess.DEVNULL, stdout=sink if full else subprocess.PIPE,
                   stderr=subprocess.PIPE, timeout=5)
    gnu = subprocess.run(argv, executable="/usr/bin/" + tool, env=env, **options)
    ours = subprocess.run([trace, "-qq", "-o", str(log), "-e", "trace=execve",
                           "-e", "inject=execve:error=ENOENT:when=1+", "-E", "LD_LIBRARY_PATH", *argv],
                          env=dict(env, LD_LIBRARY_PATH=os.environ.get("LD_LIBRARY_PATH", "")), **options)
    assert log.read_text(errors="replace").count("execve(") == 1, (argv, log.read_text())
    result = lambda p: (p.returncode, p.stdout, p.stderr)
    assert result(ours) == result(gnu), (argv, env, result(ours), result(gnu))
    counts[tool] += 1

with tempfile.TemporaryDirectory(prefix="bt-info-") as temp, open("/dev/full", "wb") as sink:
    root = Path(temp)
    log = root / "trace"
    physical = root / "physical"
    physical.mkdir()
    logical = root / "link"
    logical.symlink_to(physical)
    for tool in ("pwd", "uname", "id", "realpath", "readlink"):
        (root / tool).symlink_to(binary)
    for tool in ("pwd", "uname", "id"):
        for args in ([], ["--"], ["-x"], ["--invalid"], ["--unknown=1"]):
            check(tool, args, physical)
        check(tool, [], physical, full=True)
        p = subprocess.run([trace, "-qq", "-o", str(log), "-e", "trace=execve,faccessat,faccessat2",
                            "-e", "inject=faccessat,faccessat2:error=ENOENT", "-e", "inject=execve:error=ENOENT:when=1+",
                            str(root / tool), "--help"], capture_output=True, timeout=5)
        assert p.returncode == 0 and p.stdout.startswith(b"Usage: " + tool.encode()) and not p.stderr, p
    for args in ([], ["-P"], ["-L"], ["-PL"], ["-LP"], ["--logical"], ["--physical"],
                 ["--lo"], ["--ph"], ["-L", "one", "two"], ["extra", "-L"], ["--logical=1"]):
        check("pwd", args, physical, {"PWD": str(logical)})
    for path in ("", "relative", "/", str(root / "absent"), str(logical) + "//", "/" + str(logical),
                 str(logical) + "/.", str(root) + "/physical/../link", str(root) + "//link"):
        check("pwd", ["-L"], physical, {"PWD": path})
    for args in ([], ["-P"], ["extra", "-P"]):
        check("pwd", args, physical, {"PWD": str(logical), "POSIXLY_CORRECT": "1"})
    deep = root / ("a" * 180) / ("b" * 120)
    deep.mkdir(parents=True)
    for cwd in (deep, Path("/")):
        check("pwd", [], cwd)
        check("realpath", ["."], cwd)
        check("readlink", ["-f", "."], cwd)
    for arg in ("-s", "-n", "-r", "-v", "-m", "-p", "-i", "-o", "-a", "-aip", "-snrvmpio", "-mrrs",
                "--all", "--kernel-name", "--kernel-release", "--kernel-version", "--nodename", "--machine",
                "--processor", "--hardware-platform", "--operating-system", "--kernel", "--h", "--m=1", "--sysname", "--release", "--=1"):
        check("uname", [arg], root)
    for locale in ("C", "C.UTF-8"):
        check("uname", ["-m", "extra", "two"], root, locale=locale)
        check("id", ["root", "absent-user-bcore", "0", ""], root, locale=locale)
        check("id", ["", "18446744073709551616", "", "0"], root, locale=locale)
    for arg in ("-a", "-u", "-g", "-G", "-un", "-gn", "-Gn", "-ru", "-rg", "-rG", "-Gnz", "-uz", "-gz",
                "--user", "--group", "--groups", "-n", "-r", "-z", "-ug", "-Gg", "-gg", "--gr", "--user=1"):
        check("id", [arg], root)
    for user in (str(os.getuid()), pwd.getpwuid(os.getuid()).pw_name, "root", "+0", "000", "9999999999"):
        check("id", [user], root)
        check("id", ["-Gn", user], root)
    for args in (["-Zx"], ["--context", "--bad"], ["root", "-u"], ["--name", "--real", "-u"], ["--zero", "--group", "root", "0"],
                 ["-Gz", "root", "+0"], ["--", "-u"], ["-u", "missing user"], ["-Gz", "root", "missing user"]):
        check("id", args, root)
print("GNU matches without fallback", dict(counts))
