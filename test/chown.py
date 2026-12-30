#!/usr/bin/env python3
"""Compare numeric chown with GNU as an ordinary user. Only disposable files are changed."""
import os, pwd, re, stat, subprocess, sys, tempfile
from pathlib import Path

if os.geteuid() == 0:
    sys.exit("Run this test as an ordinary user.")
uid, gid = os.getuid(), os.getgid()
other = next((g for g in os.getgroups() if g != gid), None)
forced = f"+{uid}:+{gid}"
env = {"LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"}

def run(args, native, fault=None):
    # Reset the files before each run. A same-owner chown still clears set-ID bits.
    for name in ("file", "dir/file", "-name"):
        (root / name).write_bytes(b"payload")
        (root / name).chmod(0o6755)
    (root / "plain").write_bytes(b"plain")
    (root / "plain").chmod(0o600)
    if (root / "plain").stat().st_gid != gid:
        os.chown(root / "plain", -1, gid)
    if native:
        # Deny any attempt to exec the original. Record the actual ownership syscalls.
        command = ["strace", "-qq", "-o", "trace", "-e", "trace=execve,chown,lchown,fchown,fchownat,openat,faccessat,faccessat2",
                   "-e", "inject=execve:error=ENOENT:when=1+", "-E", "LD_LIBRARY_PATH"]
        if fault:
            command += ["-e", "inject=" + fault]
        command.append("./chown")
        child_env = dict(env, PATH=os.environ["PATH"], LD_LIBRARY_PATH=os.environ.get("LD_LIBRARY_PATH", ""))
    else:
        command, child_env = ["/usr/bin/chown"], env
    p = subprocess.run(command + args, cwd=root, env=child_env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=5)
    state = []
    for name in ("file", "dir/file", "-name", "plain"):
        path = root / name
        s = path.stat()
        state.append((s.st_uid, s.st_gid, stat.S_IMODE(s.st_mode), path.read_bytes()))
    return p.returncode, p.stdout, p.stderr, state

with tempfile.TemporaryDirectory(prefix="bt-chown-") as directory:
    root = Path(directory)
    (root / "chown").symlink_to(Path(sys.argv[1]).resolve())
    (root / "dir").mkdir()
    (root / "shut").mkdir(mode=0)
    (root / "link").symlink_to("file")
    (root / "parent").symlink_to("dir")
    (root / "dead").symlink_to("missing")
    os.mkfifo(root / "fifo")
    cases = [
        ([f"+{uid}", "file"], 1), ([f":+{gid}", "file"], 1),
        ([forced, "file", "dir//file", "./file"], 3),
        (["--", forced, "-name", str(root / "file")], 2),
        ([forced, "no such", "file", "file///", "dir/file", "", "it's gone"], 2),
        ([forced, "shut/file", "file", "x" * 256, "bad\nname"], 1),
        ([f"+00{uid}:+00{gid}", "file"], 1),
        (["+4294967294", "file", "missing"], 1), ([":+4294967294", "file"], 1),
    ]
    if other is not None:
        cases.append(([f":+{other}", "plain"], 1))
    # Bare decimal IDs can also be names. Test them only with unambiguous local accounts.
    switch = Path("/etc/nsswitch.conf")
    if switch.is_file() and all(any(line.split() == [key, b"files"] for line in switch.read_bytes().splitlines())
                                for key in (b"passwd:", b"group:")) and all(
            not any(line.startswith(b"%d:" % number) for line in Path(path).read_bytes().splitlines())
            for path, number in [("/etc/passwd", uid), ("/etc/group", gid)]):
        cases.extend([([str(uid), "file"], 1), ([f":{gid}", "file"], 1), ([f"{uid}:{gid}", "file"], 1)])
    for args, count in cases:
        expected = run(args, False)
        actual = run(args, True)
        trace = (root / "trace").read_text()
        assert actual == expected, (args, actual, expected)
        assert trace.count("execve(") == 1 and trace.count("fchownat(") == count, (args, trace)
        if other is not None and args[-1] == "plain":
            assert actual[0] == 0 and actual[3][-1][1] == other

    # Links, folders, trees, names and other kinds of files, which earlier versions left to the original.
    name = pwd.getpwuid(uid).pw_name if any(line.startswith("%s:" % pwd.getpwuid(uid).pw_name) for line in open("/etc/passwd")) else str(uid)
    more = [[forced, "missing", "file", x] for x in ("link", "dead", "parent/file", "dir", "fifo")]
    more += [[x, "file"] for x in ("nosuchname", ":", "1:", "1:2:3", "+4294967295", "1x", ":+", name, name + ":")]
    more += [[forced, "file", "-R"], ["-h", forced, "file", "link"], ["--reference=file", "plain"], ["-Rv", forced, "."], ["-RL", forced, "parent"], ["-c", forced, "file"], ["-v", name, "file"]]
    for args in more:
        actual, expected = run(args, True), run(args, False)
        garbage = lambda o: (o[0], re.sub(rb"(of 'dead') from \S+", rb"\1", o[1]), *o[2:])
        assert garbage(actual) == garbage(expected), (args, actual, expected)
        run(args, True)
        assert (root / "trace").read_text().count("execve(") == 1, args
    # A failure of one file must be told, and later operands must still run.
    args = ["--", forced, "file", "-name", "dir/file"]
    status, out, err, state = run(args, True, "fchownat:error=EPERM:when=2")
    assert status == 1 and not out and err == b"chown: changing ownership of '-name': Operation not permitted\n"
    assert [s[2] for s in state[:3]] == [0o755, 0o755, 0o6755]
    status, out, err, _ = run(["--help"], True)
    assert status == 0 and out.startswith(b"Usage: chown") and not err
    (root / "shut").chmod(0o700)
    print(len(cases), "native cases,", len(more), "others without the original, alternate group", other)
